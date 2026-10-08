"""Two exact offline Calendar specimens; never a product adapter or positive issuer.

opening-hours owns interval enumeration. The diagnostic seam maps its public OPEN
intervals through stdlib ZoneInfo with a fixed TZIF and strict UTC round trips.
This adapter owns duration-to-due
localization, clipping, accumulation and forward/inverse boundary selection; the library
does not supply that complete operation. No rule parser or scheduler is implemented here.
Native libraries remain unpromoted.
"""

from __future__ import annotations

import argparse
import faulthandler
import hashlib
import importlib
import json
import os
import resource
import secrets
import subprocess
import sys
import time
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
SHARED = {
    "pytz-2026.5-py2.py3-none-any.whl": "e658af3757f9e26a9d25dd2aff38335acd92bc9104f890a894b2c1ba28311b03",
    "tzdata-2026.5-py2.py3-none-any.whl": "b683bd1b6659ddcd810ff02ad09ba821d4bf1065072805063eb35c49617905ac",
}
PINS = {
    "opening": {**SHARED, "opening_hours_py-2.1.4-cp310-abi3-macosx_11_0_arm64.whl": "619ef56dfeb7dc6c535f77ba80e3e1e8556b5f47cbc7bd49c3c97c92df2146e9"},
    "pandas": {
        **SHARED,
        "pandas-3.0.6-cp312-cp312-macosx_11_0_arm64.whl": "9dab635a549e58a053c7b0fa054dc0bd7be22f0ed9a720f4a85d5fb993276172",
        "numpy-2.5.3-cp312-cp312-macosx_11_0_arm64.whl": "f59a878c33d6b88122d80d239bb3b845d58708750b0cb06a09aebb9b18ec696c",
        "python_dateutil-2.9.0.post0-py2.py3-none-any.whl": "a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427",
        "six-1.17.0-py2.py3-none-any.whl": "4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
    },
}
ORIGINAL = (
    "weekday", "spring_weekend", "autumn_weekend", "finite_holiday_snapshot",
    "empty_holiday_snapshot", "spring_gap_reject", "autumn_fold_reject", "overnight",
    "inverse", "overnight_inverse", "deterministic_replay",
)
EXTRA: tuple[str, ...] = (
    "closing_boundary", "working_minutes", "lunch_break", "split_shift",
    "spring_transition_interval", "autumn_transition_interval", "historical_replay",
    "autumn_first_fold_start", "autumn_second_fold_start", "autumn_fold_inverse",
    "invalid_rule", "invalid_minutes", "huge_minutes", "closed_horizon",
    "pytz_gap_reject", "pytz_fold_reject", "pytz_fold_first", "pytz_fold_second",
    "isolation_guards", "inverse_split_shift", "inverse_unrelated_gap",
    "unsupported_start_range", "future_due_range", "past_due_range", "near_upper_valid",
    "holiday_overnight", "holiday_overnight_inverse",
    "future_due_range_ny", "near_upper_valid_ny",
)
RAW = ("raw_spring_gap", "raw_autumn_fold")
LIMITS = {"wall_seconds": 3, "cpu_seconds": 2, "postrun_rss_bytes": 268435456,
          "output_bytes": 65536, "max_intervals": 1000, "horizon_days": 370}
DATE_FIRST = datetime(1970, 1, 1, tzinfo=UTC)
DATE_LAST = datetime(2038, 1, 1, tzinfo=UTC)

# Fixed counterexamples; these define the diagnostic policy, never product admission.
BOUNDARIES: dict[str, dict[str, Any]] = {}
for _name, _zone, _first, _last in (
    ("midnight_gap", "America/Sao_Paulo", "2018-11-04T02:30:00+00:00", "2018-11-04T03:30:00+00:00"),
    ("midnight_after_gap", "America/Sao_Paulo", "2018-11-04T03:30:00+00:00", "2018-11-04T04:30:00+00:00"),
    ("midnight_fold", "America/Havana", "2020-11-01T04:30:00+00:00", "2020-11-01T05:30:00+00:00"),
    ("skipped_date", "Pacific/Apia", "2011-12-30T09:30:00+00:00", "2011-12-30T10:30:00+00:00"),
    ("half_hour_gap", "Australia/Lord_Howe", "2027-10-02T15:00:00+00:00", "2027-10-02T16:00:00+00:00"),
    ("seconds_gap", "Africa/Monrovia", "1972-01-07T00:30:00+00:00", "1972-01-07T01:30:00+00:00"),
):
    BOUNDARIES[_name] = {"zone": _zone, "rule": "24/7", "start": _first, "expected": _last, "minutes": 60}
    BOUNDARIES[_name+"_inverse"] = {"zone": _zone, "rule": "24/7", "start": _last, "expected": _first, "minutes": 60, "inverse": True}
