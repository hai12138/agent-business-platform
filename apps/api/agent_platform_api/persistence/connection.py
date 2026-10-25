import math
import time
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
_database_deadline: ContextVar[float | None] = ContextVar(
    "platform_database_deadline", default=None
)
_active_database_limit: ContextVar[tuple[float, int] | None] = ContextVar(
    "platform_transaction_database_limit", default=None
)


_policy_audit_rollback: ContextVar[list[tuple[str, Any]] | None] = ContextVar(
    "policy_audit_rollback", default=None
)


def retain_policy_audit_on_rollback(dsn: str, record: Any) -> None:
    pending = _policy_audit_rollback.get()
    current = _active.get()
    if pending is None or current is None or current[0] != dsn:
        raise RuntimeError("policy_audit_requires_owned_transaction")
    pending.append((dsn, record))


def _remaining_milliseconds(expires: float) -> int:
    remaining = expires - time.monotonic()
    if remaining < 0.001:
        raise TimeoutError("platform_database_deadline")
    return max(1, min(1000, int(remaining * 1000)))


@contextmanager
def platform_database_deadline(expires_monotonic: float) -> Iterator[None]:
    """Opt in to finite database waits; nested scopes can only shorten a deadline.

    Statement/lock waits are capped at one second and the remaining budget. Psycopg
    enforces a minimum two-second connect timeout, not a subsecond wall-clock bound.
    The caller still needs a bounded supervisor for DNS/socket/driver stalls.
    """
    if isinstance(expires_monotonic, bool) or not math.isfinite(expires_monotonic):
        raise ValueError("invalid_platform_database_deadline")
    previous = _database_deadline.get()
    expires = min(previous, expires_monotonic) if previous is not None else expires_monotonic
    _remaining_milliseconds(expires)
    token = _database_deadline.set(expires)
    try:
        yield
    finally:
        _database_deadline.reset(token)


def _apply_database_deadline(
    connection: psycopg.Connection[Any], previous: tuple[float, int] | None
) -> tuple[float, int] | None:
    expires = _database_deadline.get()
    if previous is not None:
        expires = min(previous[0], expires) if expires is not None else previous[0]
    if expires is None:
        return None
    milliseconds = _remaining_milliseconds(expires)
    if previous is not None:
        milliseconds = min(milliseconds, previous[1])
    connection.execute(
        "SELECT set_config('statement_timeout', %s, true), set_config('lock_timeout', %s, true)",
        (f"{milliseconds}ms", f"{milliseconds}ms"),
    )
    _remaining_milliseconds(expires)
    return expires, milliseconds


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
            limit = _apply_database_deadline(connection, _active_database_limit.get())
            # Retain a borrowed scope's shorter timeout for the owning transaction.
            _active_database_limit.set(limit)
            _set_event_context(connection)
            if limit is not None:
                _remaining_milliseconds(limit[0])
            yield connection
        finally:
            connection.row_factory = previous
        return
    audit_records: list[tuple[str, Any]] = []
    audit_token = _policy_audit_rollback.set(audit_records)
    try:
        expires = _database_deadline.get()
        if expires is not None:
            _remaining_milliseconds(expires)
        # Driver __exit__ may raise at deferred commit before closing the connection.
        # An explicit kwarg overrides a longer DSN value; psycopg's minimum is 2s.
        opened = (
            psycopg.connect(dsn, row_factory=row_factory, connect_timeout=2)
            if expires is not None
            else psycopg.connect(dsn, row_factory=row_factory)
        )
        with closing(opened) as connection, connection:
            limit = _apply_database_deadline(connection, None)
            with connection.cursor(row_factory=tuple_row) as cursor:
                row = cursor.execute(
                    "SELECT to_regclass(%s)", ("platform_access.state",)
                ).fetchone()
                if row and row[0] is not None:
                    cursor.execute("SELECT singleton FROM platform_access.state FOR UPDATE")
            limit = _apply_database_deadline(connection, limit)
            token = _active.set((dsn, connection))
            limit_token = _active_database_limit.set(limit)
            try:
                _set_event_context(connection)
                if limit is not None:
                    _remaining_milliseconds(limit[0])
                yield connection
            finally:
                _active.reset(token)
                _active_database_limit.reset(limit_token)
    except Exception as error:
        # The original owner has rolled back and released its latch. Retain the captured
        # facts without rereading mutable authority or retrying any command/effect.
        from .business_policy_runtime_audit import append_policy_audit

        for audit_dsn, record in audit_records:
            append_policy_audit(
                audit_dsn,
                record.model_copy(update={"transaction_rolled_back": True}),
                retaining=True,
            )
        if isinstance(error, psycopg.DatabaseError) and error.sqlstate == "P1002":
            raise LastAdministratorError("last access administrator must be retained") from error
        raise

    finally:
        _policy_audit_rollback.reset(audit_token)
