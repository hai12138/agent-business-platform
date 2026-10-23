"""Request-local modeling scope; attribution alone is never an authorization grant."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID

from agent_platform_api.events.context import current_event_context


@dataclass(frozen=True)
class ModelingResourceContext:
    business_id: UUID
    actor_id: UUID
    trace_id: UUID


_current: ContextVar[ModelingResourceContext | None] = ContextVar(
    "modeling_resource_context", default=None
)


def current_resource_context() -> ModelingResourceContext | None:
    context, event = _current.get(), current_event_context()
    if context is None or event is None or event.actor_kind != "human":
        return None
    return context if context.actor_id == event.actor_id else None


@contextmanager
def modeling_resource_context(
    business_id: UUID | None, actor_id: UUID, trace_id: UUID
) -> Iterator[None]:
    """Enter only after current Business authorization; always clear nested/create scopes."""
    token = _current.set(
        ModelingResourceContext(business_id, actor_id, trace_id) if business_id else None
    )
    try:
        yield
    finally:
        _current.reset(token)
