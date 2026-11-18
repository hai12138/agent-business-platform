"""Server-clock time guidance for agent sessions; never reads a network time source."""

import os
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

DEFAULT_ZONE = "Asia/Shanghai"
FALLBACK_OFFSET = timezone(timedelta(hours=8))
WEEKDAYS = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")


def platform_zone() -> tuple[tzinfo, str]:
    """The configured zone and its label. Only the default zone may fall back to a fixed +08:00
    offset when the zone database is unavailable; any other unknown name is an error."""
    name = os.environ.get("PLATFORM_TIMEZONE", DEFAULT_ZONE).strip() or DEFAULT_ZONE
    try:
        return ZoneInfo(name), name
    except Exception:  # noqa: BLE001 -- unknown name or missing zone database
        if name == DEFAULT_ZONE:
            return FALLBACK_OFFSET, "+08:00（固定偏移）"
        raise ValueError("platform_timezone_invalid") from None


def validate_platform_timezone() -> str:
    return platform_zone()[1]


def time_line(moment: datetime) -> tuple[str, str]:
    """The guidance line for one instant, and the zone label it was rendered in."""
    zone, label = platform_zone()
    local = moment.astimezone(zone)
    day = local.date()
    text = (
        f"当前时间：{day.isoformat()} {WEEKDAYS[day.weekday()]} {local:%H:%M}（{label}）。"
        f"昨天 {(day - timedelta(days=1)).isoformat()}，今天 {day.isoformat()}，"
        f"明天 {(day + timedelta(days=1)).isoformat()}。"
        "用户说的相对日期按此换算，填写日期字段时使用 YYYY-MM-DD。"
    )
    return text, label


def now_line() -> tuple[str, str]:
    return time_line(datetime.now(UTC))
