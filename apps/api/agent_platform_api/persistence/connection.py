from collections.abc import Iterator
from contextlib import closing, contextmanager
from contextvars import ContextVar
from typing import Any

import psycopg
from psycopg.rows import RowFactory, tuple_row

from agent_platform_api.authorization.errors import LastAdministratorError
from agent_platform_api.events.context import current_event_context

_active: ContextVar[tuple[str, psycopg.Connection[Any]] | None] = ContextVar(
    "platform_transaction", default=None
)


def require_standalone_dispatch() -> None:
    """An external write must never hide its durable intent in an ambient transaction."""
    if _active.get() is not None:
        raise RuntimeError("runtime dispatch requires a standalone transaction boundary")


def _set_event_context(connection: psycopg.Connection[Any]) -> None:
    context = current_event_context()
    connection.execute(
        """SELECT set_config('abp.event_actor_id', %s, true),
        set_config('abp.event_actor_kind', %s, true),
        set_config('abp.event_trace_id', %s, true)""",
        (
            str(context.actor_id) if context else "",
            context.actor_kind if context else "",
            str(context.trace_id) if context else "",
        ),
    )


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
            _set_event_context(connection)
            yield connection
        finally:
            connection.row_factory = previous
        return
    try:
        # Driver __exit__ may raise at deferred commit before closing the connection.
        with closing(psycopg.connect(dsn, row_factory=row_factory)) as connection, connection:
            with connection.cursor(row_factory=tuple_row) as cursor:
                row = cursor.execute(
                    "SELECT to_regclass(%s)", ("platform_access.state",)
                ).fetchone()
                if row and row[0] is not None:
                    cursor.execute("SELECT singleton FROM platform_access.state FOR UPDATE")
            token = _active.set((dsn, connection))
            try:
                _set_event_context(connection)
                yield connection
            finally:
                _active.reset(token)
    except psycopg.DatabaseError as error:
        if error.sqlstate == "P1002":
            raise LastAdministratorError("last access administrator must be retained") from error
        raise
