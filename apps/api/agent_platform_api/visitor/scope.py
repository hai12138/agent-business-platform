"""The server-side visitor grant: set only by the visitor service, never from a request header."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class VisitorGrant:
    tenant: UUID
    user: UUID  # the tenant's system visitor platform user
    link: UUID  # the public link (release channel) the visitor came through


_grant: ContextVar[VisitorGrant | None] = ContextVar("visitor_grant", default=None)


# Installed by the visitor composition: turn id -> the scope its worker run must execute in.
TURN_SCOPE: Callable[[UUID], AbstractContextManager[None]] | None = None


def turn_scope(turn_id: UUID) -> AbstractContextManager[None]:
    """The scope of a stored turn, re-evaluated from the stored mapping; none for people."""
    return TURN_SCOPE(turn_id) if TURN_SCOPE is not None else nullcontext()


def current_grant() -> VisitorGrant | None:
    return _grant.get()


@contextmanager
def visitor_scope(grant: VisitorGrant) -> Iterator[None]:
    token = _grant.set(grant)
    try:
        yield
    finally:
        _grant.reset(token)
