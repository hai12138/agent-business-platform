"""The fixed recurrence rules of a scheduled task: validation, description and the next due time.

Rules are evaluated in the platform zone. No cron expressions: once, daily, workdays (Monday to
Friday), weekly on given weekdays, monthly on a day (clamped to the month end) and every N minutes,
optionally inside a daily window."""

from __future__ import annotations

import calendar
import re
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Any

KINDS = ("once", "daily", "workdays", "weekly", "monthly", "interval")
WEEKDAY_NAMES = ("一", "二", "三", "四", "五", "六", "日")
MAX_INTERVAL_MINUTES = 7 * 24 * 60
_SEARCH_DAYS = 400
_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class RecurrenceError(ValueError):
    """A finite code naming the invalid part."""


def _clock(value: Any, code: str) -> str:
    if not isinstance(value, str) or not _CLOCK.fullmatch(value.strip()):
        raise RecurrenceError(code)
    return value.strip()


def _parse_clock(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def _date(value: Any, code: str) -> str:
    try:
        return date.fromisoformat(str(value).strip()).isoformat()
    except ValueError:
        raise RecurrenceError(code) from None


def normalize(raw: dict[str, Any]) -> dict[str, Any]:
    """The stored rule from tool input (flat keys); RecurrenceError names what is wrong."""
    kind = raw.get("kind")
    if kind not in KINDS:
        raise RecurrenceError("schedule_kind_invalid")
    if kind == "once":
        day = _date(raw.get("date"), "schedule_date_invalid")
        return {"kind": kind, "date": day, "time": _clock(raw.get("time"), "schedule_time_invalid")}
    if kind in ("daily", "workdays"):
        return {"kind": kind, "time": _clock(raw.get("time"), "schedule_time_invalid")}
    if kind == "weekly":
        days = raw.get("weekdays")
        if (
            not isinstance(days, list)
            or not days
            or any(type(d) is not int or not 1 <= d <= 7 for d in days)
        ):
            raise RecurrenceError("schedule_weekdays_invalid")
        return {
            "kind": kind,
            "weekdays": sorted(set(days)),
            "time": _clock(raw.get("time"), "schedule_time_invalid"),
        }
    if kind == "monthly":
        day_of_month = raw.get("day_of_month")
        if type(day_of_month) is not int or not 1 <= day_of_month <= 31:
            raise RecurrenceError("schedule_day_invalid")
        return {
            "kind": kind,
            "day_of_month": day_of_month,
            "time": _clock(raw.get("time"), "schedule_time_invalid"),
        }
    every = raw.get("every_minutes")
    if type(every) is not int or not 1 <= every <= MAX_INTERVAL_MINUTES:
        raise RecurrenceError("schedule_interval_invalid")
    rule: dict[str, Any] = {"kind": kind, "every_minutes": every}
    start, end = raw.get("window_start"), raw.get("window_end")
    if start is not None or end is not None:
        start = _clock(start, "schedule_window_invalid")
        end = _clock(end, "schedule_window_invalid")
        if _parse_clock(end) <= _parse_clock(start):
            raise RecurrenceError("schedule_window_invalid")
        rule |= {"window_start": start, "window_end": end}
    return rule


def end_date_of(raw: Any) -> str | None:
    return None if raw in (None, "") else _date(raw, "schedule_end_date_invalid")


def _every_text(minutes: int) -> str:
    if minutes % 1440 == 0:
        return f"每 {minutes // 1440} 天"
    if minutes % 60 == 0:
        return f"每 {minutes // 60} 小时"
    return f"每 {minutes} 分钟"


def describe(rule: dict[str, Any], end_date: str | None = None) -> str:
    kind = rule["kind"]
    if kind == "once":
        text = f"{rule['date']} {rule['time']}（一次）"
    elif kind == "daily":
        text = f"每天 {rule['time']}"
    elif kind == "workdays":
        text = f"工作日（周一至周五）{rule['time']}"
    elif kind == "weekly":
        names = "、".join("周" + WEEKDAY_NAMES[d - 1] for d in rule["weekdays"])
        text = f"每{names} {rule['time']}"
    elif kind == "monthly":
        text = f"每月 {rule['day_of_month']} 日 {rule['time']}"
    else:
        text = _every_text(rule["every_minutes"])
        if "window_start" in rule:
            text += f"（每天 {rule['window_start']}–{rule['window_end']}）"
    return text + (f"，截止 {end_date}" if end_date and kind != "once" else "")


def _day_matches(rule: dict[str, Any], day: date) -> bool:
    kind = rule["kind"]
    if kind == "workdays":
        return day.weekday() < 5
    if kind == "weekly":
        return day.isoweekday() in rule["weekdays"]
    if kind == "monthly":
        last = calendar.monthrange(day.year, day.month)[1]
        return day.day == min(int(rule["day_of_month"]), last)
    return True


def next_due(
    rule: dict[str, Any],
    after: datetime,
    zone: tzinfo,
    *,
    anchor: datetime,
    end_date: str | None = None,
) -> datetime | None:
    """The first due instant strictly after `after` (UTC), or None when the rule has ended.
    `anchor` aligns an interval without a window (the confirmation time)."""
    found = _next(rule, after, zone, anchor)
    if found is None:
        return None
    if end_date is not None and found.astimezone(zone).date() > date.fromisoformat(end_date):
        return None
    return found


def _local(day: date, clock: str, zone: tzinfo) -> datetime:
    return datetime.combine(day, _parse_clock(clock), zone).astimezone(UTC)


def _next(rule: dict[str, Any], after: datetime, zone: tzinfo, anchor: datetime) -> datetime | None:
    kind = rule["kind"]
    if kind == "once":
        due = _local(date.fromisoformat(rule["date"]), rule["time"], zone)
        return due if due > after else None
    if kind == "interval":
        return _next_interval(rule, after, zone, anchor)
    first = after.astimezone(zone).date()
    for offset in range(_SEARCH_DAYS):
        day = first + timedelta(days=offset)
        if not _day_matches(rule, day):
            continue
        due = _local(day, rule["time"], zone)
        if due > after:
            return due
    return None


def _next_interval(
    rule: dict[str, Any], after: datetime, zone: tzinfo, anchor: datetime
) -> datetime:
    step = timedelta(minutes=rule["every_minutes"])
    if "window_start" not in rule:
        if after < anchor:
            return anchor
        count = (after - anchor) // step + 1
        return anchor + count * step
    first = after.astimezone(zone).date()
    for offset in range(_SEARCH_DAYS):
        day = first + timedelta(days=offset)
        start = _local(day, rule["window_start"], zone)
        end = _local(day, rule["window_end"], zone)
        if after < start:
            return start
        if after < end:
            candidate = start + ((after - start) // step + 1) * step
            if candidate <= end:
                return candidate
    raise RecurrenceError("schedule_interval_invalid")
