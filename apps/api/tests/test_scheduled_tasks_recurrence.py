# ruff: noqa: E501
"""CR-AGENT-SCHEDULED-TASKS: the fixed recurrence rules (platform zone Asia/Shanghai, UTC+8)."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from agent_platform_api.schedules.recurrence import (
    RecurrenceError,
    describe,
    end_date_of,
    next_due,
    normalize,
)

ZONE = ZoneInfo("Asia/Shanghai")


def local(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=ZONE).astimezone(UTC)


def due(
    rule: dict[str, object], after: str, anchor: str | None = None, end: str | None = None
) -> str | None:
    found = next_due(
        normalize(rule), local(after), ZONE, anchor=local(anchor or after), end_date=end
    )
    return None if found is None else found.astimezone(ZONE).strftime("%Y-%m-%d %H:%M")


def test_daily_workdays_weekly_and_monthly() -> None:
    assert due({"kind": "daily", "time": "08:00"}, "2026-12-17 07:59") == "2026-12-17 08:00"
    assert due({"kind": "daily", "time": "08:00"}, "2026-12-17 08:00") == "2026-12-18 08:00"
    # 2026-12-18 is a Friday: the next workday after Friday 09:00 is Monday
    assert due({"kind": "workdays", "time": "08:00"}, "2026-12-18 09:00") == "2026-12-21 08:00"
    assert (
        due({"kind": "weekly", "weekdays": [3, 1], "time": "18:30"}, "2026-12-17 10:00")
        == "2026-12-21 18:30"
    )
    assert (
        due({"kind": "monthly", "day_of_month": 31, "time": "09:00"}, "2027-02-01 00:00")
        == "2027-02-28 09:00"
    )
    assert (
        due({"kind": "monthly", "day_of_month": 15, "time": "09:00"}, "2026-12-15 09:01")
        == "2027-01-15 09:00"
    )


def test_once_and_the_end_date() -> None:
    once = {"kind": "once", "date": "2026-12-20", "time": "15:00"}
    assert due(once, "2026-12-17 10:00") == "2026-12-20 15:00"
    assert due(once, "2026-12-20 15:00") is None
    assert due({"kind": "daily", "time": "08:00"}, "2026-12-20 09:00", end="2026-12-20") is None
    assert (
        due({"kind": "daily", "time": "08:00"}, "2026-12-19 09:00", end="2026-12-20")
        == "2026-12-20 08:00"
    )


def test_intervals_follow_the_anchor_or_the_daily_window() -> None:
    every = {"kind": "interval", "every_minutes": 30}
    assert due(every, "2026-12-17 10:05", anchor="2026-12-17 10:00") == "2026-12-17 10:30"
    assert due(every, "2026-12-17 09:00", anchor="2026-12-17 10:00") == "2026-12-17 10:00"
    window = {
        "kind": "interval",
        "every_minutes": 120,
        "window_start": "08:00",
        "window_end": "18:00",
    }
    assert due(window, "2026-12-17 06:00") == "2026-12-17 08:00"
    assert due(window, "2026-12-17 09:00") == "2026-12-17 10:00"
    assert due(window, "2026-12-17 18:00") == "2026-12-18 08:00"
    assert due(window, "2026-12-17 17:30") == "2026-12-17 18:00"


@pytest.mark.parametrize(
    ("rule", "code"),
    [
        ({"kind": "hourly"}, "schedule_kind_invalid"),
        ({"kind": "daily", "time": "8:00"}, "schedule_time_invalid"),
        ({"kind": "daily", "time": "24:00"}, "schedule_time_invalid"),
        ({"kind": "once", "date": "2026-13-01", "time": "08:00"}, "schedule_date_invalid"),
        ({"kind": "weekly", "weekdays": [], "time": "08:00"}, "schedule_weekdays_invalid"),
        ({"kind": "weekly", "weekdays": [8], "time": "08:00"}, "schedule_weekdays_invalid"),
        ({"kind": "monthly", "day_of_month": 0, "time": "08:00"}, "schedule_day_invalid"),
        ({"kind": "interval", "every_minutes": 0}, "schedule_interval_invalid"),
        (
            {
                "kind": "interval",
                "every_minutes": 10,
                "window_start": "18:00",
                "window_end": "08:00",
            },
            "schedule_window_invalid",
        ),
        (
            {"kind": "interval", "every_minutes": 10, "window_start": "08:00"},
            "schedule_window_invalid",
        ),
    ],
)
def test_invalid_rules_name_the_part(rule: dict[str, object], code: str) -> None:
    with pytest.raises(RecurrenceError, match=code):
        normalize(rule)
    with pytest.raises(RecurrenceError, match="schedule_end_date_invalid"):
        end_date_of("明天")


def test_descriptions_are_chinese() -> None:
    assert (
        describe(normalize({"kind": "daily", "time": "08:00"}), "2027-01-31")
        == "每天 08:00，截止 2027-01-31"
    )
    assert describe(normalize({"kind": "workdays", "time": "08:00"})) == "工作日（周一至周五）08:00"
    assert (
        describe(normalize({"kind": "weekly", "weekdays": [1, 3], "time": "09:00"}))
        == "每周一、周三 09:00"
    )
    assert (
        describe(normalize({"kind": "monthly", "day_of_month": 1, "time": "09:00"}))
        == "每月 1 日 09:00"
    )
    assert (
        describe(
            normalize(
                {
                    "kind": "interval",
                    "every_minutes": 120,
                    "window_start": "08:00",
                    "window_end": "18:00",
                }
            )
        )
        == "每 2 小时（每天 08:00–18:00）"
    )
    assert (
        describe(normalize({"kind": "once", "date": "2026-12-20", "time": "15:00"}), "2027-01-01")
        == "2026-12-20 15:00（一次）"
    )
