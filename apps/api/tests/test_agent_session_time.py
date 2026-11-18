"""Server-clock time guidance, the current_time tool and its retained calls."""

import inspect
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_access_postgres import database as database  # noqa: F401 -- fixture

from agent_platform_api.agent import agent_session_worker, session_time
from agent_platform_api.agent.agent_session import fixed_tools, tools_hash
from agent_platform_api.agent.agent_session_worker import DshAgentSessionWorker


def test_line_names_weekday_and_neighbouring_dates_in_the_platform_zone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_TIMEZONE", raising=False)
    text, label = session_time.time_line(datetime(2026, 11, 18, 9, 16, tzinfo=UTC))
    assert label == "Asia/Shanghai"
    assert text.startswith("当前时间：2026-11-18 星期三 17:16（Asia/Shanghai）。")
    assert "昨天 2026-11-17，今天 2026-11-18，明天 2026-11-19。" in text
    assert "YYYY-MM-DD" in text


@pytest.mark.parametrize(
    ("utc", "today", "yesterday", "tomorrow", "weekday"),
    [
        (
            datetime(2026, 11, 30, 20, 0, tzinfo=UTC),
            "2026-12-01",
            "2026-11-30",
            "2026-12-02",
            "星期二",
        ),
        (
            datetime(2026, 12, 31, 17, 0, tzinfo=UTC),
            "2027-01-01",
            "2026-12-31",
            "2027-01-02",
            "星期五",
        ),
        (
            datetime(2028, 2, 28, 12, 0, tzinfo=UTC),
            "2028-02-28",
            "2028-02-27",
            "2028-02-29",
            "星期一",
        ),
    ],
)
def test_month_year_and_leap_boundaries(
    utc: datetime,
    today: str,
    yesterday: str,
    tomorrow: str,
    weekday: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_TIMEZONE", raising=False)
    text, _ = session_time.time_line(utc)
    assert f"{today} {weekday}" in text
    assert f"昨天 {yesterday}，今天 {today}，明天 {tomorrow}" in text


def test_fixed_offset_fallback_only_for_the_default_zone(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(_name: str) -> None:
        raise KeyError("no zone database")

    monkeypatch.setattr(session_time, "ZoneInfo", missing)
    monkeypatch.delenv("PLATFORM_TIMEZONE", raising=False)
    text, label = session_time.time_line(datetime(2026, 11, 18, 9, 16, tzinfo=UTC))
    assert label == "+08:00（固定偏移）" and "17:16（+08:00（固定偏移））" in text
    monkeypatch.setenv("PLATFORM_TIMEZONE", "Europe/Paris")
    with pytest.raises(ValueError, match="platform_timezone_invalid"):
        session_time.validate_platform_timezone()


def test_invalid_timezone_fails_startup_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PLATFORM_TIMEZONE", "Nope/Zone")
    with pytest.raises(ValueError, match="platform_timezone_invalid"):
        session_time.validate_platform_timezone()
    monkeypatch.setenv("PLATFORM_TIMEZONE", "UTC")
    assert session_time.validate_platform_timezone() == "UTC"


def test_run_line_comes_from_the_turns_persisted_created_at() -> None:
    source = inspect.getsource(agent_session_worker.DshAgentSessionWorker._run)
    assert "time_line(accepted.created_at)" in source
    assert '"time_line": time_text' in source and '"timezone": zone_label' in source


def worker_with(calls: list[dict]) -> DshAgentSessionWorker:  # type: ignore[type-arg]
    value = DshAgentSessionWorker.__new__(DshAgentSessionWorker)
    value.attachments = None
    value.repository = SimpleNamespace(  # type: ignore[assignment]
        add_attachment_call=calls.append, add_tool_call=lambda _call: calls.append({"bad": 1})
    )
    return value


def test_current_time_tool_returns_the_server_time_and_is_logged() -> None:
    calls: list[dict] = []  # type: ignore[type-arg]
    worker = worker_with(calls)
    ids = (uuid4(), uuid4(), uuid4())
    outcome = worker._attachment_tool(
        {"name": "current_time", "args": {}, "id": "1"},
        *ids,
        SimpleNamespace(id=uuid4()),
        uuid4(),
        {},  # type: ignore[arg-type]
    )
    assert outcome["result"]["time"].startswith("当前时间：")
    assert calls[0]["tool_name"] == "current_time" and calls[0]["status"] == "ok"
    bad = worker._attachment_tool(
        {"name": "current_time", "args": {"x": 1}, "id": "2"},
        *ids,
        SimpleNamespace(id=uuid4()),
        uuid4(),
        {},  # type: ignore[arg-type]
    )
    assert bad == {"error": "session_tool_input_invalid"} and calls[1]["status"] == "error"
    assert all("bad" not in call for call in calls)


def test_hash_covers_the_clock_tool_and_attachment_tools_only_when_offered() -> None:
    assert [t["name"] for t in fixed_tools(False)] == ["current_time"]
    assert [t["name"] for t in fixed_tools(True)] == [
        "current_time",
        "list_attachments",
        "read_attachment",
    ]
    assert tools_hash((), fixed_tools(False)) != tools_hash((), fixed_tools(True))
    assert tools_hash((), fixed_tools(False)) != tools_hash(())


def test_migration_0098_up_down_up_and_down_refuses_retained_calls(database: str) -> None:  # noqa: F811
    import psycopg

    from agent_platform_api.persistence.agent_session_attachment_migrations import (
        AgentSessionAttachmentCallMigrationRunner,
    )
    from agent_platform_api.persistence.agent_session_current_time_migrations import (
        AgentSessionCurrentTimeMigrationRunner,
    )

    with psycopg.connect(database) as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS platform_conversation")
        connection.execute(
            "CREATE TABLE platform_conversation.session_runs (id uuid, turn_id uuid, "
            "conversation_id uuid, owner_id uuid, UNIQUE (id, turn_id, conversation_id, owner_id))"
        )
    AgentSessionAttachmentCallMigrationRunner(database).up()
    runner = AgentSessionCurrentTimeMigrationRunner(database)
    try:
        runner.up()
        assert runner.is_applied()
        runner.down()
        assert not runner.is_applied()
        runner.up()
        ids = [uuid4() for _ in range(4)]
        with psycopg.connect(database) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_runs VALUES (%s,%s,%s,%s)", ids
            )
            connection.execute(
                "INSERT INTO platform_conversation.session_attachment_calls (id,run_id,turn_id,"
                "conversation_id,owner_id,tool_name,input,status,created_at,integrity_hash) "
                "VALUES (%s,%s,%s,%s,%s,'current_time','{}','ok',now(),%s)",
                [uuid4(), *ids, "a" * 64],
            )
        with pytest.raises(psycopg.Error, match="current_time calls retained"):
            runner.down()
    finally:
        with psycopg.connect(database) as connection:
            connection.execute("DROP SCHEMA platform_conversation CASCADE")