BOUNDARIES.update({
    "subminute_opening": {"zone": "Africa/Monrovia", "rule": "Mo-Su 09:00-10:00", "start": "1972-01-06T09:00:00+00:00", "minutes": 30, "expected": "1972-01-06T10:14:30+00:00"},
    "subminute_closing_inverse": {"zone": "Africa/Monrovia", "rule": "Mo-Su 09:00-10:00", "start": "1972-01-06T12:00:00+00:00", "minutes": 30, "inverse": True, "expected": "1972-01-06T10:14:30+00:00"},
    "subminute_exact_closing": {"zone": "Africa/Monrovia", "rule": "Mo-Su 09:00-10:00", "start": "1972-01-06T09:00:00+00:00", "minutes": 60, "expected": "1972-01-06T10:44:30+00:00"},
    "real_seconds_gap": {"zone": "Africa/Monrovia", "rule": "Fr 00:30-02:00", "start": "1972-01-06T23:00:00+00:00", "minutes": 30, "expected": "NonExistentTimeError"},
    "negative_dst_fold": {"zone": "Europe/Dublin", "rule": "Su 01:30-04:00", "start": "2027-10-30T23:00:00+00:00", "minutes": 30, "expected": "AmbiguousTimeError"},
    "negative_dst_gap": {"zone": "Europe/Dublin", "rule": "Su 01:30-04:00", "start": "2027-03-28T00:00:00+00:00", "minutes": 30, "expected": "NonExistentTimeError"},
    "lower_local_previous_date": {"zone": "America/New_York", "rule": "24/7", "start": "1970-01-01T00:30:00+00:00", "minutes": 30, "expected": "1970-01-01T01:00:00+00:00"},
    "lower_exact_inverse": {"zone": "America/New_York", "rule": "24/7", "start": "1970-01-01T00:30:00+00:00", "minutes": 30, "inverse": True, "expected": "1970-01-01T00:00:00+00:00"},
    "lower_outside_inverse": {"zone": "America/New_York", "rule": "24/7", "start": "1970-01-01T00:30:00+00:00", "minutes": 31, "inverse": True, "expected": "unsupported_date_range"},
    "upper_local_next_date": {"zone": "Asia/Tokyo", "rule": "24/7", "start": "2037-12-31T23:00:00+00:00", "minutes": 30, "expected": "2037-12-31T23:30:00+00:00"},
    "upper_exact_refused": {"zone": "Asia/Tokyo", "rule": "24/7", "start": "2037-12-31T23:00:00+00:00", "minutes": 60, "expected": "unsupported_date_range"},
    "real_midnight_gap": {"zone": "America/Sao_Paulo", "rule": "Su 00:00-04:00", "start": "2018-11-04T01:30:00+00:00", "minutes": 30, "expected": "NonExistentTimeError"},
    "real_midnight_fold": {"zone": "America/Havana", "rule": "Su 00:00-04:00", "start": "2020-11-01T03:30:00+00:00", "minutes": 30, "expected": "AmbiguousTimeError"},
    "real_gap_closing_reject": {"zone": "America/New_York", "rule": "Su 00:00-02:30", "start": "2027-03-14T05:30:00+00:00", "minutes": 90, "expected": "NonExistentTimeError"},
    "real_gap_closing_inverse": {"zone": "America/New_York", "rule": "Su 00:00-02:30", "start": "2027-03-14T08:30:00+00:00", "minutes": 30, "inverse": True, "expected": "NonExistentTimeError"},
    "real_fold_closing_reject": {"zone": "America/New_York", "rule": "Su 00:00-01:30", "start": "2027-11-07T04:30:00+00:00", "minutes": 90, "expected": "AmbiguousTimeError"},
    "real_fold_closing_inverse": {"zone": "America/New_York", "rule": "Su 00:00-01:30", "start": "2027-11-07T07:30:00+00:00", "minutes": 30, "inverse": True, "expected": "AmbiguousTimeError"},
    "due_before_gap_closing": {"zone": "America/New_York", "rule": "Su 00:00-02:30", "start": "2027-03-14T05:30:00+00:00", "minutes": 30, "expected": "2027-03-14T06:00:00+00:00"},
    "due_at_gap_envelope": {"zone": "America/New_York", "rule": "Su 00:00-02:30", "start": "2027-03-14T05:30:00+00:00", "minutes": 60, "expected": "2027-03-14T06:30:00+00:00"},
    "start_after_gap_opening": {"zone": "America/New_York", "rule": "Su 02:30-04:00", "start": "2027-03-14T07:30:00+00:00", "minutes": 15, "expected": "2027-03-14T07:45:00+00:00"},
    "inverse_at_gap_envelope": {"zone": "America/New_York", "rule": "Su 02:30-04:00", "start": "2027-03-14T07:45:00+00:00", "minutes": 15, "inverse": True, "expected": "2027-03-14T07:30:00+00:00"},
    "inverse_crosses_gap_envelope": {"zone": "America/New_York", "rule": "Su 02:30-04:00", "start": "2027-03-14T07:45:00+00:00", "minutes": 16, "inverse": True, "expected": "NonExistentTimeError"},
    "known_fold_inside_uncertainty": {"zone": "America/New_York", "rule": "Su 01:30-02:00", "start": "2027-11-07T05:45:00+00:00", "minutes": 5, "expected": "AmbiguousTimeError"},
    "whole_interval_in_gap": {"zone": "America/New_York", "rule": "Su 02:10-02:20", "start": "2027-03-14T05:00:00+00:00", "minutes": 5, "expected": "NonExistentTimeError"},
    "gap_at_next_utc_window": {"zone": "America/New_York", "rule": "24/7; Su 02:30-04:00", "start": "2027-03-13T06:30:00+00:00", "minutes": 1500, "expected": "NonExistentTimeError"},
    "comment_only_gap": {"zone": "America/New_York", "rule": 'Su 00:00-02:30 "first", Su 02:30-04:00 "second"', "start": "2027-03-14T05:30:00+00:00", "minutes": 120, "expected": "2027-03-14T07:30:00+00:00"},
    "comment_only_fold": {"zone": "America/New_York", "rule": 'Su 00:00-01:30 "first", Su 01:30-04:00 "second"', "start": "2027-11-07T04:30:00+00:00", "minutes": 120, "expected": "2027-11-07T06:30:00+00:00"},
})
EXTRA += tuple(BOUNDARIES)


