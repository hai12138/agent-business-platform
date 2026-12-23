"""0176 on a fresh database after the whole installed chain: every earlier fixed-tool name stays."""

import re
import uuid

import psycopg
import pytest
from test_access_postgres import DSN
from test_data_spaces import drop_database, new_database
from tools.local_runtime.install import load_chain, run_step

from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]
UP = MIGRATION_ROOT / "0176_session_list_my_tasks_calls.up.sql"
DOWN = MIGRATION_ROOT / "0176_session_list_my_tasks_calls.down.sql"
TABLE = "platform_conversation.session_attachment_calls"


def definition(connection: psycopg.Connection) -> str:
    row = connection.execute(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conname = 'session_attachment_calls_tool_name_check'"
    ).fetchone()
    assert row is not None
    return str(row[0])


def names(text: str) -> set[str]:
    return set(re.findall(r"'([a-z0-9_]+)'::text", text))


def insert(connection: psycopg.Connection, tool: str) -> None:
    # only the tool-name check is under test: no run, turn or conversation behind the row
    connection.execute("SET session_replication_role = replica")
    connection.execute(
        f"INSERT INTO {TABLE} (id,run_id,turn_id,conversation_id,owner_id,tool_name,input,status,"
        "result,created_at,integrity_hash) VALUES (%s,%s,%s,%s,%s,%s,'{}','ok','{}',now(),%s)",
        (*(uuid.uuid4() for _ in range(5)), tool, "a" * 64),
    )


def test_the_full_chain_then_up_down_up() -> None:
    steps = load_chain()  # the installer's own verified order, checksums included
    assert steps[-1].name.endswith(UP.name)
    name, dsn = new_database("mytasks")
    try:
        with psycopg.connect(dsn, autocommit=True) as connection:
            for step in steps[:-1]:
                run_step(connection, step, ("测试组织", "test"))
            before = definition(connection)
            connection.execute(UP.read_text(encoding="utf-8"))
            after = definition(connection)
            assert names(after) == names(before) | {"list_my_tasks"} and len(names(before)) > 20
            for tool in (*sorted(names(after)), "query_data_0123abcd"):
                insert(connection, tool)
            with pytest.raises(psycopg.errors.CheckViolation):
                insert(connection, "list_everything")
            with pytest.raises(psycopg.errors.RaiseException, match="list_my_tasks calls retained"):
                connection.execute(DOWN.read_text(encoding="utf-8"))
            connection.execute(f"DELETE FROM {TABLE} WHERE tool_name = 'list_my_tasks'")
            connection.execute(DOWN.read_text(encoding="utf-8"))
            assert definition(connection) == before
            with pytest.raises(psycopg.errors.CheckViolation):
                insert(connection, "list_my_tasks")
            connection.execute(UP.read_text(encoding="utf-8"))
            insert(connection, "list_my_tasks")
    finally:
        drop_database(name)
