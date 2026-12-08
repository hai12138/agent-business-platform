"""Records and pure helpers of the WeChat ClawBot channel (no I/O)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol
from uuid import UUID

MAX_TEXT = 16000
SEND_CHUNK = 2000
PUSH_WINDOW = timedelta(hours=24)
MAX_REFRESHES = 3
MAX_BINDINGS_POLLED = 200
KIND_BY_TYPE = {1: "text", 2: "image", 3: "voice", 4: "file", 5: "video"}


class ChannelError(Exception):
    def __init__(self, code: str, status: int = 422) -> None:
        super().__init__(code)
        self.code, self.status = code, status


@dataclass(frozen=True)
class Binding:
    id: UUID
    platform_user_id: UUID
    ilink_bot_id: str
    ilink_user_id: str
    base_url: str
    current_agent_id: UUID | None
    state: str
    created_at: datetime


@dataclass(frozen=True)
class InboundMessage:
    id: UUID
    external_id: str
    kind: str
    text: str
    received_at: datetime


class InboundHandler(Protocol):
    def handle(self, binding: Binding, message: InboundMessage) -> str | None:
        """The reply text for the bound person, or None for no reply."""
        ...


def mask_bot(bot_id: str) -> str:
    return bot_id[:6] + "…"


def split_text(text: str, size: int = SEND_CHUNK) -> list[str]:
    """Pieces of at most `size` characters, in order; an empty text is one empty piece."""
    return [text[i : i + size] for i in range(0, len(text), size)] or [""]


def parse_message(raw: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """(external id, kind, text) of one `msgs` entry; None unless `message_type == 1`."""
    if raw.get("message_type") != 1:
        return None
    items = [i for i in raw.get("item_list") or [] if isinstance(i, dict)]
    types = [i.get("type") for i in items]
    text = " ".join(
        str((i.get("text_item") or {}).get("text") or "") for i in items if i.get("type") == 1
    ).strip()
    voice = " ".join(
        str((i.get("voice_item") or {}).get("text") or "") for i in items if i.get("type") == 3
    ).strip()
    if 1 in types and text:
        kind, body = "text", text
    elif 3 in types:
        kind, body = "voice", voice
    else:
        first = next((KIND_BY_TYPE[t] for t in types if t in KIND_BY_TYPE), "other")
        kind, body = first, ""
    return str(raw.get("message_id")), kind, body[:MAX_TEXT]
