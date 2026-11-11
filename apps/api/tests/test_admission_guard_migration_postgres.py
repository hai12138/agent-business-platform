"""0082 function-only guard upgrade on a fresh isolated platform schema (full 0001-0081 chain)."""

from collections.abc import Iterator

import psycopg
import pytest
from test_access_postgres import DSN, validated_test_dsn

from agent_platform_api.persistence.admission_guard_migrations import (
    AdmissionGuardMigrationRunner,
)
from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

FUNCTIONS = (
    ("platform_provider_execution", "source_guard"),
    ("platform_provider_execution", "analyst_binding_guard"),
    ("platform_business", "analyst_provider_turn_guard"),
)


def drop_platform(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT nspname FROM pg_namespace WHERE nspname LIKE 'platform\\_%' ESCAPE '\\'"
        ).fetchall()
        for (name,) in rows:
            connection.execute(f'DROP SCHEMA "{name}" CASCADE')


@pytest.fixture
def installed() -> Iterator[str]:
    assert DSN is not None
    dsn = validated_test_dsn(DSN)
    drop_platform(dsn)
    files = sorted(path for path in MIGRATION_ROOT.glob("*.up.sql") if path.name < "0082_")
    with psycopg.connect(dsn) as connection:
        for path in files:
            connection.execute(path.read_text(encoding="utf-8"))
    try:
        yield dsn
    finally:
        drop_platform(dsn)


def bodies(dsn: str) -> dict[str, str]:
    with psycopg.connect(dsn) as connection:
        rows = connection.execute(
            "SELECT n.nspname || '.' || p.proname, p.prosrc FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid=p.pronamespace "
            "WHERE n.nspname || '.' || p.proname = ANY(%s)",
            [[".".join(pair) for pair in FUNCTIONS]],
        ).fetchall()
    return dict(rows)


def test_up_replaces_only_owner_and_protocol_assumptions_and_down_restores_exactly(
    installed: str,
) -> None:
    before = bodies(installed)
    assert len(before) == 3
    runner = AdmissionGuardMigrationRunner(installed)

    runner.up()
    after = bodies(installed)
    assert after.keys() == before.keys()
    guard = after["platform_provider_execution.source_guard"]
    assert "b.owner_id=NEW.owner_id" not in guard
    assert "openai-compatible/1" in guard and "'openai_compatible'" in guard
    assert "COALESCE(NEW.requested_by,NEW.owner_id)" in guard
    assert (
        "t.owner_id=NEW.owner_id" not in after["platform_provider_execution.analyst_binding_guard"]
    )
    turn = after["platform_business.analyst_provider_turn_guard"]
    assert "a.owner_id=NEW.owner_id" not in turn and "q.owner_id=NEW.owner_id" not in turn
    assert "q.owner_id=a.owner_id" in turn

    runner.up()
    assert bodies(installed) == after

    runner.down()
    assert bodies(installed) == before
    runner.down()
    assert bodies(installed) == before
    runner.up()
    assert bodies(installed) == after


def test_up_refuses_when_a_reviewed_statement_differs(installed: str) -> None:
    with psycopg.connect(installed) as connection:
        source = connection.execute(
            "SELECT pg_get_functiondef('platform_provider_execution.analyst_binding_guard()'"
            "::regprocedure)"
        ).fetchone()
        assert source is not None
        connection.execute(source[0].replace("t.owner_id=NEW.owner_id", "t.owner_id<>NEW.owner_id"))
    with pytest.raises(psycopg.errors.RaiseException, match="prerequisite differs"):
        AdmissionGuardMigrationRunner(installed).up()