def verified_site(folder: Path, candidate: str) -> Path:
    folder = folder.resolve()
    if not folder.is_relative_to(ROOT / ".local"):
        raise ValueError("owned_ignored_directory_required")
    site = folder / "candidate-site"
    if site.is_symlink() or not site.is_dir():
        raise ValueError("unsafe_candidate_site")
    expected: set[Path] = set()
    for filename, digest in PINS[candidate].items():
        wheel = folder / filename
        if wheel.is_symlink() or hashlib.sha256(wheel.read_bytes()).hexdigest() != digest:
            raise ValueError("candidate_artifact_hash_mismatch")
        with zipfile.ZipFile(wheel) as archive:
            for item in archive.infolist():
                path = site / item.filename
                if (not path.resolve().is_relative_to(site) or path.is_symlink()
                    or item.filename.startswith("/") or ".." in Path(item.filename).parts
                    or item.external_attr >> 16 & 0o170000 == 0o120000
                    or path.suffix in (".pth", ".pyc")):
                    raise ValueError("unsafe_candidate_source")
                if item.is_dir():
                    continue
                if path in expected:
                    raise ValueError("duplicate_candidate_source")
                if path.read_bytes() != archive.read(item):
                    raise ValueError("candidate_source_changed")
                expected.add(path)
    actual = set()
    for path in site.rglob("*"):
        if path.is_symlink():
            raise ValueError("unsafe_candidate_source")
        if path.is_file():
            actual.add(path)
    if actual != expected:
        raise ValueError("unexpected_candidate_source")
    return site


def guard_child(site: Path) -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMITS["output_bytes"],) * 2)
    roots = (site, Path(sys.base_prefix).resolve())

    def audit(event: str, args: tuple[Any, ...]) -> None:
        if (event.startswith(("socket.", "subprocess.", "os.exec", "os.spawn"))
            or event in ("os.fork", "os.forkpty", "os.system", "os.posix_spawn", "ctypes.dlopen")):
            raise PermissionError("specimen_network_process_denied")
        if event in ("os.remove", "os.rmdir", "os.rename", "os.mkdir", "os.chmod",
                     "os.chown", "os.link", "os.symlink", "os.truncate", "os.utime"):
            raise PermissionError("specimen_mutation_denied")
        if event == "open":
            path, _mode, flags = args
            if isinstance(path, int):
                return
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                raise PermissionError("specimen_write_denied")
            target = Path(path).resolve()
            if not any(target.is_relative_to(root) for root in roots):
                raise PermissionError("specimen_file_denied:"+str(target))

    sys.addaudithook(audit)


