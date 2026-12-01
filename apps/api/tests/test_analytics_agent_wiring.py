"""Process analytics wiring into the agent: base capability, offered tools, ledger migration."""
# ruff: noqa: E501

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any, get_args

import psycopg
import pytest
from psycopg import sql

from agent_platform_api.agent.agent_session import fixed_tools, offered_fixed_tool_names
from agent_platform_api.agent.api import BASE_CAPABILITY_CATALOG
from agent_platform_api.agent.domain import BaseCapabilityId

MANAGES_TENANCY = True
BUSINESSES = ((str(uuid.uuid4()), "测试业务"), (str(uuid.uuid4()), "报修"))
ROOT = Path(__file__).resolve().parents[3] / "migrations" / "platform"


def names(
    base: tuple[str, ...] | None, analytics: tuple[tuple[str, str], ...] = BUSINESSES
) -> set[str]:
    return set(offered_fixed_tool_names(False, False, base, analytics))


def test_process_analytics_is_a_listed_base_capability_needing_a_business() -> None:
    entry = next(item for item in BASE_CAPABILITY_CATALOG if item.id == "process_analytics")
    assert entry.name == "流程数据分析" and entry.requires == "business" and entry.description
    assert "process_analytics" in get_args(BaseCapabilityId)


def test_tools_are_offered_only_when_enabled_and_a_business_is_assembled() -> None:
    assert {"query_process_metrics", "show_chart"} <= names(("current_time", "process_analytics"))
    assert not {"query_process_metrics", "show_chart"} & names(("current_time",))  # not enabled
    assert not {"query_process_metrics", "show_chart"} & names(None)  # legacy list never adds it
    assert not {"query_process_metrics", "show_chart"} & names(
        ("process_analytics",), ()
    )  # nothing assembled


def test_the_query_tool_only_names_assembled_businesses_and_structured_choices() -> None:
    tool: Any = next(
        t
        for t in fixed_tools(False, False, ("process_analytics",), BUSINESSES)
        if t["name"] == "query_process_metrics"
    )
    properties = tool["parameters"]["properties"]
    assert properties["business"]["enum"] == [b[0] for b in BUSINESSES]
    assert "测试业务" in str(tool["description"]) and "报修" in str(tool["description"])
    assert tool["parameters"]["additionalProperties"] is False
    assert (
        "instance_count" in properties["metrics"]["items"]["enum"]
        and "overdue_count" not in properties["metrics"]["items"]["enum"]
    )
    assert set(properties["grain"]["enum"]) == {"day", "week", "month", "quarter", "year"}
    assert "sql" not in str(properties).lower()


ADMIN = os.getenv("S1_TEST_DATABASE_URL")


@pytest.mark.integration
@pytest.mark.skipif(ADMIN is None, reason="test DB required")
def test_ledger_migration_0112_allows_the_tools_and_down_is_guarded() -> None:
    assert ADMIN is not None
    schema = "t_" + uuid.uuid4().hex[:10]
    up = (
        (ROOT / "0112_session_analytics_calls.up.sql")
        .read_text(encoding="utf-8")
        .replace("platform_conversation", schema)
    )
    down = (
        (ROOT / "0112_session_analytics_calls.down.sql")
        .read_text(encoding="utf-8")
        .replace("platform_conversation", schema)
    )
    with psycopg.connect(ADMIN, autocommit=True) as c:
        c.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            c.execute(
                sql.SQL(
                    "CREATE TABLE {}.session_attachment_calls (tool_name text NOT NULL CONSTRAINT session_attachment_calls_tool_name_check CHECK (tool_name IN ('list_attachments','read_attachment','current_time','search_knowledge')))"
                ).format(sql.Identifier(schema))
            )
            insert = sql.SQL("INSERT INTO {}.session_attachment_calls VALUES (%s)").format(
                sql.Identifier(schema)
            )
            with pytest.raises(psycopg.errors.CheckViolation):
                c.execute(insert, ("query_process_metrics",))
            c.execute(up)
            c.execute(insert, ("query_process_metrics",))
            c.execute(insert, ("show_chart",))
            with pytest.raises(psycopg.Error):
                c.execute(down)
            c.execute(
                sql.SQL("DELETE FROM {}.session_attachment_calls").format(sql.Identifier(schema))
            )
            c.execute(down)
            with pytest.raises(psycopg.errors.CheckViolation):
                c.execute(insert, ("show_chart",))
        finally:
            c.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
