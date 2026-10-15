"""Committed routing claim visible to a ledger-backed intent provider; never HTTP input."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from .routing_domain import RoutingClaim

_CURRENT: ContextVar[RoutingClaim | None] = ContextVar("agent_routing_workload", default=None)


@contextmanager
def routing_workload(claim: RoutingClaim) -> Iterator[None]:
    token = _CURRENT.set(claim)
    try:
        yield
    finally:
        _CURRENT.reset(token)


def current_routing_workload() -> RoutingClaim | None:
    return _CURRENT.get()
