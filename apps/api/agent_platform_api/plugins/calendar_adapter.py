"""Fixed mature interval enumeration and exact-TZIF working-time translation.

Adapted from the retained opening-hours qualification mapping. No rule parser,
scheduler, host-timezone fallback or workflow state transition lives here.
"""

import importlib.util
import io
import sys
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Protocol, cast
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from .calendar_domain import (
    CalendarCalculation,
    CalendarDefinition,
    CalendarResult,
    ClockInterval,
    end_minute,
)

OPENING_WHEELS = {
    "opening_hours_py-2.1.4-cp310-abi3-macosx_11_0_arm64.whl": "619ef56dfeb7dc6c535f77ba80e3e1e8556b5f47cbc7bd49c3c97c92df2146e9",  # noqa: E501
    "opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl": "59dcc24d58d4e22557a10ae3318f313ab9d9f8b5b0cff51dfe7cd4f09b386924",  # noqa: E501
    "opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl": "8a2d3463cae34b6b2384192b81394b14dc979f9be0a6fac5f8b9cc9ec4e1720c",  # noqa: E501
}
TZ_WHEEL = "e658af3757f9e26a9d25dd2aff38335acd92bc9104f890a894b2c1ba28311b03"
FIRST = datetime(1970, 1, 1, tzinfo=UTC)
LAST = datetime(2038, 1, 1, tzinfo=UTC)
WEEKDAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class CalendarError(ValueError):
    pass


class Intervals(Protocol):
    def intervals(
        self,
        start: datetime,
        end: datetime,
    ) -> Iterable[tuple[datetime, datetime | None, object, object]]: ...


class States(Protocol):
    OPEN: object


class OpeningLibrary(Protocol):
    State: States

    def OpeningHours(
        self,
        expression: str,
        *,
        auto_country: bool,
        auto_timezone: bool,
    ) -> Intervals: ...


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02}:{minutes % 60:02}"


def _local_parts(intervals: Iterable[ClockInterval], *, spill: bool) -> list[tuple[int, int]]:
    return [
        (0, end_minute(x) - 1440) if spill else (x.start_minute, min(1440, end_minute(x)))
        for x in intervals
        if not spill or end_minute(x) > 1440
    ]


def _render_parts(parts: list[tuple[int, int]]) -> str:
    # Normalize typed day-local spans before rendering. The library still owns rule
    # enumeration; this avoids OSM later-rule replacement of an overnight spill.
    merged: list[tuple[int, int]] = []
    for start, end in sorted(parts):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return ",".join(f"{_clock(start)}-{_clock(end)}" for start, end in merged) or "off"


def expression(configuration: CalendarDefinition) -> str:
    weekly = {day: [x for x in configuration.weekly if x.weekday == day] for day in range(1, 8)}
    rules = [
        f"{name} "
        + _render_parts(
            _local_parts(weekly[day], spill=False)
            + _local_parts(weekly[(day - 2) % 7 + 1], spill=True)
        )
        for day, name in enumerate(WEEKDAYS, 1)
    ]
    exceptions = {row.date: row.intervals for row in configuration.exceptions}
    affected: set[date] = set(exceptions) | {day + timedelta(days=1) for day in exceptions}
    for day in sorted(affected):
        if day in exceptions:
            # An explicit date replaces the whole local day, including incoming spill.
            parts = _local_parts(exceptions[day], spill=False)
        else:
            parts = _local_parts(weekly[day.isoweekday()], spill=False)
            parts += _local_parts(exceptions[day - timedelta(days=1)], spill=True)
        selector = f"{day.year} {MONTHS[day.month - 1]} {day.day:02}"
        rules.append(f"{selector} {_render_parts(parts)}")
    return "; ".join(rules)


def boundary(zone: ZoneInfo, local: datetime) -> tuple[datetime, datetime, str | None]:
    if local.tzinfo is not None:
        raise CalendarError("calendar_naive_boundary_required")
    choices = {local.replace(tzinfo=zone, fold=fold).astimezone(UTC) for fold in (0, 1)}
    valid = {point for point in choices if point.astimezone(zone).replace(tzinfo=None) == local}
    if len(valid) == 1:
        point = next(iter(valid))
        return point, point, None
    return (
        min(choices),
        max(choices),
        "calendar_ambiguous_boundary" if valid else "calendar_nonexistent_boundary",
    )


