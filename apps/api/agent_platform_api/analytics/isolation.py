"""Provider dispatch must never run inside a request's platform transaction."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from agent_platform_api.persistence import connection


class DispatchInsideTransactionError(RuntimeError):
    """The caller holds the request's platform transaction (and its security latch)."""


def require_clean_context() -> None:
    """A provider call from inside a request transaction would wait on the latch that the same
    request holds: refuse instead of hanging the platform. Such work belongs to a worker."""
    if connection._active.get() is not None:
        raise DispatchInsideTransactionError("analytics_model_dispatch_requires_worker")


def run_outside_transaction[T](function: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """Run `function` in a fresh thread, which starts with a clean context (no ambient platform
    transaction or latch), and wait for its result. Authorization stays in the calling request."""
    require_clean_context()
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(function, *args, **kwargs).result()
