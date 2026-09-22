from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

import psycopg
from psycopg.rows import RowFactory, tuple_row

from agent_platform_api.authorization.errors import LastAdministratorError

_active: ContextVar[tuple[str, psycopg.Connection[Any]] | None] = ContextVar(
    "platform_transaction", default=None
)


def require_standalone_dispatch() -> None:
    """An external write must never hide its durable intent in an ambient transaction."""
    if _active.get() is not None:
        raise RuntimeError("runtime dispatch requires a standalone transaction boundary")


@contextmanager
def platform_connection(
    dsn: str, *, row_factory: RowFactory[Any] = tuple_row
) -> Iterator[psycopg.Connection[Any]]:
    """One platform transaction per Application operation; no provider-private DB access.

    The security latch orders current-fact reads and commands with revocation across
    processes. A trusted Application transaction can lend its connection to existing
    repositories without changing their public contracts. No process-local decision cache.
    """
    existing = _active.get()
    if existing is not None:
        if existing[0] != dsn:
            raise RuntimeError("cross-database transaction is prohibited")
        connection = existing[1]
        previous = connection.row_factory
        connection.row_factory = row_factory
        try:
            yield connection
        finally:
            connection.row_factory = previous
        return
    try:
        with psycopg.connect(dsn, row_factory=row_factory) as connection:
            with connection.cursor(row_factory=tuple_row) as cursor:
                row = cursor.execute(
                    "SELECT to_regclass(%s)", ("platform_access.state",)
                ).fetchone()
                if row and row[0] is not None:
                    cursor.execute("SELECT singleton FROM platform_access.state FOR UPDATE")
            token = _active.set((dsn, connection))
            try:
                yield connection
            finally:
                _active.reset(token)
    except psycopg.DatabaseError as error:
        if error.sqlstate == "P1002":
            raise LastAdministratorError("last access administrator must be retained") from error
        raise