class CalendarAdapter:
    def __init__(self, library: OpeningLibrary, timezone_files: dict[str, bytes]) -> None:
        self.library, self.timezone_files = library, timezone_files

    @classmethod
    def from_artifacts(
        cls, opening_wheel: Path, site: Path, timezone_wheel: Path
    ) -> "CalendarAdapter":
        """Trusted local composition, verifying both archive and actual imported package bytes."""
        if (
            opening_wheel.name not in OPENING_WHEELS
            or sha256(opening_wheel.read_bytes()).hexdigest() != OPENING_WHEELS[opening_wheel.name]
            or sha256(timezone_wheel.read_bytes()).hexdigest() != TZ_WHEEL
        ):
            raise CalendarError("calendar_artifact_mismatch")
        with ZipFile(opening_wheel) as archive:
            names = {
                n
                for n in archive.namelist()
                if n.startswith("opening_hours/") and not n.endswith("/")
            }
            for name in names:
                path = site / name
                if path.is_symlink() or path.read_bytes() != archive.read(name):
                    raise CalendarError("calendar_installed_package_mismatch")
            actual = {
                p.relative_to(site).as_posix()
                for p in (site / "opening_hours").rglob("*")
                if p.is_file() and "__pycache__" not in p.parts
            }
            if actual != names:
                raise CalendarError("calendar_installed_package_mismatch")
        module = sys.modules.get("opening_hours")
        entry = site / "opening_hours/__init__.py"
        if module is not None:
            if Path(str(module.__file__)).resolve() != entry.resolve():
                raise CalendarError("calendar_module_conflict")
        else:
            spec = importlib.util.spec_from_file_location("opening_hours", entry)
            if spec is None or spec.loader is None:
                raise CalendarError("calendar_loader_unavailable")
            module = importlib.util.module_from_spec(spec)
            sys.modules["opening_hours"] = module
            spec.loader.exec_module(module)
        with ZipFile(timezone_wheel) as archive:
            files = {
                name.removeprefix("pytz/zoneinfo/"): data
                for name in archive.namelist()
                if name.startswith("pytz/zoneinfo/")
                and (data := archive.read(name)).startswith(b"TZif")
            }
        return cls(cast(OpeningLibrary, module), files)

    def zone(self, key: str) -> tuple[ZoneInfo, str]:
        data = self.timezone_files.get(key)
        if data is None:
            raise CalendarError("calendar_timezone_unavailable")
        return ZoneInfo.from_file(io.BytesIO(data), key=key), sha256(data).hexdigest()

    def validate(self, configuration: CalendarDefinition) -> Intervals:
        self.zone(configuration.timezone)
        try:
            return self.library.OpeningHours(
                expression(configuration),
                auto_country=False,
                auto_timezone=False,
            )
        except (ValueError, SyntaxError) as error:
            raise CalendarError("calendar_rule_invalid") from error

    def calculate(
        self,
        configuration: CalendarDefinition,
        request: CalendarCalculation,
    ) -> CalendarResult:
        # Import here to keep Manifest -> CalendarDefinition free of a model import cycle.
        from .domain import digest

        calendar = self.validate(configuration)
        zone, tz_digest = self.zone(configuration.timezone)
        start = request.start.astimezone(UTC)
        if not FIRST <= start < LAST:
            raise CalendarError("calendar_date_outside_supported_range")
        count, cursor = 0, start
        remaining, day = timedelta(seconds=request.working_seconds), timedelta(days=1)
        for _ in range(370):
            first, last = (
                (max(FIRST, cursor - day), cursor)
                if request.inverse
                else (cursor, min(LAST, cursor + day))
            )
            if first == last:
                raise CalendarError("calendar_date_outside_supported_range")
            query_first, query_last = (
                first.replace(tzinfo=None) - day,
                last.replace(tzinfo=None) + day,
            )
            source: list[tuple[datetime, datetime]] = []
            for begin, end, state, _ in calendar.intervals(query_first, query_last):
                count += 1
                if count > 10000:
                    raise CalendarError("calendar_interval_limit")
                if state != self.library.State.OPEN:
                    continue
                if end is None or end <= begin:
                    raise CalendarError("calendar_interval_invalid")
                if source and source[-1][1] == begin:
                    source[-1] = (source[-1][0], end)
                else:
                    source.append((begin, end))
            if request.inverse:
                source.reverse()
            for begin, end in source:
                left = (first, first, None) if begin == query_first else boundary(zone, begin)
                right = (last, last, None) if end == query_last else boundary(zone, end)
                if right[1] <= first or left[0] >= last:
                    continue
                entry = right if request.inverse else left
                if entry[2] is not None and (
                    entry[0] < last if request.inverse else entry[1] > first
                ):
                    raise CalendarError(entry[2])
                a, b = max(first, left[1]), min(last, right[0])
                if b > a:
                    if remaining <= b - a:
                        due = b - remaining if request.inverse else a + remaining
                        if not FIRST <= due < LAST:
                            raise CalendarError("calendar_date_outside_supported_range")
                        return CalendarResult(
                            configuration_digest=digest(configuration),
                            timezone=configuration.timezone,
                            timezone_sha256=tz_digest,
                            start=start,
                            due=due,
                            working_seconds=request.working_seconds,
                            inverse=request.inverse,
                        )
                    remaining -= b - a
                departure = left if request.inverse else right
                if departure[2] is not None and (
                    departure[1] > first if request.inverse else departure[0] < last
                ):
                    raise CalendarError(departure[2])
            cursor = first if request.inverse else last
        raise CalendarError("calendar_horizon_exhausted")
