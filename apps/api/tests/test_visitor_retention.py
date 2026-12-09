"""Retention: only expired visitor conversations go; people's conversations are untouched."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database  # noqa: F401
from test_agent_assembly import agent_database as agent_database  # noqa: F401
from test_agent_assembly_integrity import assembled_agent as assembled_agent  # noqa: F401
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority  # noqa: F401
from test_agent_entry_configuration import entry_database as entry_database  # noqa: F401
from test_business_postgres import modeling_database as modeling_database  # noqa: F401
from test_business_publication import publication_database as publication_database  # noqa: F401
from test_conversation_service import conversation_database as conversation_database  # noqa: F401
from test_conversation_turns import turn_database as turn_database  # noqa: F401
from test_runtime_postgres import runtime_database as runtime_database  # noqa: F401

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from agent_platform_api.visitor.repository import PostgresVisitorRepository
from agent_platform_api.visitor.retention import VisitorRetentionWorker

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]
UP = (MIGRATION_ROOT / "0150_visitor_access.up.sql").read_text(encoding="utf-8")
STUB = (
    "CREATE SCHEMA IF NOT EXISTS platform_content;"
    " CREATE TABLE IF NOT EXISTS platform_content.asset ("
    " id uuid PRIMARY KEY, disabled boolean NOT NULL DEFAULT false);"
)


def count(dsn: str, table: str, where: str = "TRUE") -> int:
    with psycopg.connect(dsn) as connection:
        row = connection.execute(f"SELECT count(*) FROM {table} WHERE {where}").fetchone()
    assert row is not None
    return int(row[0])


def test_only_expired_visitor_conversations_and_records_are_deleted(
    turn_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    dsn, scenario = turn_database, entry_authority
    person = scenario.assembly.source.other
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute(STUB)
        connection.execute(UP)
    try:
        visitors = PostgresVisitorRepository(dsn)
        tenant = uuid4()
        system = visitors.system_user(tenant)
        subject = Subject(id=system, kind=SubjectKind.HUMAN)
        scenario.platform_roles.assign_user(
            scenario.manager_id, system
        )  # test-only conversation setup
        configuration = scenario.configure(
            AgentEntryPolicy(
                access=HumanEntrySelector(user_ids=(person.id, system)),
                test_audience_user_ids=(person.id, system),
                channels=("web",),
            )
        )
        conversations = ConversationService(PostgresConversationRepository(dsn), scenario.entry)
        turns = ConversationTurns(PostgresTurnRepository(dsn), conversations)

        def open_conversation(owner: Subject, key: str) -> object:
            created = conversations.create_test(
                ConversationRequest(
                    configuration_id=configuration.id, channel="web", title=key, idempotency_key=key
                ),
                subject=owner,
                trace_id=uuid4(),
            )
            turns.send(
                created.id,
                MessageRequest(expected_conversation_revision=1, idempotency_key=key, text="你好"),
                subject=owner,
                trace_id=uuid4(),
            )
            return created

        human = open_conversation(person, "human")
        old, recent = open_conversation(subject, "old"), open_conversation(subject, "recent")
        old_visitor, recent_visitor, link = uuid4(), uuid4(), uuid4()
        for who in (old_visitor, recent_visitor):
            visitors.touch(who, tenant, "c" * 64)
        visitors.link_conversation(old_visitor, old.id, link)  # type: ignore[attr-defined]
        visitors.link_conversation(recent_visitor, recent.id, link)  # type: ignore[attr-defined]
        stale = datetime.now(UTC) - timedelta(days=31)
        with psycopg.connect(dsn, autocommit=True) as connection:
            connection.execute(
                "UPDATE platform_visitor.conversations SET created_at = %s "
                "WHERE conversation_id = %s",
                (stale, old.id),  # type: ignore[attr-defined]
            )
            connection.execute(
                "UPDATE platform_visitor.visitors SET last_seen_at = %s WHERE id = %s",
                (stale, old_visitor),
            )
        before_human = count(dsn, "platform_conversation.messages", f"owner_id = '{person.id}'")
        assert before_human == 1
        result = visitors.purge()
        assert result == {"conversations": 1, "skipped": 0, "visitors": 1}
        heads = "platform_conversation.heads"
        turns_table = "platform_conversation.turns"
        assert count(dsn, heads, f"id = '{old.id}'") == 0  # type: ignore[attr-defined]
        turns_left = count(dsn, turns_table, f"conversation_id = '{old.id}'")  # type: ignore[attr-defined]
        assert turns_left == 0
        assert count(dsn, heads, f"id = '{recent.id}'") == 1  # type: ignore[attr-defined]
        assert count(dsn, heads, f"id = '{human.id}'") == 1  # type: ignore[attr-defined]
        assert count(dsn, "platform_conversation.messages", f"owner_id = '{person.id}'") == 1
        assert count(dsn, "platform_visitor.visitors") == 1
        assert count(dsn, "platform_visitor.conversations") == 1
        # the append-only triggers are back in force
        with psycopg.connect(dsn) as connection, pytest.raises(psycopg.Error, match="immutable"):
            connection.execute("DELETE FROM platform_conversation.heads WHERE true")
        # a person's conversation is never deleted even if somebody mapped it by mistake
        visitors.link_conversation(recent_visitor, human.id, link)  # type: ignore[attr-defined]
        with psycopg.connect(dsn, autocommit=True) as connection:
            connection.execute(
                "UPDATE platform_visitor.conversations SET created_at = %s", (stale,)
            )
        assert visitors.purge()["conversations"] == 1  # only the system user's `recent`
        assert count(dsn, heads, f"id = '{human.id}'") == 1  # type: ignore[attr-defined]
        # the worker runs at most once a day
        clock = [datetime.now(UTC)]
        worker = VisitorRetentionWorker(dsn, lambda: clock[0])
        assert worker.run_once() is not None and worker.run_once() is None
        clock[0] += timedelta(days=1, minutes=1)
        assert worker.run_once() is not None
    finally:
        with psycopg.connect(dsn, autocommit=True) as connection:
            connection.execute("DROP SCHEMA IF EXISTS platform_visitor CASCADE")
            connection.execute("DROP SCHEMA IF EXISTS platform_content CASCADE")