def fixture(name: str) -> dict[str, Any]:
    row: dict[str, Any] = {"zone": "UTC", "rule": "Mo-Fr 09:00-17:00",
        "weekmask": "Mon Tue Wed Thu Fri", "starts": ["09:00"], "ends": ["17:00"],
        "holidays": [], "start": "2026-10-08T16:00:00+00:00", "minutes": 120,
        "expected": "2026-10-09T10:00:00+00:00", "inverse": False}
    if name in ("spring_weekend", "autumn_weekend"):
        spring = name == "spring_weekend"
        row.update(zone="America/New_York", start="2027-03-12T21:00:00+00:00" if spring else "2027-11-05T20:00:00+00:00",
                   expected="2027-03-15T14:00:00+00:00" if spring else "2027-11-08T15:00:00+00:00")
    if name == "finite_holiday_snapshot":
        row.update(rule=row["rule"]+"; 2026 Oct 09 off", holidays=["2026-10-09"], expected="2026-10-12T10:00:00+00:00")
    if name in ("overnight", "overnight_inverse"):
        row.update(rule="Mo-Fr 22:00-06:00", starts=["22:00"], ends=["06:00"], start="2026-10-09T01:00:00+00:00", expected="2026-10-09T03:00:00+00:00")
    if name in ("inverse", "overnight_inverse"):
        row["start"], row["expected"] = row["expected"], row["start"]
        row["inverse"] = True
    if name == "closing_boundary":
        row.update(start="2026-10-08T15:00:00+00:00", expected="2026-10-08T17:00:00+00:00")
    if name in ("working_minutes", "lunch_break", "split_shift"):
        row.update(minutes=30, start="2026-10-08T16:45:00+00:00", expected="2026-10-09T09:15:00+00:00")
        if name != "working_minutes":
            row.update(rule="Mo-Fr 09:00-12:00,13:00-17:00", starts=["09:00", "13:00"], ends=["12:00", "17:00"], start="2026-10-08T11:45:00+00:00", expected="2026-10-08T13:15:00+00:00")
        if name == "split_shift":
            row.update(start="2026-10-08T11:00:00+00:00", minutes=150, expected="2026-10-08T14:30:00+00:00")
    if name in ("spring_transition_interval", "autumn_transition_interval"):
        spring = name.startswith("spring")
        row.update(zone="America/New_York", rule="Su 00:00-04:00", weekmask="Sun", starts=["00:00"], ends=["04:00"], start="2027-03-14T05:30:00+00:00" if spring else "2027-11-07T04:30:00+00:00", expected="2027-03-14T07:30:00+00:00" if spring else "2027-11-07T06:30:00+00:00")
    if name == "historical_replay":
        row.update(zone="America/New_York", start="2024-03-08T21:00:00+00:00", expected="2024-03-11T14:00:00+00:00")
    if name in ("autumn_first_fold_start", "autumn_second_fold_start", "autumn_fold_inverse"):
        first_fold = name == "autumn_first_fold_start"
        row.update(zone="America/New_York", rule="Su 00:00-04:00", weekmask="Sun", starts=["00:00"], ends=["04:00"], minutes=60, start="2027-11-07T05:30:00+00:00" if first_fold else "2027-11-07T06:30:00+00:00", expected="2027-11-07T06:30:00+00:00" if first_fold else "2027-11-07T07:30:00+00:00")
        if name == "autumn_fold_inverse":
            row.update(inverse=True, expected="2027-11-07T05:30:00+00:00")
    if name in ("spring_gap_reject", "autumn_fold_reject", *RAW):
        spring = "spring" in name
        first = "02:30" if spring else "01:30"
        row.update(zone="America/New_York", rule="Su "+first+"-04:00", weekmask="Sun", starts=[first], ends=["04:00"], start="2027-03-14T00:00:00+00:00" if spring else "2027-11-07T00:00:00+00:00", expected="NonExistentTimeError" if spring else "AmbiguousTimeError")
    if name == "closed_horizon":
        row.update(rule="off", weekmask="Mon", holidays=["2026-10-12"], minutes=31536000, expected="bounded_horizon_exhausted")
    if name == "inverse_split_shift":
        row.update(rule="Mo-Fr 09:00-12:00,13:00-17:00", start="2026-10-08T14:30:00+00:00", minutes=150, inverse=True, expected="2026-10-08T11:00:00+00:00")
    if name == "inverse_unrelated_gap":
        row.update(zone="America/New_York", rule="Mo-Fr 09:00-17:00; Su 02:30-04:00", start="2027-10-08T17:00:00+00:00", minutes=60, inverse=True, expected="2027-10-08T16:00:00+00:00")
    if name in ("unsupported_start_range", "future_due_range", "past_due_range", "near_upper_valid"):
        row.update(rule="24/7", start="2038-01-01T12:00:00+00:00" if name == "unsupported_start_range" else "1970-01-01T00:30:00+00:00" if name == "past_due_range" else "2037-12-31T23:00:00+00:00", inverse=name == "past_due_range", minutes=30 if name == "near_upper_valid" else 120, expected="2037-12-31T23:30:00+00:00" if name == "near_upper_valid" else "unsupported_date_range")
    if name in ("invalid_minutes", "huge_minutes"):
        row.update(minutes=-1 if name == "invalid_minutes" else 10**100, expected="unsupported_duration_bound")
    if name in ("holiday_overnight", "holiday_overnight_inverse"):
        row.update(rule="Mo-Fr 22:00-06:00; 2026 Oct 09-10 off", start="2026-10-08T23:00:00+00:00", expected="2026-10-12T23:00:00+00:00")
        if name == "holiday_overnight_inverse":
            row["start"], row["expected"] = row["expected"], row["start"]
            row["inverse"] = True
    if name in ("future_due_range_ny", "near_upper_valid_ny"):
        row.update(zone="America/New_York", rule="24/7", start="2037-12-31T23:00:00+00:00", minutes=30 if name == "near_upper_valid_ny" else 120, expected="2037-12-31T23:30:00+00:00" if name == "near_upper_valid_ny" else "unsupported_date_range")
    row.update(BOUNDARIES.get(name, {}))
    return row


