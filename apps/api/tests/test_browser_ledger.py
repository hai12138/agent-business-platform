# mypy: disable-error-code="attr-defined,no-untyped-call"
# ruff: noqa: E501
"""Browser audit ledger (migration 0117) and the browser tools in the agent tool rules."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from test_analytics_postgres import ADMIN
from test_process_analytics import databases  # noqa: F401 - fixture

from agent_platform_api.agent.agent_session import fixed_tools, offered_fixed_tool_names
from agent_platform_api.agent.api import BASE_CAPABILITY_CATALOG
from agent_platform_api.browser.ledger import PostgresBrowserLedger
from agent_platform_api.browser.tools import BROWSER_TOOL_NAMES, browser_tools
from agent_platform_api.browser.wiring import browser_session_args

pg = pytest.mark.skipif(ADMIN is None, reason="test DB required")
ROOT = Path(__file__).resolve().parents[3]
UP = ROOT / "migrations/platform/0117_browser_steps.up.sql"
DOWN = ROOT / "migrations/platform/0117_browser_steps.down.sql"
CONVERSATION, OWNER, OTHER = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def prepare(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute("DROP SCHEMA IF EXISTS platform_browser CASCADE")
        c.execute("CREATE SCHEMA IF NOT EXISTS platform_conversation")
        c.execute("CREATE TABLE IF NOT EXISTS platform_conversation.heads (id uuid PRIMARY KEY)")
        c.execute(
            "INSERT INTO platform_conversation.heads VALUES (%s) ON CONFLICT DO NOTHING",
            (CONVERSATION,),
        )
        c.execute(UP.read_text(encoding="utf-8"))


def step(**over: Any) -> dict[str, Any]:
    return {
        "conversation_id": CONVERSATION,
        "turn_id": uuid.uuid4(),
        "run_id": uuid.uuid4(),
        "owner_id": OWNER,
        "tool_name": "browser_open",
        "url": "https://example.com/",
        "page_title": "示例",
        "action": "打开网址",
        "screenshot": None,
        "outcome": "ok",
        "error_code": None,
        "duration_ms": 12,
    } | over


@pg
def test_migration_0117_up_down_up_and_retention(databases: tuple[str, str]) -> None:  # noqa: F811
    _src, dst = databases
    prepare(dst)
    ledger = PostgresBrowserLedger(dst)
    identity = ledger.record(step())
    with psycopg.connect(dst, autocommit=True) as c:
        with pytest.raises(psycopg.errors.Error):
            c.execute(DOWN.read_text(encoding="utf-8"))  # steps are retained
        c.execute("DELETE FROM platform_browser.step WHERE id = %s", (identity,))
        c.execute(DOWN.read_text(encoding="utf-8"))
        assert c.execute("SELECT to_regnamespace('platform_browser')").fetchone() == (None,)
        c.execute(UP.read_text(encoding="utf-8"))
        assert c.execute("SELECT count(*) FROM platform_browser.step").fetchone() == (0,)


@pg
def test_steps_screenshots_ownership_and_conversation_retention(databases: tuple[str, str]) -> None:  # noqa: F811
    _src, dst = databases
    prepare(dst)
    ledger = PostgresBrowserLedger(dst)
    png = b"\x89PNG\r\n\x1a\n" + b"x" * 100
    shot = ledger.record(step(screenshot=png, tool_name="browser_read", action="读取页面"))
    failed = ledger.record(
        step(outcome="error", error_code="url_blocked:address_blocked", url=None, page_title=None)
    )
    assert ledger.screenshot(shot, OWNER) == png
    assert ledger.screenshot(shot, OTHER) is None  # only the conversation's owner
    assert ledger.screenshot(failed, OWNER) is None
    with psycopg.connect(dst, autocommit=True) as c:
        row = c.execute("SELECT sha256, byte_length FROM platform_browser.screenshot").fetchone()
        assert row == (hashlib.sha256(png).hexdigest(), len(png))
        rows = c.execute(
            "SELECT tool_name, outcome, error_code, action FROM platform_browser.step ORDER BY created_at, id"
        ).fetchall()
        assert {r[0] for r in rows} == {"browser_read", "browser_open"} and any(
            r[2] == "url_blocked:address_blocked" for r in rows
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_browser.step (id, conversation_id, turn_id, run_id, owner_id, tool_name, action, outcome, duration_ms) VALUES (%s,%s,%s,%s,%s,'browser_act','x','ok',1)",
                (uuid.uuid4(), CONVERSATION, uuid.uuid4(), uuid.uuid4(), OWNER),
            )
        c.execute(
            "DELETE FROM platform_conversation.heads WHERE id = %s", (CONVERSATION,)
        )  # the conversation goes
        assert c.execute(
            "SELECT (SELECT count(*) FROM platform_browser.step), (SELECT count(*) FROM platform_browser.screenshot)"
        ).fetchone() == (0, 0)


def test_the_catalog_lists_the_browser_capability_and_the_tools_follow_it() -> None:
    entry = next(c for c in BASE_CAPABILITY_CATALOG if c.id == "browser")
    assert entry.name == "浏览器操作" and entry.requires is None

    def names(*a: Any) -> set[str]:
        return {str(t["name"]) for t in fixed_tools(*a)}

    assert names(False, False, ("current_time",), (), True) == {
        "current_time"
    }  # not listed: off by default
    assert names(False, False, ("browser",), (), True) == set(BROWSER_TOOL_NAMES)
    assert names(False, False, ("browser",), (), False) == set()  # no sandbox configured
    assert names(False, False, None, (), True) == {
        "current_time"
    }  # legacy configurations never get it
    assert offered_fixed_tool_names(False, False, ("browser",), (), True) == frozenset(
        BROWSER_TOOL_NAMES
    )
    assert {t["name"] for t in browser_tools()} == set(BROWSER_TOOL_NAMES)


def test_wiring_is_off_unless_a_sandbox_endpoint_is_configured() -> None:
    assert browser_session_args("dsn", {}) == {}
    assert browser_session_args("dsn", {"BROWSER_SANDBOX_ENDPOINT": "  "}) == {}
