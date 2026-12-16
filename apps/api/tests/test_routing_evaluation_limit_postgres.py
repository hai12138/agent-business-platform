# ruff: noqa: E501
"""CR-ROUTING-EVAL-LIMIT-20261216: the database accepts a test set of up to 1000 cases."""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN

ROOT = Path(__file__).resolve().parents[3]
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]
TABLES = {
    "routing_evaluation_results": 0,
    "routing_evaluation_outbox": -1,
    "routing_evaluation_overrides": 0,
    "routing_evaluation_follow_ups": 0,
    "routing_evaluation_chat_turns": 0,
}


@pytest.fixture(scope="module")
def database() -> Iterator[str]:
    assert DSN is not None
    name = "abp_evalimit_" + uuid4().hex[:8]
    dsn = DSN.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(DSN, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    sys.path.insert(0, str(ROOT))
    try:
        from tools.deploy.migrate import migrate

        migrate(dsn, out=lambda _line: None)
        yield dsn
    finally:
        with psycopg.connect(DSN, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def definition(connection: psycopg.Connection, name: str) -> str:
    row = connection.execute(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE connamespace='platform_agent'::regnamespace AND conname=%s",
        (name,),
    ).fetchone()
    assert row is not None
    return re.sub(r"\s+", " ", row[0])


def test_every_case_bound_allows_a_thousand_cases(database: str) -> None:
    with psycopg.connect(database) as connection:
        runs = definition(connection, "routing_evaluation_runs_check")
        assert "<= 1000" in runs and "<= 50)" not in runs and ">= 1)" in runs
        for table in TABLES:
            assert "case_index <= 999" in definition(connection, f"{table}_case_index_check"), table


def test_the_limit_migration_goes_down_and_up_again(database: str) -> None:
    root = ROOT / "migrations/platform/0167_routing_evaluation_case_limit."
    with psycopg.connect(database, autocommit=True) as connection:
        connection.execute((root.parent / (root.name + "down.sql")).read_text())
        assert "case_index <= 49" in definition(
            connection, "routing_evaluation_results_case_index_check"
        )
        assert "<= 50)" in definition(connection, "routing_evaluation_runs_check")
        connection.execute((root.parent / (root.name + "up.sql")).read_text())
        assert "case_index <= 999" in definition(
            connection, "routing_evaluation_results_case_index_check"
        )