def validate_request(row: dict[str, Any]) -> datetime:
    """Uniform diagnostic admission, including direct callers; never a product policy."""
    minutes = row["minutes"]
    if type(minutes) is not int or not 0 < minutes <= 31536000:
        raise ValueError("unsupported_duration_bound")
    start = datetime.fromisoformat(row["start"])
    if start.tzinfo is None or not DATE_FIRST <= start.astimezone(UTC) < DATE_LAST:
        raise ValueError("unsupported_date_range")
    return start.astimezone(UTC)


class NonExistentTimeError(ValueError):
    """The real rule boundary has no UTC round-trip representation."""


class AmbiguousTimeError(ValueError):
    """The real rule boundary has two distinct UTC representations."""


def fixed_zone(site: Path, key: str) -> tuple[ZoneInfo, str]:
    """Read only the already verified snapshot; never consult host TZPATH/cache."""
    if not key or any(part in ("", ".", "..") for part in key.split("/")) or "\\" in key:
        raise ValueError("invalid_timezone_key")
    root = site / "pytz/zoneinfo"
    path = root / key
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError("invalid_timezone_source")
    # The launcher checks every byte against the pinned wheel before mounting it
    # read-only. Bind the result to these exact TZIF bytes as well as that wheel.
    with path.open("rb") as stream:
        digest = hashlib.sha256(stream.read()).hexdigest()
        stream.seek(0)
        return ZoneInfo.from_file(stream, key=key), digest


def utc_boundary(zone: ZoneInfo, local: datetime) -> tuple[datetime, datetime, Exception | None]:
    """Return a point or an uncertainty envelope, never choose a gap/fold policy.

    PEP 495 fold candidates must round-trip through UTC. Deduplicate and compare
    UTC instants, never same-zone aware datetimes (which can ignore fold).
    Invalid candidates only bound uncertainty; they are never business instants.
    """
    if local.tzinfo is not None:
        raise ValueError("naive_rule_boundary_required")
    choices = {local.replace(tzinfo=zone, fold=fold).astimezone(UTC) for fold in (0, 1)}
    valid = {instant for instant in choices if instant.astimezone(zone).replace(tzinfo=None) == local}
    if len(valid) == 1:
        instant = next(iter(valid))
        return instant, instant, None
    error = AmbiguousTimeError(local.isoformat()) if valid else NonExistentTimeError(local.isoformat())
    return min(choices), max(choices), error


def opening_due(library: Any, site: Path, row: dict[str, Any]) -> tuple[datetime, list[Any]]:
    """Consume disjoint UTC windows; only relevant real rule boundaries may reject.

    A UTC window's naive query envelope has a full day of padding on both sides.
    Python UTC offsets are strictly between -24h and +24h, so neither artificial
    query endpoint can be inside the consumption window, including date-line jumps.
    Adjacent OPEN intervals are merged before localization (comments are not gates).
    All source intervals, including padding/CLOSED/repeats, count toward the bound.
    """
    start = validate_request(row)
    zone, _digest = fixed_zone(site, row["zone"])
    calendar = library.OpeningHours(row["rule"], auto_country=False, auto_timezone=False)
    intervals: list[Any] = []
    count = 0
    remaining = timedelta(minutes=row["minutes"])
    cursor = start
    step = timedelta(days=1)
    for _ in range(LIMITS["horizon_days"]):
        first, last = ((max(DATE_FIRST, cursor-step), cursor) if row["inverse"]
                       else (cursor, min(DATE_LAST, cursor+step)))
        if first == last:
            raise ValueError("unsupported_date_range")
        query_first = first.replace(tzinfo=None)-step
        query_last = last.replace(tzinfo=None)+step
        source: list[tuple[datetime, datetime]] = []
        for begin, end, state, _comment in calendar.intervals(query_first, query_last):
            count += 1
            if count > LIMITS["max_intervals"]:
                raise ValueError("bounded_interval_count_exceeded")
            if state != library.State.OPEN:
                continue
            if end is None:
                raise ValueError("unbounded_interval")
            if end <= begin:
                raise ValueError("invalid_interval_order")
            if source and source[-1][1] == begin:
                source[-1] = (source[-1][0], end)
            else:
                source.append((begin, end))
        if row["inverse"]:
            source.reverse()
        for begin, end in source:
            left = (first, first, None) if begin == query_first else utc_boundary(zone, begin)
            right = (last, last, None) if end == query_last else utc_boundary(zone, end)
            # Even the uncertain envelope is outside this UTC consumption window.
            if right[1] <= first or left[0] >= last:
                continue
            entry = right if row["inverse"] else left
            if entry[2] is not None and (entry[0] < last if row["inverse"] else entry[1] > first):
                raise entry[2]
            a, b = max(first, left[1]), min(last, right[0])
            if b > a:
                if len(intervals) < 4:
                    intervals.append((a, b))
                if remaining <= b-a:
                    due = b-remaining if row["inverse"] else a+remaining
                    if not DATE_FIRST <= due < DATE_LAST:
                        raise ValueError("unsupported_date_range")
                    return due, intervals
                remaining -= b-a
            # No uncertain work may be discarded by advancing to another interval
            # or resetting the cursor at the next UTC window.
            departure = left if row["inverse"] else right
            if departure[2] is not None and (departure[1] > first if row["inverse"] else departure[0] < last):
                raise departure[2]
        cursor = first if row["inverse"] else last
    raise ValueError("bounded_horizon_exhausted")


