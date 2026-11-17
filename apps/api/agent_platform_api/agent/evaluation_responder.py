"""Platform answer to an agent's question in an automatic test; pure, never calls a model."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

MAX_FOLLOW_UP_ROUNDS = 3
SEPARATOR = "；"
FILE_ANSWER = "附件使用测试附件"
_UPDATED = " · 更新"

type FollowUpKind = Literal["candidate_choice", "supplement", "field_values"]


@dataclass(frozen=True)
class ResponderField:
    """An input field of a tool: platform id and the label the agent sees."""

    field_id: str
    label: str


@dataclass(frozen=True)
class ResponderTool:
    """A tool of the turn: its capability, offered target labels and input fields."""

    publication_id: UUID
    labels: tuple[str, ...]
    fields: tuple[ResponderField, ...] = ()


def choice_text(label: str) -> str:
    return f"就「{label}」那一条"


def field_text(label: str, value: str) -> str:
    return f"{label}：{value}"


def _variants(label: str) -> tuple[str, ...]:
    """The full label and its prefix before the update stamp (models often drop the stamp)."""
    prefix = label.split(_UPDATED)[0] if _UPDATED in label else ""
    return (label, prefix) if prefix and prefix != label else (label,)


def _position(reply: str, label: str) -> int:
    found = [reply.find(item) for item in _variants(label) if item]
    found = [item for item in found if item >= 0]
    return min(found) if found else -1


def next_message(
    reply: str,
    tools: Sequence[ResponderTool],
    expected: UUID | None,
    supplement: str | None,
    sent: Sequence[tuple[FollowUpKind, str]],
    field_values: Mapping[str, str] | None = None,
) -> tuple[FollowUpKind, str] | None:
    """Next follow-up of a positive case, or None when the platform has nothing to add.

    1. A candidate label of the reply (full label or its prefix before the update stamp):
       the expected capability's tool first, then the earliest; the answer names the full label.
    2. The test value of every input field of the expected tool that the reply names exactly
       (file fields answer with a fixed text); in the same message as the choice, if any.
    3. Otherwise the case's supplement, once.
    4. Otherwise nothing. At most three rounds in total; no segment is ever sent twice.
    """
    if expected is None or len(sent) >= MAX_FOLLOW_UP_ROUNDS:
        return None
    sent_texts = {text for _kind, text in sent}
    sent_segments = {part for text in sent_texts for part in text.split(SEPARATOR)}
    found: list[tuple[bool, int, str]] = []
    for tool in tools:
        for label in tool.labels:
            position = _position(reply, label) if label else -1
            if position >= 0:
                found.append((tool.publication_id != expected, position, label))
    parts: list[str] = []
    for _other, _at, label in sorted(found):
        segment = choice_text(label)
        if segment not in sent_segments:
            parts.append(segment)
            break
    has_choice = bool(parts)
    asked: list[tuple[int, ResponderField]] = []
    for tool in tools:
        if tool.publication_id != expected:
            continue
        for item in tool.fields:
            position = reply.find(item.label) if item.label else -1
            if position >= 0:
                asked.append((position, item))
    values = field_values or {}
    seen: set[str] = set()
    for _at, item in sorted(asked, key=lambda row: row[0]):
        if item.field_id in seen:
            continue
        seen.add(item.field_id)
        segment = field_text(item.label, values.get(item.field_id, FILE_ANSWER))
        if segment not in sent_segments:
            parts.append(segment)
    if parts:
        return ("candidate_choice" if has_choice else "field_values"), SEPARATOR.join(parts)
    if supplement and supplement not in sent_texts:
        return "supplement", supplement
    return None
