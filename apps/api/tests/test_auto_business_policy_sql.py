# ruff: noqa: E501
"""The database guard and the application agree on which Business rules are the old auto-created ones."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterator
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

import psycopg
import pytest
from psycopg.types.json import Jsonb

from agent_platform_api.capability.egress import EgressPolicy, is_auto_business_policy

DSN = os.getenv("S1_TEST_DATABASE_URL")
ROOT = Path(__file__).resolve().parents[3]
UP = (ROOT / "migrations/platform/0161_analyst_egress_business_optional.up.sql").read_text()
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="S1_TEST_DATABASE_URL is not set"),
]
BUSINESS, MIMO, DEEPSEEK = uuid4(), uuid4(), uuid4()


@pytest.fixture
def connection() -> Iterator[psycopg.Connection]:
    assert DSN is not None
    with psycopg.connect(DSN, autocommit=True) as c:
        existed = c.execute("SELECT to_regnamespace('platform_provider_execution')").fetchone()[0]
        if existed is None:
            c.execute("CREATE SCHEMA platform_provider_execution")
        functions_only = UP[: UP.index("DO $migration$")]
        c.execute(functions_only)
        try:
            yield c
        finally:
            c.execute(
                "DROP FUNCTION platform_provider_execution.is_auto_business_policy(uuid, integer, jsonb)"
            )
            c.execute("DROP FUNCTION platform_provider_execution.uuid5_url(text)")
            c.execute("DROP FUNCTION platform_provider_execution.sha1_bytes(bytea)")
            if existed is None:
                c.execute("DROP SCHEMA platform_provider_execution")


def policy(destination: object = MIMO, **changes: object) -> EgressPolicy:
    values: dict[str, object] = {
        "id": uuid5(NAMESPACE_URL, f"s6-dsh-core:{destination}:{BUSINESS}"),
        "revision": 1, "scope": "business", "business_id": BUSINESS, "environment": "TEST",
        "destinations": (destination,), "classifications": ("Public",),
    }  # fmt: skip
    values.update(changes)
    return EgressPolicy(**values)  # type: ignore[arg-type]


def sql_says(c: psycopg.Connection, value: EgressPolicy) -> bool:
    row = c.execute(
        "SELECT platform_provider_execution.is_auto_business_policy(%s,%s,%s)",
        (value.id, value.revision, Jsonb(value.model_dump(mode="json"))),
    ).fetchone()
    assert row is not None
    return bool(row[0])


def test_sha1_and_uuid5_match_the_python_implementations(connection: psycopg.Connection) -> None:
    for message in (b"", b"abc", b"a" * 55, b"a" * 56, b"a" * 64, b"a" * 119, b"x" * 1000):
        got = connection.execute(
            "SELECT encode(platform_provider_execution.sha1_bytes(%s::bytea),'hex')", (message,)
        ).fetchone()
        assert got is not None and got[0] == hashlib.sha1(message).hexdigest()
    name = f"s6-dsh-core:{MIMO}:{BUSINESS}"
    row = connection.execute("SELECT platform_provider_execution.uuid5_url(%s)", (name,)).fetchone()
    assert row is not None and row[0] == uuid5(NAMESPACE_URL, name)


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"revision": 2},
        {"enabled": False},
        {"effect": "deny"},
        {"classifications": ("Public", "Internal")},
        {"destinations": (MIMO, DEEPSEEK)},
        {"id": uuid4()},
        {"environment": "PROD"},
        {"scope": "platform", "business_id": None},
    ],
)
def test_sql_and_python_agree_on_what_an_auto_rule_is(
    connection: psycopg.Connection, changes: dict[str, object]
) -> None:
    try:
        value = policy(**changes)
    except ValueError:
        pytest.skip("not a valid policy")
    assert sql_says(connection, value) == is_auto_business_policy(value)
    assert is_auto_business_policy(value) == (changes == {})
