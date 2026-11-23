from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.action_execution_domain import (
    ActionExecutionEvent,
    ConversationActionExecutionLink,
    EnterpriseActionExecutionLink,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresActionExecutionRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _link(payload: dict[str, object], digest: str) -> ConversationActionExecutionLink:
        link = ConversationActionExecutionLink.model_validate(payload)
        if link.integrity_hash != digest or snapshot_hash(link.model_dump(mode="json")) != digest:
            raise AgentError("action_execution_integrity_conflict")
        return link

    def find(self, invocation_id: UUID) -> ConversationActionExecutionLink | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.action_executions "
                "WHERE invocation_id=%s",
                (invocation_id,),
            ).fetchone()
        return self._link(row[0], row[1]) if row else None

    def get(self, invocation_id: UUID) -> ConversationActionExecutionLink:
        link = self.find(invocation_id)
        if link is None:
            raise AgentError("action_execution_not_found")
        return link

    def find_enterprise(self, invocation_id: UUID) -> EnterpriseActionExecutionLink | None:
        with platform_connection(self._dsn) as connection:
            available = connection.execute(
                "SELECT to_regclass('platform_agent.enterprise_action_executions') IS NOT NULL"
            ).fetchone()
            if available is None or not available[0]:
                return None
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.enterprise_action_executions "
                "WHERE invocation_id=%s",
                (invocation_id,),
            ).fetchone()
        if row is None:
            return None
        link = EnterpriseActionExecutionLink.model_validate(row[0])
        if link.integrity_hash != row[1] or snapshot_hash(link.model_dump(mode="json")) != row[1]:
            raise AgentError("action_execution_integrity_conflict")
        return link

    def add_enterprise(self, link: EnterpriseActionExecutionLink) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.enterprise_action_executions "
                "(id,invocation_id,offer_id,owner_id,capability_invocation_id,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    link.id,
                    link.invocation_id,
                    link.offer_id,
                    link.owner_id,
                    link.capability_invocation_id,
                    link.integrity_hash,
                    Jsonb(link.model_dump(mode="json")),
                ),
            )

    def test_claim(self, invocation_id: UUID) -> UUID | None:
        with platform_connection(self._dsn) as connection:
            available = connection.execute(
                "SELECT to_regclass(%s)", ("platform_agent.runtime_action_test_confirmations",)
            ).fetchone()
            if available is None or available[0] is None:
                # Pre-0045 installations have no Agent TEST associations to admit.
                return None
            row = connection.execute(
                "SELECT claim_id FROM platform_agent.runtime_action_test_confirmations "
                "WHERE invocation_id=%s",
                (invocation_id,),
            ).fetchone()
        return UUID(str(row[0])) if row else None

    def add(self, link: ConversationActionExecutionLink) -> None:
        link = self._link(link.model_dump(mode="json"), link.integrity_hash)
        with platform_connection(self._dsn) as connection:
            command = connection.execute(
                "SELECT kind FROM platform_runtime.commands WHERE id=%s", (link.command_id,)
            ).fetchone()
            # Start remains compatible with the frozen 0039 schema and serialized link.
            statement = (
                "INSERT INTO platform_agent.action_executions "
                "(id,invocation_id,offer_id,owner_id,command_id,instance_id,"
                "integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
            )
            if command is not None and command[0] == "task":
                statement = (
                    "INSERT INTO platform_agent.action_executions "
                    "(id,invocation_id,offer_id,owner_id,command_id,instance_id,"
                    "integrity_hash,payload,operation) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'task_action')"
                )
            connection.execute(
                statement,
                (
                    link.id,
                    link.invocation_id,
                    link.offer_id,
                    link.owner_id,
                    link.command_id,
                    link.instance_id,
                    link.integrity_hash,
                    Jsonb(link.model_dump(mode="json")),
                ),
            )
            event = ActionExecutionEvent(
                id=uuid4(),
                link_id=link.id,
                invocation_id=link.invocation_id,
                command_id=link.command_id,
                actor_id=link.owner_id,
                trace_id=link.trace_id,
                occurred_at=datetime.now(UTC),
            )
            connection.execute(
                "INSERT INTO platform_agent.action_execution_outbox "
                "(id,link_id,invocation_id,command_id,actor_id,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    event.id,
                    link.id,
                    link.invocation_id,
                    link.command_id,
                    event.actor_id,
                    Jsonb(event.model_dump(mode="json")),
                ),
            )

    def events(self, invocation_id: UUID) -> tuple[ActionExecutionEvent, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_agent.action_execution_outbox "
                "WHERE invocation_id=%s ORDER BY sequence",
                (invocation_id,),
            ).fetchall()
        return tuple(ActionExecutionEvent.model_validate(row[0]) for row in rows)
