import math
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Literal

import psycopg
from psycopg.pq import TransactionStatus
from psycopg.rows import RowFactory, tuple_row

from agent_platform_api.authorization.errors import LastAdministratorError
from agent_platform_api.events.context import current_event_context

_LatchMode = Literal["share", "exclusive"]

_active: ContextVar[tuple[str, psycopg.Connection[Any], _LatchMode] | None] = ContextVar(
    "platform_transaction", default=None
)
_latch_mode: ContextVar[_LatchMode] = ContextVar(
    "platform_security_latch_mode", default="exclusive"
)
_database_deadline: ContextVar[float | None] = ContextVar(
    "platform_database_deadline", default=None
)
_active_database_limit: ContextVar[tuple[float, int] | None] = ContextVar(
    "platform_transaction_database_limit", default=None
)

_POOL_MAX_IDLE = 8
_POOL_MAX_AGE_SECONDS = 300.0
_pool_lock = threading.Lock()
_pool_idle: dict[str, list[tuple[psycopg.Connection[Any], float]]] = {}


_policy_audit_rollback: ContextVar[list[tuple[str, Any]] | None] = ContextVar(
    "policy_audit_rollback", default=None
)


class _EventContextState:
    """Event GUCs applied by the owner transaction and whether a borrow diverged."""

    __slots__ = ("values", "dirty")

    def __init__(self, values: tuple[str, str, str]) -> None:
        self.values = values
        self.dirty = False


_event_context_state: ContextVar[_EventContextState | None] = ContextVar(
    "platform_event_context_state", default=None
)


def retain_policy_audit_on_rollback(dsn: str, record: Any) -> None:
    pending = _policy_audit_rollback.get()
    current = _active.get()
    if pending is None or current is None or current[0] != dsn:
        raise RuntimeError("policy_audit_requires_owned_transaction")
    pending.append((dsn, record))


@contextmanager
def platform_shared_latch() -> Iterator[None]:
    """HTTP safe-method scope: reads share the security latch; commands stay exclusive."""
    token = _latch_mode.set("share")
    try:
        yield
    finally:
        _latch_mode.reset(token)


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


def _event_context_values() -> tuple[str, str, str]:
    context = current_event_context()
    return (
        str(context.actor_id) if context else "",
        context.actor_kind if context else "",
        str(context.trace_id) if context else "",
    )


def _set_event_context(
    connection: psycopg.Connection[Any], values: tuple[str, str, str]
) -> None:
    connection.execute(
        """SELECT set_config('abp.event_actor_id', %s, true),
        set_config('abp.event_actor_kind', %s, true),
        set_config('abp.event_trace_id', %s, true)""",
        values,
    )


def _connection_idle(connection: psycopg.Connection[Any]) -> bool:
    try:
        return (
            not connection.closed
            and connection.info.transaction_status is TransactionStatus.IDLE
        )
    except Exception:
        return False


def _close_quietly(connection: psycopg.Connection[Any]) -> None:
    try:
        connection.close()
    except Exception:
        pass


def _checkout(
    dsn: str, row_factory: RowFactory[Any], *, deadline: bool, reuse: bool = True
) -> tuple[psycopg.Connection[Any], float, bool]:
    """Return (connection, monotonic birth, reused); stale idle entries are discarded."""
    if reuse:
        with _pool_lock:
            idle = _pool_idle.get(dsn)
            while idle:
                connection, born = idle.pop()
                if (
                    _connection_idle(connection)
                    and time.monotonic() - born <= _POOL_MAX_AGE_SECONDS
                ):
                    connection.row_factory = row_factory
                    return connection, born, True
                _close_quietly(connection)
            _pool_idle.pop(dsn, None)
    # Driver __exit__ may raise at deferred commit before closing the connection.
    # An explicit kwarg overrides a longer DSN value; psycopg's minimum is 2s.
    connection = (
        psycopg.connect(dsn, row_factory=row_factory, connect_timeout=2)
        if deadline
        else psycopg.connect(dsn, row_factory=row_factory)
    )
    connection.prepare_threshold = None
    connection.row_factory = row_factory
    return connection, time.monotonic(), False


