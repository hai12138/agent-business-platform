"""In-memory stand-in for platform_connection's owner/borrow _active semantics."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

import psycopg

from agent_platform_api.persistence.connection import _active


@contextmanager
def fake_platform_transaction(dsn: str = "memory") -> Iterator[None]:
    """Set the owner latch token when absent; nested calls borrow it unchanged."""
    existing = _active.get()
    if existing is not None:
        if existing[0] != dsn:
            raise RuntimeError("cross-database transaction is prohibited")
        yield
        return
    connection = cast(psycopg.Connection[Any], object())
    token = _active.set((dsn, connection, "exclusive"))
    try:
        yield
    finally:
        _active.reset(token)
