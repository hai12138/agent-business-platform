"""Analytics ledger items appear at their turn position among the other session items."""
# ruff: noqa: E501

from __future__ import annotations

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from agent_platform_api.persistence import agent_session_repository as module

T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
RUN = uuid.uuid4()


class Cursor:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._rows


class Connection:
    def __init__(
        self,
        items: list[tuple[Any, ...]],
        analytics: list[tuple[Any, ...]],
        browser: list[tuple[Any, ...]] | None = None,
        pending: list[tuple[Any, ...]] | None = None,
        takeovers: list[tuple[Any, ...]] | None = None,
        grants: list[tuple[Any, ...]] | None = None,
    ) -> None:
        self.items, self.analytics, self.browser = items, analytics, browser
        self.pending, self.takeovers, self.grants = pending, takeovers, grants

    def execute(self, query: str, params: object = None) -> Cursor:
        if "session_runs')" in query:
            return Cursor([(True,)])
        if "FROM platform_conversation.session_runs r" in query:
            return Cursor([(RUN, "completed", None)])
        if "action_offers')" in query:
            return Cursor([(False,)])
        if "to_regclass('platform_conversation.session_attachment_calls')" in query:
            return Cursor([("platform_conversation.session_attachment_calls",)])
        if "to_regclass('platform_browser.task_grant')" in query:
            return Cursor(
                [("platform_browser.task_grant",) if self.grants is not None else (None,)]
            )
        if "platform_browser.task_grant" in query:
            return Cursor(self.grants or [])
        if "to_regclass('platform_browser.takeover')" in query:
            return Cursor(
                [("platform_browser.takeover",) if self.takeovers is not None else (None,)]
            )
        if "platform_browser.takeover" in query:
            return Cursor(self.takeovers or [])
        if "to_regclass('platform_browser.pending_action')" in query:
            return Cursor(
                [("platform_browser.pending_action",) if self.pending is not None else (None,)]
            )
        if "platform_browser.pending_action" in query:
            return Cursor(self.pending or [])
        if "to_regclass('platform_browser.step')" in query:
            return Cursor([("platform_browser.step",) if self.browser is not None else (None,)])
        if "platform_browser.step" in query:
            return Cursor(self.browser or [])
        if "session_attachment_calls" in query:
            return Cursor(self.analytics)
        return Cursor(self.items)


def text(seq: int, at: datetime, body: str) -> tuple[Any, ...]:
    return (seq, "text", body, None, None, None, None, None, None, None, None, None, at)


def tool(seq: int, at: datetime, name: str) -> tuple[Any, ...]:
    return (
        seq,
        "tool",
        None,
        name,
        "Query",
        None,
        "ok",
        {"fields": []},
        None,
        None,
        None,
        "能力",
        at,
    )


def view(
    monkeypatch: pytest.MonkeyPatch,
    items: list[tuple[Any, ...]],
    analytics: list[tuple[Any, ...]],
    browser: list[tuple[Any, ...]] | None = None,
    pending: list[tuple[Any, ...]] | None = None,
    takeovers: list[tuple[Any, ...]] | None = None,
    grants: list[tuple[Any, ...]] | None = None,
) -> list[dict[str, Any]]:
    @contextmanager
    def connect(_dsn: str, **_kw: object) -> Any:
        yield Connection(items, analytics, browser, pending, takeovers, grants)

    monkeypatch.setattr(module, "platform_connection", connect)
    result = module.PostgresAgentSessionRepository("dsn").view(uuid.uuid4())
    assert result is not None
    return list(result["items"])


def describe(items: list[dict[str, Any]]) -> list[str]:
    return [i["text"] if i["kind"] == "text" else i["tool_name"] for i in items]


def test_analytics_calls_sit_between_the_messages_and_tools_around_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    items = [
        text(1, T0, "先说明"),
        tool(2, T0 + timedelta(seconds=10), "query_1"),
        text(3, T0 + timedelta(seconds=30), "最后总结"),
    ]
    analytics = [
        ("query_process_metrics", "ok", {"result_id": "r"}, None, T0 + timedelta(seconds=20)),
        ("show_chart", "ok", {"type": "bar"}, None, T0 + timedelta(seconds=25)),
    ]
    assert describe(view(monkeypatch, items, analytics)) == [
        "先说明",
        "query_1",
        "query_process_metrics",
        "show_chart",
        "最后总结",
    ]


