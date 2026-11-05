"""Typed calendar behavior on retained native artifacts; no service or database fixture."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from agent_platform_api.plugins.calendar_adapter import CalendarAdapter, CalendarError, boundary
from agent_platform_api.plugins.calendar_domain import CalendarCalculation, CalendarDefinition
from agent_platform_api.plugins.domain import ManifestConfiguration, canonical, digest


def calendar(**changes):
    return CalendarDefinition.model_validate(
        {
            "timezone": "Asia/Shanghai",
            "weekly": [
                {"weekday": day, "start_minute": start, "end_minute": end}
                for day in range(1, 6)
                for start, end in [(540, 720), (780, 1080)]
            ],
            **changes,
        }
    )


def request(start, seconds=3600, inverse=False):
    return CalendarCalculation(start=start, working_seconds=seconds, inverse=inverse)


@pytest.fixture(scope="module")
def engine():
    keys = ("CALENDAR_OPENING_WHEEL", "CALENDAR_OPENING_SITE", "CALENDAR_TIMEZONE_WHEEL")
    if not all(os.environ.get(key) for key in keys):
        pytest.skip("explicit existing calendar artifact paths required")
    return CalendarAdapter.from_artifacts(*(Path(os.environ[key]) for key in keys))


def test_existing_manifest_serialization_and_digest_remain_identical():
    value = {
        "name": "Existing notification",
        "mechanism": "notification",
        "environment": "TEST",
        "parameters": [],
        "dependencies": [],
        "timer_semantics": "none",
        "pause_policy": "retain_absolute_due_date",
        "interrupting": False,
    }
    model = ManifestConfiguration.model_validate(value)
    assert model.model_dump(mode="json") == value
    assert json.loads(model.model_dump_json()) == value
    from hashlib import sha256

    assert digest(model) == sha256(canonical(value).encode()).hexdigest()


@pytest.mark.parametrize(
    "change",
    [
        {"timezone": "../UTC"},
        {"weekly": []},
        {"weekly": [{"weekday": True, "start_minute": 0, "end_minute": 60}]},
        {"weekly": [{"weekday": 1, "start_minute": 0, "end_minute": 60}] * 2},
        {"exceptions": [{"date": "2026-11-05"}] * 2},
        {"exceptions": [{"date": "2026-02-30"}]},
        {"exceptions": [{"date": "9999-12-31"}]},
        {"profile": "latest"},
    ],
)
def test_invalid_calendar_inputs_do_not_gain_execution(change):
    with pytest.raises(ValidationError):
        calendar(**change)


@pytest.mark.parametrize("mechanism,timer", [("sla", "working_time"), ("calendar", "elapsed")])
def test_calendar_profile_cannot_change_other_mechanisms(mechanism, timer):
    with pytest.raises(ValidationError):
        ManifestConfiguration(
            name="Calendar",
            mechanism=mechanism,
            environment="TEST",
            timer_semantics=timer,
            calendar=calendar(),
        )


@pytest.mark.parametrize(
    "start,seconds,expected",
    [
        ("2026-11-05T03:30:00Z", 3600, "2026-11-05T05:30:00+00:00"),
        ("2026-11-06T09:30:00Z", 3600, "2026-11-09T01:30:00+00:00"),
        ("2026-11-05T01:00:00Z", 10800, "2026-11-05T04:00:00+00:00"),
    ],
)
def test_native_weekend_break_and_exact_closing(engine, start, seconds, expected):
    value = engine.calculate(calendar(), request(start, seconds))
    assert value.due.isoformat() == expected
    assert value.timezone_sha256 and value.configuration_digest == digest(calendar())
    inverse = engine.calculate(calendar(), request(value.due, seconds, True))
    assert inverse.due == datetime.fromisoformat(start.replace("Z", "+00:00"))


@pytest.mark.parametrize(
    "exceptions,expected",
    [
        ([{"date": "2026-11-09"}], "2026-11-10T01:30:00+00:00"),
        (
            [{"date": "2026-11-07", "intervals": [{"start_minute": 600, "end_minute": 660}]}],
            "2026-11-07T02:30:00+00:00",
        ),
    ],
)
def test_explicit_date_snapshot_closes_or_replaces_workday(engine, exceptions, expected):
    result = engine.calculate(calendar(exceptions=exceptions), request("2026-11-06T09:30:00Z"))
    assert result.due.isoformat() == expected


def test_cross_midnight_uses_real_open_interval(engine):
    config = calendar(weekly=[{"weekday": 1, "start_minute": 1320, "end_minute": 120}])
    result = engine.calculate(config, request("2026-11-02T15:00:00Z", 7200))
    assert result.due.isoformat() == "2026-11-02T17:00:00+00:00"


@pytest.mark.parametrize(
    "start,begin,code",
    [
        ("2027-03-14T05:00:00Z", 150, "calendar_nonexistent_boundary"),
        ("2027-11-07T04:00:00Z", 90, "calendar_ambiguous_boundary"),
    ],
)
def test_native_uncertain_real_boundary_does_not_choose_an_instant(engine, start, begin, code):
    config = calendar(
        timezone="America/New_York",
        weekly=[
            {"weekday": 7, "start_minute": begin, "end_minute": 240},
        ],
    )
    with pytest.raises(CalendarError, match=code):
        engine.calculate(config, request(start, 1800))


def test_native_transition_interior_accumulates_elapsed_utc(engine):
    config = calendar(
        timezone="America/New_York",
        weekly=[{"weekday": day, "start_minute": 0, "end_minute": 1440} for day in range(1, 8)],
    )
    assert engine.calculate(config, request("2027-03-14T06:30:00Z", 7200)).due == datetime(
        2027,
        3,
        14,
        8,
        30,
        tzinfo=UTC,
    )


def test_native_historical_second_offset_and_snapshot_replay(engine):
    config = calendar(
        timezone="Africa/Monrovia",
        weekly=[{"weekday": day, "start_minute": 540, "end_minute": 600} for day in range(1, 8)],
    )
    original = engine.calculate(config, request("1972-01-06T09:00:00Z", 1800))
    assert original.due.isoformat() == "1972-01-06T10:14:30+00:00"
    engine.calculate(calendar(), request("2026-11-05T01:00:00Z"))
    assert engine.calculate(config, request("1972-01-06T09:00:00Z", 1800)) == original


def test_native_no_host_timezone_fallback_or_unknown_snapshot(engine):
    with pytest.raises(CalendarError, match="calendar_timezone_unavailable"):
        engine.calculate(calendar(timezone="Fake/Zone"), request("2026-11-05T01:00:00Z"))
    zone, _ = engine.zone("America/New_York")
    assert boundary(zone, datetime(2027, 11, 7, 1, 30))[2] == "calendar_ambiguous_boundary"


@pytest.mark.parametrize("start", ["1969-12-31T23:59:59Z", "2038-01-01T00:00:00Z"])
def test_native_explicit_date_boundary(engine, start):
    with pytest.raises(CalendarError, match="calendar_date_outside_supported_range"):
        engine.calculate(calendar(), request(start))


@pytest.mark.parametrize("first,second", [(1, 2), (7, 1)])
def test_cross_day_overlaps_reject_including_week_wrap(first, second):
    with pytest.raises(ValidationError, match="overlapping_calendar_intervals"):
        calendar(
            weekly=[
                {"weekday": first, "start_minute": 1320, "end_minute": 120},
                {"weekday": second, "start_minute": 60, "end_minute": 180},
            ]
        )


def test_adjacent_cross_day_intervals_remain_valid(engine):
    config = calendar(
        weekly=[
            {"weekday": 7, "start_minute": 1320, "end_minute": 120},
            {"weekday": 1, "start_minute": 120, "end_minute": 240},
        ]
    )
    assert engine.calculate(config, request("2026-11-01T15:00:00Z", 14400)).due == datetime(
        2026,
        11,
        1,
        19,
        tzinfo=UTC,
    )


@pytest.mark.parametrize(
    "exceptions,expected",
    [
        ([{"date": "2026-11-02", "intervals": []}], "2026-11-08T17:00:00+00:00"),
        (
            [{"date": "2026-11-01", "intervals": [{"start_minute": 1320, "end_minute": 120}]}],
            "2026-11-01T19:00:00+00:00",
        ),
    ],
)
def test_whole_date_override_and_explicit_overnight_spill(engine, exceptions, expected):
    config = calendar(
        weekly=[
            {"weekday": 7, "start_minute": 1320, "end_minute": 120},
            {"weekday": 1, "start_minute": 120, "end_minute": 240},
        ],
        exceptions=exceptions,
    )
    result = engine.calculate(config, request("2026-11-01T15:00:00Z", 14400))
    assert result.due.isoformat() == expected