def boundary_matrix(site: Path) -> list[dict[str, Any]]:
    """Fixed first/last wall instants; expected UTC envelopes are independent facts."""
    rows = (
        ("America/New_York", "2027-03-14T02:00:00", "2027-03-14T06:00:00+00:00", "2027-03-14T07:00:00+00:00", "NonExistentTimeError"),
        ("America/New_York", "2027-03-14T02:59:59.999999", "2027-03-14T06:59:59.999999+00:00", "2027-03-14T07:59:59.999999+00:00", "NonExistentTimeError"),
        ("America/New_York", "2027-03-14T03:00:00", "2027-03-14T07:00:00+00:00", "2027-03-14T07:00:00+00:00", None),
        ("America/New_York", "2027-11-07T01:00:00", "2027-11-07T05:00:00+00:00", "2027-11-07T06:00:00+00:00", "AmbiguousTimeError"),
        ("America/New_York", "2027-11-07T01:59:59.999999", "2027-11-07T05:59:59.999999+00:00", "2027-11-07T06:59:59.999999+00:00", "AmbiguousTimeError"),
        ("America/New_York", "2027-11-07T02:00:00", "2027-11-07T07:00:00+00:00", "2027-11-07T07:00:00+00:00", None),
        ("Africa/Monrovia", "1972-01-06T09:00:00", "1972-01-06T09:44:30+00:00", "1972-01-06T09:44:30+00:00", None),
        ("Africa/Monrovia", "1972-01-07T00:00:00", "1972-01-07T00:00:00+00:00", "1972-01-07T00:44:30+00:00", "NonExistentTimeError"),
        ("Africa/Monrovia", "1972-01-07T00:44:29.999999", "1972-01-07T00:44:29.999999+00:00", "1972-01-07T01:28:59.999999+00:00", "NonExistentTimeError"),
        ("Africa/Monrovia", "1972-01-07T00:44:30", "1972-01-07T00:44:30+00:00", "1972-01-07T00:44:30+00:00", None),
        ("Australia/Lord_Howe", "2027-04-04T01:45:00", "2027-04-03T14:45:00+00:00", "2027-04-03T15:15:00+00:00", "AmbiguousTimeError"),
        ("Europe/Dublin", "2027-10-31T01:30:00", "2027-10-31T00:30:00+00:00", "2027-10-31T01:30:00+00:00", "AmbiguousTimeError"),
        ("Pacific/Apia", "2011-12-30T12:00:00", "2011-12-29T22:00:00+00:00", "2011-12-30T22:00:00+00:00", "NonExistentTimeError"),
    )
    results = []
    for key, local, first, last, expected_error in rows:
        zone, digest = fixed_zone(site, key)
        a, b, error = utc_boundary(zone, datetime.fromisoformat(local))
        actual = [a.isoformat(), b.isoformat(), type(error).__name__ if error else None]
        expected = [first, last, expected_error]
        results.append({"zone": key, "local": local, "tzif_sha256": digest, "actual": actual,
                        "expected": expected, "status": "PASS" if actual == expected else "FAIL"})
    return results


def specimen(site: Path, candidate: str, name: str) -> dict[str, Any]:
    guard_child(site)
    sys.path.insert(0, str(site))
    from zoneinfo import reset_tzpath
    reset_tzpath([str(site / "tzdata/zoneinfo")])
    pytz = importlib.import_module("pytz")
    library = importlib.import_module("opening_hours" if candidate == "opening" else "pandas")
    for module in (pytz, library):
        if module.__file__ is None or not Path(module.__file__).resolve().is_relative_to(site):
            raise ValueError("candidate_import_origin_mismatch")
    if name in ("behavior_matrix", "timezone_mapping"):
        names = ORIGINAL+EXTRA if name == "behavior_matrix" else (
            "subminute_opening", "subminute_closing_inverse", "subminute_exact_closing",
            "real_seconds_gap", "negative_dst_fold", "negative_dst_gap")
        cases = [evaluate_case(site, candidate, case, library, pytz) for case in names]
        boundaries = boundary_matrix(site)
        return {"case": name,
                "cases": cases, "count": len(cases), "shared_process": True,
                "boundaries": boundaries, "boundary_count": len(boundaries),
                "status": "PASS" if all(case["status"] == "PASS" for case in cases+boundaries) else "FAIL",
                "timezone_mapping": "stdlib ZoneInfo.from_file; strict fold/UTC round trip",
                "limits": "entire matrix retains 3s wall / 2s CPU / 64KiB, no per-case reset"}
    return evaluate_case(site, candidate, name, library, pytz)