def _release(dsn: str, connection: psycopg.Connection[Any], born: float) -> None:
    if not _connection_idle(connection):
        _close_quietly(connection)
        return
    connection.row_factory = tuple_row
    with _pool_lock:
        idle = _pool_idle.setdefault(dsn, [])
        if len(idle) < _POOL_MAX_IDLE:
            idle.append((connection, born))
            return
    _close_quietly(connection)


def _reset_platform_connection_pool() -> None:
    """Test hook: drop every idle pooled connection."""
    with _pool_lock:
        pooled = [
            connection
            for connections in _pool_idle.values()
            for connection, _born in connections
        ]
        _pool_idle.clear()
    for connection in pooled:
        _close_quietly(connection)


def _security_latch(
    connection: psycopg.Connection[Any], exclusive: bool
) -> tuple[tuple[float, int] | None, _LatchMode]:
    limit = _apply_database_deadline(connection, None)
    share = _latch_mode.get() == "share" and not exclusive
    with connection.cursor(row_factory=tuple_row) as cursor:
        row = cursor.execute(
            "SELECT to_regclass(%s)", ("platform_access.state",)
        ).fetchone()
        if row and row[0] is not None:
            cursor.execute(
                "SELECT singleton FROM platform_access.state "
                + ("FOR SHARE" if share else "FOR UPDATE")
            )
    limit = _apply_database_deadline(connection, limit)
    return limit, "share" if share else "exclusive"


@contextmanager
def platform_connection(
    dsn: str, *, row_factory: RowFactory[Any] = tuple_row, exclusive: bool = False
) -> Iterator[psycopg.Connection[Any]]:
    """One platform transaction per Application operation; no provider-private DB access.

    The security latch orders current-fact reads and commands with revocation across
    processes. A trusted Application transaction can lend its connection to existing
    repositories without changing their public contracts. No process-local decision cache.
    Reads under the HTTP safe-method scope share the latch while commands/revocation
    remain exclusive; a borrowed exclusive writer never upgrades a shared owner.
    """
    existing = _active.get()
    if existing is not None:
        if existing[0] != dsn:
            raise RuntimeError("cross-database transaction is prohibited")
        if exclusive and existing[2] == "share":
            raise RuntimeError("security_latch_exclusive_required")
        connection = existing[1]
        previous = connection.row_factory
        connection.row_factory = row_factory
        try:
            limit = _apply_database_deadline(connection, _active_database_limit.get())
            # Retain a borrowed scope's shorter timeout for the owning transaction.
            _active_database_limit.set(limit)
            values = _event_context_values()
            state = _event_context_state.get()
            # Owner values precede any savepoint; once a different value ran, a
            # rollback could have restored others, so every later borrow re-sets.
            if state is None or state.dirty or values != state.values:
                _set_event_context(connection, values)
                if state is not None and values != state.values:
                    state.dirty = True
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
        deadline = expires is not None
        connection, born, reused = _checkout(dsn, row_factory, deadline=deadline)
        try:
            try:
                limit, mode = _security_latch(connection, exclusive)
            except (psycopg.OperationalError, psycopg.InterfaceError):
                if not reused:
                    raise
                # A pooled connection can be dead before the first statement; nothing ran.
                _close_quietly(connection)
                connection, born, reused = _checkout(
                    dsn, row_factory, deadline=deadline, reuse=False
                )
                limit, mode = _security_latch(connection, exclusive)
            token = _active.set((dsn, connection, mode))
            values = _event_context_values()
            state_token = _event_context_state.set(_EventContextState(values))
            limit_token = _active_database_limit.set(limit)
            try:
                _set_event_context(connection, values)
                if limit is not None:
                    _remaining_milliseconds(limit[0])
                yield connection
            finally:
                _active.reset(token)
                _event_context_state.reset(state_token)
                _active_database_limit.reset(limit_token)
            connection.commit()
            _release(dsn, connection, born)
        except BaseException:
            try:
                connection.rollback()
            except Exception:
                pass
            _close_quietly(connection)
            raise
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
