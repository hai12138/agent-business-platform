# ruff: noqa: E501
"""Migration 0105 surgically rewrites two live guard functions; up/down/up must be exact."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest

from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)

TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set"),
]
FIXTURES = Path(__file__).parent / "fixtures"
SOURCE = "platform_provider_execution.source_guard()"
DISPATCH = "platform_knowledge_execution.dispatch_guard()"


def definition(connection: psycopg.Connection, name: str) -> str:
    row = connection.execute("SELECT pg_get_functiondef(%s::regprocedure)", (name,)).fetchone()
    assert row is not None
    return str(row[0])


def test_0105_up_down_up_rewrites_the_guards_and_restores_them_exactly() -> None:
    assert TEST_DATABASE_URL is not None
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    source = (FIXTURES / "source_guard_before_0105.sql").read_text(encoding="utf-8")
    dispatch = (FIXTURES / "dispatch_guard_before_0105.sql").read_text(encoding="utf-8")
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
        for schema in ("platform_provider_execution", "platform_knowledge_execution"):
            connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            connection.execute(f"CREATE SCHEMA {schema}")
        connection.execute(
            "CREATE TABLE platform_knowledge_execution.command (id uuid, status text, budget_id uuid)"
        )
        connection.execute("CREATE TABLE platform_provider_execution.admission (payload jsonb)")
        connection.execute(source)
        connection.execute(dispatch)
        before_source, before_dispatch = (
            definition(connection, SOURCE),
            definition(connection, DISPATCH),
        )
    try:
        runner.up_remove_model_limits()
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            after = definition(connection, SOURCE)
            assert "(price->>'max_tokens')::bigint BETWEEN 1 AND 393216" in after
            assert "NOT price ? 'max_tokens'" in after
            assert "NEW.output_tokens<=(price->>'max_tokens')::bigint" not in after
            assert "NEW.cost_minor_units>c.reserved_minor_units" not in after
            assert "spent+NEW.reserved_minor_units>a.total_minor_units" not in after
            assert "attempts>=a.attempt_limit" in after
            assert "knowledge_budget_exhausted" not in definition(connection, DISPATCH)
        runner.up_remove_model_limits()  # idempotent re-run keeps the same text
        runner.down_remove_model_limits()
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            assert definition(connection, SOURCE) == before_source
            assert definition(connection, DISPATCH) == before_dispatch
        runner.up_remove_model_limits()
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            assert "NOT price ? 'max_tokens'" in definition(connection, SOURCE)
    finally:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            for schema in ("platform_provider_execution", "platform_knowledge_execution"):
                connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