def evaluate_case(site: Path, candidate: str, name: str, library: Any, pytz: Any) -> dict[str, Any]:
    row = fixture(name)
    result: dict[str, Any] = {"case": name, "candidate": candidate, "status": "FAIL", "input": row, "pytz_data": pytz.OLSON_VERSION}
    try:
        if name == "isolation_guards":
            import socket
            denied = []
            actions: list[tuple[str, Callable[[], object]]] = [("file", lambda: (ROOT / "AGENTS.md").read_bytes()), ("network", socket.socket), ("process", lambda: subprocess.run([sys.executable, "-c", "pass"], check=True)), ("write", lambda: (site / "not-written").write_text("no")), ("remove", lambda: os.remove(site / "not-written")), ("rename", lambda: os.rename(site / "not-written", site / "renamed")), ("mkdir", lambda: os.mkdir(site / "new-dir")), ("link", lambda: os.link(site / "not-written", site / "new-link")), ("chmod", lambda: os.chmod(site / "not-written", 0o777))]
            actions.extend([("utime", lambda: os.utime(site / "pytz/__init__.py", ns=(0, 0))),
                            ("system", lambda: os.system(":")),
                            ("posix_spawn", lambda: spawn_probe(False)),
                            ("posix_spawnp", lambda: spawn_probe(True))])
            reasons = {"file": "specimen_file_denied:", "network": "specimen_network_process_denied",
                       "process": "specimen_network_process_denied", "write": "specimen_write_denied",
                       "system": "specimen_network_process_denied", "posix_spawn": "specimen_network_process_denied",
                       "posix_spawnp": "specimen_network_process_denied"}
            for label, action in actions:
                try:
                    action()
                except PermissionError as error:
                    if str(error).startswith(reasons.get(label, "specimen_mutation_denied")):
                        denied.append(label)
            result.update(actual=denied, status="PASS" if denied == [label for label, _ in actions] else "FAIL")
            return result
        if name.startswith("pytz_"):
            spring = "gap" in name
            local = datetime(2027, 3, 14, 2, 30) if spring else datetime(2027, 11, 7, 1, 30)  # noqa: DTZ001
            policy = None if name.endswith("reject") else name.endswith("first")
            result["policy_input"] = {"local": local.isoformat(), "zone": "America/New_York", "is_dst": policy}
            result["expected"] = "NonExistentTimeError" if spring else "AmbiguousTimeError" if policy is None else "2027-11-07T05:30:00+00:00" if policy else "2027-11-07T06:30:00+00:00"
            actual = pytz.timezone("America/New_York").localize(local, is_dst=policy).astimezone(UTC)
        elif name == "invalid_rule":
            # Fixed source exports ParserError; the generated docs' SyntaxError is stale.
            result["expected"] = "ParserError" if candidate == "opening" else "ValueError"
            row["rule"] = "invalid-rule-never"
            if candidate == "opening" and library.validate("invalid-rule-never"):
                raise AssertionError("invalid_rule_was_validated")
            actual = library.OpeningHours("invalid-rule-never") if candidate == "opening" else library.offsets.CustomBusinessHour(start="25:99")
        elif name in RAW:
            from zoneinfo import ZoneInfo
            with (site / "tzdata/zoneinfo/America/New_York").open("rb") as stream:
                zone = ZoneInfo.from_file(stream, key="America/New_York")
            calendar = library.OpeningHours(row["rule"], timezone=zone, auto_country=False, auto_timezone=False)
            first = datetime.fromisoformat(row["start"]).astimezone(zone)
            actual = next(item[0] for item in calendar.intervals(first, first + timedelta(days=2)) if item[2] == library.State.OPEN)
        elif candidate == "opening":
            result["tzif_sha256"] = fixed_zone(site, row["zone"])[1]
            actual, intervals = opening_due(library, site, row)
            result["public_intervals_utc"] = [[a.isoformat(), b.isoformat()] for a, b in intervals]
            if name == "deterministic_replay":
                replay, _ = opening_due(library, site, row)
                result["replay"] = replay.isoformat()
                if replay != actual:
                    raise ValueError("replay_changed")
        else:
            validate_request(row)
            zone = pytz.timezone(row["zone"])
            start = library.Timestamp(datetime.fromisoformat(row["start"])).tz_convert(zone)
            minutes = row["minutes"]
            offset = library.offsets.CustomBusinessHour(n=(-1 if row["inverse"] else 1) * (minutes // 60 if minutes % 60 == 0 else minutes / 60), weekmask=row["weekmask"], holidays=row["holidays"], start=row["starts"], end=row["ends"])
            actual = (start + offset).to_pydatetime().astimezone(UTC)
            if name == "deterministic_replay":
                replay = (start + offset).to_pydatetime().astimezone(UTC)
                result["replay"] = replay.isoformat()
        result["actual"] = actual.astimezone(UTC).isoformat() if isinstance(actual, datetime) else str(actual)
        result["status"] = "PASS" if result["actual"] == result.get("expected", row["expected"]) else "FAIL"
    except Exception as error:  # noqa: BLE001 -- record public third-party failure, never admit it
        result["actual"] = {"type": type(error).__name__, "message": str(error)[:1000]}
        expected = result.get("expected", row["expected"])
        result["status"] = "PASS" if expected in (type(error).__name__, str(error)) else "FAIL"
    return result


def spawn_probe(search_path: bool) -> None:
    """Harmless actual API probe; reap if a missing hook unexpectedly permits it."""
    spawn = os.posix_spawnp if search_path else os.posix_spawn
    pid = spawn(sys.executable, [sys.executable, "-I", "-S", "-c", "pass"], {})
    os.waitpid(pid, 0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", choices=tuple(PINS), required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--specimen", choices=ORIGINAL + EXTRA + RAW)
    parser.add_argument("--only", choices=ORIGINAL + EXTRA + RAW)
    args = parser.parse_args()
    if args.specimen:
        faulthandler.dump_traceback_later(2, file=sys.stderr)
    site = verified_site(args.directory, args.candidate)
    if args.specimen:
        result = specimen(site, args.candidate, args.specimen)
        result["peak_self_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)
        if result["peak_self_rss_bytes"] > LIMITS["postrun_rss_bytes"]:
            result.update(status="FAIL", resource_error="postrun_rss_bound_exceeded")
        print(json.dumps(result))
        return 0
    names = (args.only,) if args.only else ORIGINAL + EXTRA + (RAW if args.candidate == "opening" else ())
    output = args.directory / ("run-"+secrets.token_hex(4))
    output.mkdir(exist_ok=False)
    results = []
    blocked_by = ""
    for name in names:
        if blocked_by:
            results.append({"case": name, "status": "BLOCKED", "blocked_by": blocked_by})
            continue
        started = time.monotonic()
        with (output / (name + ".stdout")).open("wb") as out, (output / (name + ".stderr")).open("wb") as err:
            try:
                completed = subprocess.run([sys.executable, "-I", "-S", "-B", str(Path(__file__).resolve()), "--candidate", args.candidate, "--directory", str(args.directory.resolve()), "--specimen", name], env={"LANG": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "TZ": "UTC"}, cwd=site, stdout=out, stderr=err, stdin=subprocess.DEVNULL, timeout=3, check=False)
                result = json.loads((output / (name + ".stdout")).read_text()) if completed.returncode == 0 else {"case": name, "status": "FAIL", "error": "candidate_process_failed", "returncode": completed.returncode, "stderr": (output / (name + ".stderr")).read_text()[-1500:]}
            except subprocess.TimeoutExpired:
                result = {"case": name, "status": "FAIL", "error": "candidate_did_not_terminate_in_3s", "stderr": (output / (name + ".stderr")).read_text()[-1500:]}
        result["seconds"] = time.monotonic() - started
        results.append(result)
        print(json.dumps(result), flush=True)
        if result.get("error") in ("candidate_did_not_terminate_in_3s", "candidate_process_failed"):
            blocked_by = name+":"+result["error"]
    behavior = [row for row in results if row["case"] not in RAW]
    report = {"status": "PASS_WITH_LIMITATIONS" if all(row["status"] == "PASS" for row in behavior) else "FAIL", "candidate": args.candidate, "cases": results, "behavior_passed": sum(row["status"] == "PASS" for row in behavior), "behavior_failed": sum(row["status"] == "FAIL" for row in behavior), "pins": PINS[args.candidate], "limits": LIMITS, "production_consumption": False, "platform_qualification_issuer": False, "full_qualification": False, "diagnostic_interval_basis": "elapsed UTC duration within library-produced intervals"}
    report.update(full_matrix=args.only is None and not blocked_by, behavior_blocked=sum(row["status"] == "BLOCKED" for row in behavior), output_directory=str(output), memory_limit="postrun observation only; Darwin rlimit and sandbox ps unavailable")
    report["behavior_path"] = "public naive intervals + fixed-TZIF ZoneInfo strict UTC round trip" if args.candidate == "opening" else "public CustomBusinessHour"
    (output / "behavior-result.json").write_text(json.dumps(report, indent=2) + "\n")
    return 0 if report["status"] == "PASS_WITH_LIMITATIONS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
