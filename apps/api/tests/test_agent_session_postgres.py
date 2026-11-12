"""Migration 0089 tables, turn guard and invocation source columns."""

from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocation_integrity import stored_invocation as stored_invocation
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_routing_evaluation_postgres import (
    routing_evaluation_database as routing_evaluation_database,
)
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP = (MIGRATION_ROOT / "0089_agent_session_runs.up.sql").read_text(encoding="utf-8")
DOWN = (MIGRATION_ROOT / "0089_agent_session_runs.down.sql").read_text(encoding="utf-8")
TABLES_UP = UP[: UP.index("DO $upgrade$")]
TABLES_DOWN = DOWN[
    DOWN.index(
        "ALTER TABLE platform_agent.invocations DROP CONSTRAINT IF EXISTS invocations_check"
    ) :
]


@pytest.fixture
def session_database(routing_evaluation_database: str) -> Iterator[str]:
    with psycopg.connect(routing_evaluation_database) as connection:
        connection.execute(TABLES_UP)
    try:
        yield routing_evaluation_database
    finally:
        with psycopg.connect(routing_evaluation_database) as connection:
            connection.execute(TABLES_DOWN)


def scalar(dsn: str, sql: str) -> object:
    with psycopg.connect(dsn) as connection:
        row = connection.execute(sql).fetchone()
    return row[0] if row else None


def test_tables_migrate_down_and_up_again_and_keep_routing_turn_rules(
    session_database: str,
) -> None:
    for name in (
        "session_runs",
        "session_run_endings",
        "session_steps",
        "session_tool_calls",
        "session_tool_results",
        "session_messages",
    ):
        assert scalar(session_database, f"SELECT count(*) FROM platform_conversation.{name}") == 0
    guard = str(
        scalar(
            session_database,
            "SELECT prosrc FROM pg_proc WHERE "
            "oid='platform_conversation.routing_turn_guard()'::regprocedure",
        )
    )
    assert (
        "completed routing response required" in guard
        and "completed session run ending required" in guard
    )
    assert (
        scalar(
            session_database,
            "SELECT count(*) FROM pg_constraint WHERE conname='invocations_source_exactly_one'",
        )
        == 1
    )
    with psycopg.connect(session_database) as connection:
        connection.execute(TABLES_DOWN)
    assert (
        scalar(session_database, "SELECT to_regclass('platform_conversation.session_runs') IS NULL")
        is True
    )
    old = str(
        scalar(
            session_database,
            "SELECT prosrc FROM pg_proc WHERE "
            "oid='platform_conversation.routing_turn_guard()'::regprocedure",
        )
    )
    assert "session" not in old
    with psycopg.connect(session_database) as connection:
        connection.execute(TABLES_UP)


def test_session_rows_are_immutable_and_forged_sources_are_rejected(session_database: str) -> None:
    run = uuid4()
    payload = {"id": str(run)}
    with psycopg.connect(session_database) as connection, pytest.raises(psycopg.Error):
        connection.execute(
            "INSERT INTO platform_conversation.session_runs (id,turn_id,turn_revision,"
            "conversation_id,owner_id,"
            "agent_version_id,agent_hash,configuration_id,configuration_revision,configuration_digest,"
            "model_evidence_hash,tools_hash,trace_id,created_at,integrity_hash,payload) VALUES "
            "(%s,%s,2,%s,%s,%s,%s,%s,1,%s,%s,%s,%s,now(),%s,%s)",
            (
                run,
                uuid4(),
                uuid4(),
                uuid4(),
                uuid4(),
                "a" * 64,
                uuid4(),
                "b" * 64,
                "c" * 64,
                "d" * 64,
                uuid4(),
                "e" * 64,
                Jsonb(payload),
            ),
        )
    for table in ("session_runs", "session_steps", "session_tool_calls", "session_messages"):
        with psycopg.connect(session_database) as connection, pytest.raises(psycopg.Error):
            connection.execute(f"TRUNCATE platform_conversation.{table} CASCADE")  # noqa: S608
