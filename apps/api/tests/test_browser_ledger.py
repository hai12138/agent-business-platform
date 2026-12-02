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


@pytest.fixture(autouse=True)
def _remove_scratch_tables(request: pytest.FixtureRequest) -> Any:
    """Scratch tables must not outlive the test: the real session suites own these names."""
    dst = request.getfixturevalue("databases")[1] if "databases" in request.fixturenames else None
    yield
    if dst is not None:
        with psycopg.connect(dst, autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS platform_browser CASCADE")
            c.execute("DROP TABLE IF EXISTS platform_conversation.session_attachment_calls")
            if c.execute(
                "SELECT count(*) FROM information_schema.columns WHERE table_schema='platform_conversation' AND table_name='heads'"
            ).fetchone() == (1,):
                c.execute("DROP TABLE platform_conversation.heads")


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


UP19 = ROOT / "migrations/platform/0119_browser_session_calls.up.sql"
UP20_TEXT = ROOT / "migrations/platform/0120_browser_takeover.up.sql"
UP21_TEXT = ROOT / "migrations/platform/0121_browser_task_grant.up.sql"
DOWN19 = ROOT / "migrations/platform/0119_browser_session_calls.down.sql"
BROWSER_TOOLS = (
    "browser_open",
    "browser_read",
    "browser_follow_link",
    "browser_scroll",
    "browser_type",
    "browser_accounts",
    "browser_login",
    "browser_act",
    "browser_ask_user",
)


@pg
def test_migration_0119_lets_the_session_ledger_keep_browser_calls(
    databases: tuple[str, str],  # noqa: F811
) -> None:  # noqa: F811
    _src, dst = databases
    with psycopg.connect(dst, autocommit=True) as c:
        c.execute("CREATE SCHEMA IF NOT EXISTS platform_conversation")
        c.execute("DROP TABLE IF EXISTS platform_conversation.session_attachment_calls")
        c.execute(
            "CREATE TABLE platform_conversation.session_attachment_calls (id uuid PRIMARY KEY, tool_name text NOT NULL,"
            " CONSTRAINT session_attachment_calls_tool_name_check CHECK (tool_name IN ('list_attachments','read_attachment',"
            "'current_time','search_knowledge','query_process_metrics','show_chart')))"
        )
        with pytest.raises(
            psycopg.errors.CheckViolation
        ):  # the defect: the first browser call failed the turn
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_accounts')",
                (uuid.uuid4(),),
            )
        c.execute(UP19.read_text(encoding="utf-8"))
        for tool in (*BROWSER_TOOLS, "show_chart", "current_time"):
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, %s)",
                (uuid.uuid4(), tool),
            )
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_drag')",
                (uuid.uuid4(),),
            )
        with pytest.raises(psycopg.errors.Error):
            c.execute(DOWN19.read_text(encoding="utf-8"))  # retained calls block the down
        c.execute(
            "DELETE FROM platform_conversation.session_attachment_calls WHERE tool_name LIKE 'browser\\_%'"
        )
        c.execute(DOWN19.read_text(encoding="utf-8"))
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_open')",
                (uuid.uuid4(),),
            )
        c.execute(UP19.read_text(encoding="utf-8"))
        c.execute("DROP TABLE platform_conversation.session_attachment_calls")


def test_every_browser_tool_is_allowed_by_the_ledger_and_typed_text_is_not_stored() -> None:
    from agent_platform_api.agent.agent_session_worker import _stored_input

    allowed = set(
        (
            UP19.read_text(encoding="utf-8")
            + UP20_TEXT.read_text(encoding="utf-8")
            + UP21_TEXT.read_text(encoding="utf-8")
        )
        .replace("'", " ")
        .replace(",", " ")
        .split()
    )
    assert set(BROWSER_TOOLS) | {"browser_handoff", "browser_plan"} == set(BROWSER_TOOL_NAMES)
    assert (
        set(BROWSER_TOOL_NAMES) <= allowed
    )  # 0119, 0120 and 0121 together allow every browser tool
    stored = _stored_input("browser_type", {"ref": 3, "text": "s3cret-password"})
    assert stored == {"ref": 3, "text": None, "text_length": 15} and "s3cret" not in repr(stored)
    assert _stored_input("browser_open", {"url": "https://example.com"}) == {
        "url": "https://example.com"
    }
    assert _stored_input(
        "browser_login", {"account_id": "a", "username_ref": 1, "password_ref": 2}
    ) == {"account_id": "a", "username_ref": 1, "password_ref": 2}
    assert _stored_input("browser_type", "not a dict") == {}
