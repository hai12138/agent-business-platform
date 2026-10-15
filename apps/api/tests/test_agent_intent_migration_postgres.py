"""0073 additive Agent intent evidence on a fresh isolated platform schema only."""

from collections.abc import Iterator

import psycopg
import pytest
from test_access_postgres import DSN, validated_test_dsn

from agent_platform_api.persistence.agent_intent_provider_migrations import (
    AgentIntentProviderMigrationRunner,
)
from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

CONSTRAINTS = (
    "routing_claims_check",
    "assistant_responses_check",
    "runtime_test_claims_check",
    "claim_source_check",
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
    files = sorted(path for path in MIGRATION_ROOT.glob("*.up.sql") if path.name < "0073_")
    with psycopg.connect(dsn) as connection:
        for path in files:
            connection.execute(path.read_text(encoding="utf-8"))
    try:
        yield dsn
    finally:
        drop_platform(dsn)


def snapshot(dsn: str) -> tuple[dict[str, str], str]:
    with psycopg.connect(dsn) as connection:
        constraints = connection.execute(
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conname=ANY(%s)",
            (list(CONSTRAINTS),),
        ).fetchall()
        row = connection.execute(
            "SELECT prosrc FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
            "WHERE n.nspname='platform_provider_execution' AND p.proname='source_guard'"
        ).fetchone()
    assert row is not None
    return dict(constraints), row[0]


def test_up_widens_only_agent_evidence_and_down_restores_0072(installed: str) -> None:
    before = snapshot(installed)
    assert set(before[0]) == set(CONSTRAINTS)
    assert "encrypted_postgres" in before[1] and "agent_intent" not in before[1]
    runner = AgentIntentProviderMigrationRunner(installed)

    runner.up()
    constraints, guard = after = snapshot(installed)
    assert "agent_intent" in constraints["claim_source_check"]
    for name in CONSTRAINTS[:3]:
        assert "real_provider" in constraints[name] and "test_adapter" in constraints[name]
    assert guard.count("encrypted_postgres") == before[1].count("encrypted_postgres") == 2
    assert "agent-intent-classification/1" in guard and "evidence_kind'='real_provider'" in guard

    runner.down()
    assert snapshot(installed) == before
    runner.up()
    assert snapshot(installed) == after
