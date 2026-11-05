"""Versioned typed calendar values, rendered by the installed mature interval adapter."""

from datetime import date
from typing import Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.business.domain import Definition

PROFILE: Literal["opening-hours-working-time.v1"] = "opening-hours-working-time.v1"


class ClockInterval(Definition):
    start_minute: int = Field(strict=True, ge=0, le=1439)
    end_minute: int = Field(strict=True, ge=0, le=1440)


class WeeklyInterval(ClockInterval):
    weekday: int = Field(strict=True, ge=1, le=7)


class DateException(Definition):
    date: date
    intervals: tuple[ClockInterval, ...] = Field(default=(), max_length=8)


class CalendarDefinition(Definition):
    profile: Literal["opening-hours-working-time.v1"] = PROFILE
    timezone: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_+\-/]+$")
    weekly: tuple[WeeklyInterval, ...] = Field(min_length=1, max_length=56)
    exceptions: tuple[DateException, ...] = Field(default=(), max_length=366)

    @model_validator(mode="after")
    def unique_intervals(self) -> Self:
        if any(part in ("", ".", "..") for part in self.timezone.split("/")):
            raise ValueError("invalid_timezone")
        if any(not 1970 <= x.date.year < 2038 for x in self.exceptions):
            raise ValueError("calendar_exception_outside_supported_range")
        if len({x.date for x in self.exceptions}) != len(self.exceptions):
            raise ValueError("duplicate_calendar_date")
        groups: list[list[ClockInterval]] = [
            [x for x in self.weekly if x.weekday == day] for day in range(1, 8)
        ]
        groups.extend([list(x.intervals) for x in self.exceptions])
        # Validate the cyclic week, including Sunday spills into Monday. Adjacent
        # intervals are allowed; overlaps must not acquire library-specific precedence.
        week = sorted(
            ((x.weekday - 1) * 1440 + x.start_minute, (x.weekday - 1) * 1440 + end_minute(x))
            for x in self.weekly
        )
        repeated = week + [(start + 10080, end + 10080) for start, end in week]
        if any(right[0] < left[1] for left, right in zip(repeated, repeated[1:], strict=False)):
            raise ValueError("overlapping_calendar_intervals")
        for group in groups:
            intervals = sorted((x.start_minute, end_minute(x)) for x in group)
            if any(
                right[0] < left[1] for left, right in zip(intervals, intervals[1:], strict=False)
            ):
                raise ValueError("overlapping_calendar_intervals")
        return self


def end_minute(interval: ClockInterval) -> int:
    return interval.end_minute + (1440 if interval.end_minute <= interval.start_minute else 0)


class CalendarCalculation(Definition):
    start: AwareDatetime
    working_seconds: int = Field(strict=True, ge=1, le=31536000)
    inverse: bool = Field(default=False, strict=True)


class CalendarResult(Definition):
    profile: Literal["opening-hours-working-time.v1"] = PROFILE
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    timezone: str
    timezone_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    timezone_snapshot: Literal["pytz-2026.5"] = "pytz-2026.5"
    start: AwareDatetime
    due: AwareDatetime
    working_seconds: int
    inverse: bool
