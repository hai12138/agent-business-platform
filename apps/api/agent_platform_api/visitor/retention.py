"""Deletes visitor conversations (and only those) once they are older than the retention period.

Scope is exactly the rows reachable from `platform_visitor.conversations` whose head is owned by a
system visitor user; human conversations and every other agent/business table are never touched.
The conversation history tables are append-only by trigger, so the user triggers of exactly
these tables are disabled inside the purge transaction (DDL is transactional) and re-enabled."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from agent_platform_api.persistence.connection import platform_connection

logger = logging.getLogger(__name__)
RETENTION_DAYS = 30
INTERVAL = timedelta(days=1)

TABLES = (
    "platform_conversation.session_tool_results",
    "platform_conversation.session_attachment_calls",
    "platform_conversation.session_tool_calls",
    "platform_conversation.session_run_endings",
    "platform_conversation.session_steps",
    "platform_conversation.session_messages",
    "platform_conversation.assistant_responses",
    "platform_conversation.routing_claims",
    "platform_conversation.session_runs",
    "platform_conversation.turn_outbox",
    "platform_conversation.turn_revisions",
    "platform_conversation.outbox",
    "platform_conversation.messages",
    "platform_conversation.turns",
    "platform_conversation.conversation_revisions",
    "platform_conversation.heads",
)
# Other tables that reference a conversation: a visitor conversation never writes them (eligibility
# forbids business, browser and attachment capabilities); a conversation that does is skipped.
GUARDS = (
    "platform_agent.invocations",
    "platform_agent.action_offers",
    "platform_agent.action_confirmations",
    "platform_browser.step",
    "platform_content.conversation_attachment",
)

DELETES = (
    "DELETE FROM platform_conversation.session_tool_results WHERE tool_call_id IN "
    "(SELECT id FROM platform_conversation.session_tool_calls WHERE conversation_id = ANY(%(c)s))",
    "DELETE FROM platform_conversation.session_attachment_calls WHERE conversation_id = ANY(%(c)s)",
    "DELETE FROM platform_conversation.session_tool_calls WHERE conversation_id = ANY(%(c)s)",
    "DELETE FROM platform_conversation.session_run_endings WHERE run_id IN "
    "(SELECT id FROM platform_conversation.session_runs WHERE conversation_id = ANY(%(c)s))",
    "DELETE FROM platform_conversation.session_steps WHERE run_id IN "
    "(SELECT id FROM platform_conversation.session_runs WHERE conversation_id = ANY(%(c)s))",
    "DELETE FROM platform_conversation.session_messages WHERE run_id IN "
    "(SELECT id FROM platform_conversation.session_runs WHERE conversation_id = ANY(%(c)s))",
    "DELETE FROM platform_conversation.assistant_responses WHERE conversation_id = ANY(%(c)s)",
    "DELETE FROM platform_conversation.routing_claims WHERE conversation_id = ANY(%(c)s)",
    "DELETE FROM platform_conversation.session_runs WHERE conversation_id = ANY(%(c)s)",
    "DELETE FROM platform_conversation.turn_outbox WHERE turn_id IN "
    "(SELECT id FROM platform_conversation.turns WHERE conversation_id = ANY(%(c)s))",
    "DELETE FROM platform_conversation.turn_revisions WHERE turn_id IN "
    "(SELECT id FROM platform_conversation.turns WHERE conversation_id = ANY(%(c)s))",
    "DELETE FROM platform_conversation.outbox WHERE conversation_id = ANY(%(c)s)",
    # messages and turns reference each other: one statement, checked at its end
    "WITH gone AS (DELETE FROM platform_conversation.messages WHERE conversation_id = ANY(%(c)s) "
    "RETURNING 1) DELETE FROM platform_conversation.turns WHERE conversation_id = ANY(%(c)s)",
    "DELETE FROM platform_conversation.conversation_revisions WHERE conversation_id = ANY(%(c)s)",
    "DELETE FROM platform_conversation.heads WHERE id = ANY(%(c)s)",
)


def _exists(connection: Any, table: str) -> bool:
    row = connection.execute("SELECT to_regclass(%s)", (table,)).fetchone()
    value = next(iter(row.values())) if isinstance(row, dict) else row[0]
    return value is not None


def purge_expired(connection: Any, cutoff: datetime) -> dict[str, int]:
    """Runs inside one transaction (the caller's connection). Returns what was removed."""
    result = {"conversations": 0, "skipped": 0, "visitors": 0}
    if not _exists(connection, "platform_visitor.conversations"):
        return result
    has_conversations = _exists(connection, "platform_conversation.heads")
    expired: list[Any] = []
    if has_conversations:
        rows = connection.execute(
            "SELECT m.conversation_id FROM platform_visitor.conversations m "
            "JOIN platform_conversation.heads h ON h.id = m.conversation_id "
            "JOIN platform_visitor.system_users s ON s.platform_user_id = h.owner_id "
            "WHERE m.created_at < %s",
            (cutoff,),
        ).fetchall()
        expired = [row[0] for row in rows]
        guards = [t for t in GUARDS if _exists(connection, t)]
        removable: list[Any] = []
        for identifier in expired:
            if any(
                connection.execute(
                    f"SELECT 1 FROM {table} WHERE conversation_id = %s LIMIT 1", (identifier,)
                ).fetchone()
                for table in guards
            ):
                result["skipped"] += 1
                logger.warning("visitor conversation %s has business rows; not purged", identifier)
            else:
                removable.append(identifier)
        if removable:
            tables = [t for t in TABLES if _exists(connection, t)]
            present = set(tables)
            for table in tables:
                connection.execute(f"ALTER TABLE {table} DISABLE TRIGGER USER")
            try:
                for statement in DELETES:
                    named = set(re.findall(r"platform_conversation\.[a-z_]+", statement))
                    if named <= present:
                        connection.execute(statement, {"c": removable})
            finally:
                connection.execute("SET CONSTRAINTS ALL IMMEDIATE")  # settle deferred events
                for table in tables:
                    connection.execute(f"ALTER TABLE {table} ENABLE TRIGGER USER")
            connection.execute(
                "DELETE FROM platform_visitor.conversations WHERE conversation_id = ANY(%s)",
                (removable,),
            )
            result["conversations"] = len(removable)
    gone = connection.execute(
        "DELETE FROM platform_visitor.visitors v WHERE v.last_seen_at < %s "
        "AND NOT EXISTS (SELECT 1 FROM platform_visitor.conversations m WHERE m.visitor_id = v.id) "
        "RETURNING 1",
        (cutoff,),
    ).fetchall()
    result["visitors"] = len(gone)
    return result


class VisitorRetentionWorker:
    """Once a day: expired visitor data goes. Wired like the reminder worker."""

    def __init__(self, dsn: str, clock: Any = None) -> None:
        self._dsn = dsn
        self._clock = clock or (lambda: datetime.now(UTC))
        self._last: datetime | None = None

    def run_once(self) -> dict[str, int] | None:
        now = self._clock()
        if self._last is not None and now - self._last < INTERVAL:
            return None
        self._last = now
        cutoff = now - timedelta(days=RETENTION_DAYS)
        with platform_connection(self._dsn) as connection:
            return purge_expired(connection, cutoff)
