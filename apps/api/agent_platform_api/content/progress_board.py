"""Transient engine progress of a running knowledge command (telemetry, never evidence).

The processor records what it just read from the engine; the status read shows it. Nothing here is
persisted or trusted: after a restart the next poll fills it again, and a stale entry is ignored."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from uuid import UUID

STALE_SECONDS = 600.0
STAGES = ("queued", "parsing", "done", "failed")


@dataclass(frozen=True)
class Progress:
    percent: int | None
    stage: str


_lock = threading.Lock()
_items: dict[UUID, tuple[float, Progress]] = {}


def record(command_id: UUID, progress: Progress) -> None:
    with _lock:
        _items[command_id] = (time.monotonic(), progress)
        if len(_items) > 256:
            oldest = sorted(_items.items(), key=lambda item: item[1][0])[: len(_items) - 256]
            for key, _ in oldest:
                _items.pop(key, None)


def read(command_id: UUID) -> Progress | None:
    with _lock:
        found = _items.get(command_id)
    if found is None or time.monotonic() - found[0] > STALE_SECONDS:
        return None
    return found[1]


def clear(command_id: UUID) -> None:
    with _lock:
        _items.pop(command_id, None)
