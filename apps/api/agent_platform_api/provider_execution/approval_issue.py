"""Why an existing approval could not be turned into a usable policy (finite reason, no values).

The reader returns "no policy" for both a missing approval and an approval whose model
configuration the platform cannot use; this note lets readiness tell the two apart."""

from __future__ import annotations

import threading
import time
from uuid import UUID

STALE_SECONDS = 600.0
_lock = threading.Lock()
_notes: dict[UUID, tuple[float, str]] = {}


def note(registry_id: UUID, code: str) -> None:
    with _lock:
        _notes[registry_id] = (time.monotonic(), code)
        if len(_notes) > 256:
            for key in sorted(_notes, key=lambda k: _notes[k][0])[: len(_notes) - 256]:
                _notes.pop(key, None)


def clear(registry_id: UUID) -> None:
    with _lock:
        _notes.pop(registry_id, None)


def read(registry_id: UUID) -> str | None:
    with _lock:
        found = _notes.get(registry_id)
    return found[1] if found and time.monotonic() - found[0] <= STALE_SECONDS else None


FIELD_CODES = {"model": "model_id_unsupported"}


def code_for(field: object) -> str:
    return FIELD_CODES.get(str(field), "model_configuration_unsupported")