def test_ties_and_edges_keep_existing_order_first(monkeypatch: pytest.MonkeyPatch) -> None:
    items = [text(1, T0, "a"), text(2, T0, "b")]
    early: list[tuple[Any, ...]] = [
        ("query_process_metrics", "ok", {}, None, T0 - timedelta(seconds=1))
    ]
    same: list[tuple[Any, ...]] = [("show_chart", "error", None, "analytics_call_limit", T0)]
    late: list[tuple[Any, ...]] = [("show_chart", "ok", {}, None, T0 + timedelta(hours=1))]
    assert describe(view(monkeypatch, items, early)) == ["query_process_metrics", "a", "b"]
    assert describe(view(monkeypatch, items, same)) == ["a", "b", "show_chart"]
    assert describe(view(monkeypatch, items, late)) == ["a", "b", "show_chart"]
    shown = view(monkeypatch, [], same)[0]
    assert (
        shown["capability_name"] == "流程数据分析"
        and shown["status"] == "error"
        and shown["error_code"] == "analytics_call_limit"
    )


def test_browser_steps_sit_at_their_turn_position_and_carry_no_typed_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    step = uuid.uuid4()
    items = [text(1, T0, "我来看看"), text(2, T0 + timedelta(seconds=30), "看完了")]
    browser: list[tuple[Any, ...]] = [
        (
            step,
            "browser_open",
            "https://example.com/",
            "示例",
            "打开网址",
            True,
            "ok",
            None,
            T0 + timedelta(seconds=10),
        ),
        (
            uuid.uuid4(),
            "browser_type",
            "https://example.com/",
            "示例",
            "输入文字到元素 3（8 个字符，内容不记录）",
            False,
            "error",
            "element_not_found",
            T0 + timedelta(seconds=20),
        ),
    ]
    shown = view(monkeypatch, items, [], browser)
    assert describe(shown) == ["我来看看", "browser_open", "browser_type", "看完了"]
    assert shown[1]["capability_name"] == "浏览器操作" and shown[1]["result"]["step_id"] == str(
        step
    )
    assert shown[1]["result"]["has_screenshot"] is True and shown[2]["status"] == "error"
    assert (
        shown[2]["error_code"] == "element_not_found"
        and "内容不记录" in shown[2]["result"]["action"]
    )
    assert describe(view(monkeypatch, items, [], None)) == [
        "我来看看",
        "看完了",
    ]  # no table, no steps


def test_pending_browser_actions_sit_at_their_turn_position(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ident = uuid.uuid4()
    items = [text(1, T0, "要提交了"), text(2, T0 + timedelta(seconds=30), "等你确认")]
    pending: list[tuple[Any, ...]] = [(ident, "act", "pending", T0 + timedelta(seconds=10))]
    shown = view(monkeypatch, items, [], None, pending)
    assert describe(shown) == ["要提交了", "browser_act", "等你确认"]
    assert shown[1]["result"] == {"pending_id": str(ident), "state": "pending", "pending": True}
    asked = view(monkeypatch, [], [], None, [(ident, "ask_user", "answered", T0)])
    assert asked[0]["tool_name"] == "browser_ask_user" and asked[0]["result"]["state"] == "answered"


def test_takeovers_sit_at_their_turn_position(monkeypatch: pytest.MonkeyPatch) -> None:
    ident = uuid.uuid4()
    items = [text(1, T0, "遇到滑块"), text(2, T0 + timedelta(seconds=30), "等你处理")]
    shown = view(monkeypatch, items, [], None, None, [(ident, "open", T0 + timedelta(seconds=10))])
    assert describe(shown) == ["遇到滑块", "browser_handoff", "等你处理"]
    assert shown[1]["result"] == {"takeover_id": str(ident), "state": "open", "takeover": True}


def test_task_plans_sit_at_their_turn_position(monkeypatch: pytest.MonkeyPatch) -> None:
    ident = uuid.uuid4()
    items = [text(1, T0, "先定计划"), text(2, T0 + timedelta(seconds=30), "等你确认")]
    shown = view(
        monkeypatch, items, [], None, None, None, [(ident, "proposed", T0 + timedelta(seconds=10))]
    )
    assert describe(shown) == ["先定计划", "browser_plan", "等你确认"]
    assert shown[1]["result"] == {"plan_id": str(ident), "state": "proposed", "plan": True}
    assert shown[1]["tool_kind"] == "Action"
