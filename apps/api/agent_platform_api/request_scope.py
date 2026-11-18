"""Per-request memo of read inputs; ends with the request transaction and is never shared.

Only inputs are remembered (a principal read, a policy snapshot, an immutable frozen version).
Every authorization decision is still evaluated, and audited, individually. A computation that
raises is not remembered. Outside a scope nothing is remembered.
"""

from collections.abc import Callable, Hashable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

_MEMO: ContextVar[dict[Hashable, Any] | None] = ContextVar("request_read_memo", default=None)


@contextmanager
def request_read_memo() -> Iterator[None]:
    if _MEMO.get() is not None:
        yield
        return
    token = _MEMO.set({})
    try:
        yield
    finally:
        _MEMO.reset(token)


def remember(key: Hashable, value: Any) -> None:
    """Keep a successfully computed read for this scope; a no-op outside one."""
    memo = _MEMO.get()
    if memo is not None:
        memo[key] = value


def remembered(key: Hashable) -> tuple[bool, Any]:
    """(found, value) for a key already remembered in this scope; never computes."""
    memo = _MEMO.get()
    if memo is None or key not in memo:
        return False, None
    return True, memo[key]


def memoized[Value](key: Hashable, compute: Callable[[], Value]) -> Value:
    memo = _MEMO.get()
    if memo is None:
        return compute()
    if key in memo:
        value: Value = memo[key]
        return value
    value = compute()
    memo[key] = value
    return value
