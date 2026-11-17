"""Platform answer to an agent's question in an automatic test; pure, never calls a model."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

MAX_FOLLOW_UP_ROUNDS = 3

type FollowUpKind = Literal["candidate_choice", "supplement"]


@dataclass(frozen=True)
class ResponderTool:
    """A tool of the turn: its capability and the exact labels the platform offered for it."""

    publication_id: UUID
    labels: tuple[str, ...]


def choice_text(label: str) -> str:
    return f"就「{label}」那一条"


def next_message(
    reply: str,
    tools: Sequence[ResponderTool],
    expected: UUID | None,
    supplement: str | None,
    sent: Sequence[tuple[FollowUpKind, str]],
) -> tuple[FollowUpKind, str] | None:
    """Next follow-up of a positive case, or None when the platform has nothing to add.

    1. The first label of the expected capability's tool that occurs in the reply (exact text),
       else the first label of any tool; the answer names that label.
    2. Otherwise the case's supplement, once.
    3. Otherwise nothing. At most three rounds in total.
    """
    if expected is None or len(sent) >= MAX_FOLLOW_UP_ROUNDS:
        return None
    sent_texts = {text for _kind, text in sent}
    found: list[tuple[int, bool, str]] = []
    for tool in tools:
        for label in tool.labels:
            position = reply.find(label) if label else -1
            if position >= 0:
                found.append((position, tool.publication_id != expected, label))
    for _position, _other, label in sorted(found, key=lambda item: (item[1], item[0])):
        text = choice_text(label)
        if text not in sent_texts:
            return "candidate_choice", text
    if supplement and supplement not in sent_texts:
        return "supplement", supplement
    return None
