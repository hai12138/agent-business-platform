"""Platform answer to an agent's question in an automatic test; pure, never calls a model."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

MAX_FOLLOW_UP_ROUNDS = 3
SEPARATOR = "；"
FILE_ANSWER = "附件已上传（文件字段填写 TEST_ATTACHMENT）"
_UPDATED = " · 更新"

type FollowUpKind = Literal["candidate_choice", "supplement", "field_values", "action_choice"]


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
    step: str = ""
    action: str = ""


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


def _asked_action(reply: str, tools: Sequence[ResponderTool], expected: UUID) -> str | None:
    """The expected action's name when the reply names two or more actions of the same step."""
    wanted = next((tool for tool in tools if tool.publication_id == expected), None)
    if wanted is None or not wanted.step or not wanted.action:
        return None
    named = {tool.action for tool in tools if tool.step == wanted.step and tool.action in reply}
    return wanted.action if len(named) >= 2 and wanted.action in named else None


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
    2. The expected action's name when the reply names two or more actions of that step.
    3. The test value of every input field of the expected tool that the reply names exactly
       (file fields answer with a fixed text); in the same message as the choice, if any.
    4. Otherwise the case's supplement, once.
    5. Otherwise nothing. At most three rounds in total; no segment is ever sent twice.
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
    action = _asked_action(reply, tools, expected)
    if action is not None and action not in sent_segments:
        parts.append(action)
    has_action = action is not None and action in parts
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
        kind: FollowUpKind = (
            "candidate_choice"
            if has_choice
            else "action_choice"
            if has_action and len(parts) == 1
            else "field_values"
        )
        return kind, SEPARATOR.join(parts)
    if supplement and supplement not in sent_texts:
        return "supplement", supplement
    return None
