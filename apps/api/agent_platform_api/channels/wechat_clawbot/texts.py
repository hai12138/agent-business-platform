"""WeChat reply text: light markdown to plain text, and the pending-offer message."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

MAX_OFFER_FIELDS = 12
VALUE_LIMIT = 200
CONFIRM_WORDS = frozenset({"确认", "确定", "是", "同意"})
CANCEL_WORDS = frozenset({"取消", "不用了", "放弃"})
_LINK = re.compile(r"!?\[([^\]]*)\]\(([^)\s]+)[^)]*\)")
_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def plain_text(markdown: str) -> str:
    """Strip emphasis, headings, code ticks and fences; tables become `列1：值；列2：值` lines and
    links become `文字（地址）`."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    header: list[str] | None = None
    index = 0
    while index < len(lines):
        line = lines[index]
        if (
            line.strip().startswith("|")
            and index + 1 < len(lines)
            and _SEPARATOR.match(lines[index + 1])
        ):
            header = _cells(line)
            index += 2
            continue
        if header is not None and line.strip().startswith("|"):
            row = _cells(line)
            out.append("；".join(f"{h}：{v}" for h, v in zip(header, row, strict=False) if h or v))
            index += 1
            continue
        header = None
        index += 1
        if line.strip().startswith("```"):
            continue
        line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)
        line = _LINK.sub(lambda m: f"{m[1]}（{m[2]}）" if m[1] else m[2], line)
        line = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m[1] or m[2], line)
        line = line.replace("**", "").replace("__", "").replace("`", "")
        out.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def offer_needs_web(
    fields: Mapping[str, Any], display: Mapping[str, Mapping[str, str | None]]
) -> bool:
    """More than 12 fields, or any file the person would have to provide, is done on the web."""
    return len(fields) > MAX_OFFER_FIELDS or any(
        (display.get(key) or {}).get("file_name") is not None for key in fields
    )


def offer_message(
    capability_name: str,
    fields: Mapping[str, Any],
    display: Mapping[str, Mapping[str, str | None]],
    summary: Sequence[tuple[str, str]] = (),
) -> str:
    lines = [f"待确认：{capability_name}"]
    lines.extend(f"{label}：{value}" for label, value in summary)
    if summary and fields:
        lines.append("本次提交：")
    for key, value in fields.items():
        shown = display.get(key) or {}
        label = shown.get("label") or "字段"
        text = shown.get("file_name") or ("（未填）" if value in (None, "") else str(value))
        lines.append(f"{label}：{text[:VALUE_LIMIT]}")
    lines.append("回复「确认」执行，回复「取消」放弃。")
    return "\n".join(lines)
