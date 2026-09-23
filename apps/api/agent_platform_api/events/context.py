from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal
from uuid import UUID


@dataclass(frozen=True)
class EventContext:
    actor_id: UUID
    actor_kind: Literal["human", "service"]
    trace_id: UUID


_current: ContextVar[EventContext | None] = ContextVar("platform_event_context", default=None)


def current_event_context() -> EventContext | None:
    return _current.get()


@contextmanager
def event_context(
    *,
    actor_id: UUID,
    actor_kind: Literal["human", "service"],
    trace_id: UUID,
) -> Iterator[None]:
    """Trusted application attribution, never a client-provided authorization grant."""
    token = _current.set(EventContext(actor_id, actor_kind, trace_id))
    try:
        yield
    finally:
        _current.reset(token)
