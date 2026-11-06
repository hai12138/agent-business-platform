"""Security latch modes and bounded platform connection reuse over fake driver I/O.

Only connect/cursor/commit/rollback/close is synthetic; the installed psycopg
Connection surface used by connection.py runs unchanged. No test here connects
to PostgreSQL.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi import FastAPI
from psycopg.pq import TransactionStatus
from psycopg.rows import RowFactory, dict_row, tuple_row
from starlette.types import ASGIApp, Message, Scope

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.domain import (
    AuthorizationDecision,
    DecisionEffect,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import LastAdministratorError
from agent_platform_api.authorization.http import AccessMiddleware
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence import business_policy_impact as impact_module
from agent_platform_api.persistence import connection as module
from agent_platform_api.persistence.business_policy_impact import (
    PostgresBusinessPolicyImpact,
)

DSN = "postgresql://synthetic.invalid/latch-pool"
SUBJECT = Subject(UUID(int=1), SubjectKind.HUMAN)


class _Cursor:
    def __init__(self, connection: _Connection) -> None:
        self._connection = connection

    def execute(self, query: str, params: object = None) -> _Cursor:
        self._connection.statements.append((query, params))
        self._connection._fail("catalog" if "to_regclass" in query else "latch")
        return self

    def fetchone(self) -> tuple[str]:
        return ("platform_access.state",)

    def __enter__(self) -> _Cursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class _Connection:
    """One psycopg Connection stand-in; every connect() returns a distinct instance."""

    def __init__(self, driver: _Driver, row_factory: RowFactory[Any]) -> None:
        self.driver = driver
        self.row_factory = row_factory
        self.prepare_threshold: int | None = 5
        self.closed = False
        self.commits = 0
        self.rollbacks = 0
        self.statements: list[tuple[str, object]] = []
        self.info = SimpleNamespace(transaction_status=TransactionStatus.IDLE)
        self.commit_error: BaseException | None = None
        self.rollback_error: BaseException | None = None
        self.setup_error: BaseException | None = None
        self.fail_at: str | None = None
        self.status_after_commit = TransactionStatus.IDLE

    def _fail(self, stage: str) -> None:
        if self.fail_at == stage and self.setup_error is not None:
            raise self.setup_error

    def cursor(self, **_kwargs: object) -> _Cursor:
        return _Cursor(self)

    def execute(self, query: str, params: object = None) -> _Connection:
        self.statements.append((query, params))
        self._fail("event" if "abp.event" in str(query) else "execute")
        return self

    def commit(self) -> None:
        self.commits += 1
        if self.commit_error is not None:
            raise self.commit_error
        self.info.transaction_status = self.status_after_commit

    def rollback(self) -> None:
        self.rollbacks += 1
        if self.rollback_error is not None:
            raise self.rollback_error
        self.info.transaction_status = TransactionStatus.IDLE

    def close(self) -> None:
        self.closed = True
        self.driver.closed_count += 1


class _Driver:
    def __init__(self) -> None:
        self.connects: list[dict[str, object]] = []
        self.connections: list[_Connection] = []
        self.closed_count = 0
        self.on_connect: Callable[[_Connection], None] | None = None

    def connect(self, dsn: str, **kwargs: object) -> psycopg.Connection[Any]:
        assert dsn == DSN
        self.connects.append(dict(kwargs))
        connection = _Connection(self, cast(RowFactory[Any], kwargs["row_factory"]))
        self.connections.append(connection)
        if self.on_connect is not None:
            self.on_connect(connection)
        return cast(psycopg.Connection[Any], connection)


@pytest.fixture
def driver(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Driver]:
    module._reset_platform_connection_pool()
    value = _Driver()
    monkeypatch.setattr(psycopg, "connect", value.connect)
    yield value
    module._reset_platform_connection_pool()


def _latch_statements(connection: _Connection) -> list[str]:
    return [
        query
        for query, _params in connection.statements
        if "platform_access.state" in query and "FOR " in query
    ]


def _pooled() -> list[_Connection]:
    return [
        cast(_Connection, connection)
        for connections in module._pool_idle.values()
        for connection, _born in connections
    ]


def test_default_owner_takes_exclusive_latch_and_reuse_skips_connect(
    driver: _Driver,
) -> None:
    with module.platform_connection(DSN, row_factory=dict_row) as first:
        assert first is cast(psycopg.Connection[Any], driver.connections[0])
    # A successful commit returns the connection idle with the default row factory.
    assert driver.connections[0].row_factory is tuple_row
    assert driver.connections[0].prepare_threshold is None
    assert driver.connections[0] in _pooled()
    with module.platform_connection(DSN) as second:
        assert second is first
    assert len(driver.connections) == 1
    assert _latch_statements(driver.connections[0]) == [
        "SELECT singleton FROM platform_access.state FOR UPDATE",
        "SELECT singleton FROM platform_access.state FOR UPDATE",
    ]
    assert not driver.connections[0].closed


def test_shared_latch_scope_is_restored_and_owner_takes_for_share(driver: _Driver) -> None:
    assert module._latch_mode.get() == "exclusive"
    with module.platform_shared_latch():
        assert module._latch_mode.get() == "share"
        with module.platform_shared_latch():
            assert module._latch_mode.get() == "share"
        assert module._latch_mode.get() == "share"
        with module.platform_connection(DSN) as connection:
            assert _latch_statements(cast(_Connection, connection)) == [
                "SELECT singleton FROM platform_access.state FOR SHARE"
            ]
    assert module._latch_mode.get() == "exclusive"
    with module.platform_connection(DSN) as connection:
        assert _latch_statements(cast(_Connection, connection))[-1] == (
            "SELECT singleton FROM platform_access.state FOR UPDATE"
        )


def test_exclusive_writer_owner_overrides_shared_scope(driver: _Driver) -> None:
    with module.platform_shared_latch():
        with module.platform_connection(DSN, exclusive=True) as connection:
            assert _latch_statements(cast(_Connection, connection)) == [
                "SELECT singleton FROM platform_access.state FOR UPDATE"
            ]


def test_borrowed_exclusive_under_shared_owner_fails_closed_without_upgrade(
    driver: _Driver,
) -> None:
    owner_connection: _Connection | None = None
    before = 0
    with (
        module.platform_shared_latch(),
        pytest.raises(RuntimeError, match="security_latch_exclusive_required"),
    ):
        with module.platform_connection(DSN) as owner:
            owner_connection = cast(_Connection, owner)
            before = len(owner_connection.statements)
            with module.platform_connection(DSN, exclusive=True):
                pytest.fail("exclusive borrow must not yield")
    assert owner_connection is not None
    # No statement, row-factory swap or event context ran for the rejected borrow.
    assert len(owner_connection.statements) == before
    assert owner_connection.row_factory is tuple_row
    # The rejection propagated through the owner: rollback, close, discard.
    assert owner_connection.rollbacks == 1 and owner_connection.closed
    assert owner_connection not in _pooled()


def test_borrowed_calls_under_shared_and_exclusive_owners(driver: _Driver) -> None:
    with module.platform_shared_latch():
        with module.platform_connection(DSN) as owner:
            with module.platform_connection(DSN) as borrowed:
                assert borrowed is owner
    with module.platform_connection(DSN, exclusive=True) as owner:
        with module.platform_connection(DSN, exclusive=True) as borrowed:
            assert borrowed is owner
        with module.platform_connection(DSN) as plain:
            assert plain is owner


def test_failed_transaction_closes_and_next_transaction_reconnects(
    driver: _Driver,
) -> None:
    with (
        pytest.raises(ValueError, match="synthetic"),
        module.platform_connection(DSN),
    ):
        raise ValueError("synthetic body failure")
    failed = driver.connections[0]
    assert failed.rollbacks == 1 and failed.closed and failed not in _pooled()
    with module.platform_connection(DSN) as connection:
        assert connection is cast(psycopg.Connection[Any], driver.connections[1])
    assert len(driver.connections) == 2


def test_non_idle_connection_after_commit_is_discarded(driver: _Driver) -> None:
    driver.on_connect = lambda connection: setattr(
        connection, "status_after_commit", TransactionStatus.INTRANS
    )
    with module.platform_connection(DSN):
        pass
    first = driver.connections[0]
    assert first.commits == 1 and first.closed and first not in _pooled()
    driver.on_connect = None
    with module.platform_connection(DSN) as connection:
        assert connection is cast(psycopg.Connection[Any], driver.connections[1])
    assert len(driver.connections) == 2


def test_aged_idle_connection_is_discarded(
    driver: _Driver, monkeypatch: pytest.MonkeyPatch
) -> None:
    with module.platform_connection(DSN):
        pass
    first = driver.connections[0]
    assert first in _pooled()
    real_monotonic = time.monotonic
    monkeypatch.setattr(time, "monotonic", lambda: real_monotonic() + 301)
    with module.platform_connection(DSN) as connection:
        assert connection is cast(psycopg.Connection[Any], driver.connections[1])
    assert first.closed and len(driver.connections) == 2


def test_idle_pool_is_capped_and_extras_close(driver: _Driver) -> None:
    barrier = threading.Barrier(9)
    connections: list[_Connection] = []
    guard = threading.Lock()

    def worker() -> None:
        with module.platform_connection(DSN) as connection:
            barrier.wait(timeout=10)
            with guard:
                connections.append(cast(_Connection, connection))

    threads = [threading.Thread(target=worker) for _ in range(9)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    assert all(not thread.is_alive() for thread in threads)
    assert len({id(connection) for connection in connections}) == 9
    assert len(driver.connections) == 9
    pooled = _pooled()
    assert len(pooled) == module._POOL_MAX_IDLE == 8
    assert sum(1 for connection in driver.connections if connection.closed) == 1


def test_concurrent_transactions_check_out_distinct_connections(
    driver: _Driver,
) -> None:
    barrier = threading.Barrier(2)
    observed: list[_Connection] = []
    guard = threading.Lock()

    def worker() -> None:
        with module.platform_connection(DSN) as connection:
            barrier.wait(timeout=10)
            with guard:
                observed.append(cast(_Connection, connection))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    assert len(observed) == 2 and observed[0] is not observed[1]
    assert len(driver.connections) == 2


def test_commit_failure_maps_last_administrator_and_discards(driver: _Driver) -> None:
    class LastAdminViolation(psycopg.DatabaseError):
        sqlstate = "P1002"

    failure = LastAdminViolation("synthetic deferred failure")

    def fail_commit(connection: _Connection) -> None:
        connection.commit_error = failure

    driver.on_connect = fail_commit
    with (
        pytest.raises(LastAdministratorError) as raised,
        module.platform_connection(DSN),
    ):
        pass
    assert raised.value.__cause__ is failure
    first = driver.connections[0]
    assert first.commits == 1 and first.rollbacks == 1 and first.closed
    assert first not in _pooled()
    driver.on_connect = None
    with module.platform_connection(DSN) as connection:
        assert connection is cast(psycopg.Connection[Any], driver.connections[1])
    assert len(driver.connections) == 2


def test_reused_connection_preamble_operational_error_retries_once(
    driver: _Driver,
) -> None:
    with module.platform_connection(DSN):
        pass
    stale = driver.connections[0]
    assert stale in _pooled()
    stale.fail_at = "latch"
    stale.setup_error = psycopg.OperationalError("synthetic dead socket")
    with module.platform_connection(DSN) as connection:
        assert connection is cast(psycopg.Connection[Any], driver.connections[1])
        assert connection is not cast(psycopg.Connection[Any], stale)
    assert len(driver.connections) == 2
    assert stale.closed and stale.rollbacks == 0 and stale not in _pooled()
    # The replacement committed and returned idle; no third connection was opened.
    assert driver.connections[1] in _pooled()


def test_fresh_connection_preamble_operational_error_never_retries(
    driver: _Driver,
) -> None:
    def fail_catalog(connection: _Connection) -> None:
        connection.fail_at = "catalog"
        connection.setup_error = psycopg.OperationalError("synthetic refused")

    driver.on_connect = fail_catalog
    with (
        pytest.raises(psycopg.OperationalError, match="synthetic refused"),
        module.platform_connection(DSN),
    ):
        pytest.fail("preamble failure must not yield")
    assert len(driver.connections) == 1
    assert driver.connections[0].closed and driver.connections[0] not in _pooled()


def test_borrowed_exclusive_under_exclusive_owner_is_allowed(driver: _Driver) -> None:
    with module.platform_connection(DSN, exclusive=True) as owner:
        with module.platform_connection(DSN, exclusive=True) as borrowed:
            assert borrowed is owner


class _LatchAccess:
    """Minimal AccessApplication stand-in: the real platform_connection owns the latch."""

    @contextmanager
    def authenticated(self, _token: str) -> Iterator[Subject]:
        with module.platform_connection(DSN):
            yield SUBJECT

    def require(self, _operation: Operation) -> AuthorizationDecision:
        return AuthorizationDecision(
            subject_id=SUBJECT.id,
            subject_type=SUBJECT.kind,
            action="unknown",
            resource_type="unknown",
            resource_id=None,
            decision=DecisionEffect.ALLOW,
            decision_code="allow",
            reason="synthetic",
            policy_version=0,
            trace_id="synthetic",
            timestamp=datetime.now(UTC),
        )


async def _request(app: ASGIApp, method: str, path: str) -> int:
    incoming: list[Message] = [
        {"type": "http.request", "body": b"{}", "more_body": False}
    ]
    outgoing: list[Message] = []

    async def receive() -> Message:
        return incoming.pop(0) if incoming else {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        outgoing.append(message)

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"host", b"test"),
            (b"content-type", b"application/json"),
            (b"authorization", b"Bearer admin-token"),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }
    await app(scope, receive, send)
    start = next(item for item in outgoing if item["type"] == "http.response.start")
    return cast(int, start["status"])


def test_http_safe_methods_share_latch_and_other_requests_stay_exclusive(
    driver: _Driver,
) -> None:
    observed: list[str | None] = []
    app = FastAPI()

    @app.get("/v1/access/session")
    def session() -> dict[str, str]:
        observed.append(module._latch_mode.get())
        return {"ok": "true"}

    @app.head("/v1/access/session")
    def session_head() -> dict[str, str]:
        observed.append(module._latch_mode.get())
        return {"ok": "true"}

    @app.post("/v1/access/decisions")
    def decisions() -> dict[str, str]:
        observed.append(module._latch_mode.get())
        return {"ok": "true"}

    @app.get("/ping")
    def ping() -> dict[str, str]:
        observed.append(module._latch_mode.get())
        return {"ok": "true"}

    middleware = AccessMiddleware(app, cast(AccessApplication, _LatchAccess()))

    async def scenario() -> list[int]:
        statuses = []
        for method, path in (
            ("GET", "/v1/access/session"),
            ("POST", "/v1/access/decisions"),
            ("HEAD", "/v1/access/session"),
            ("GET", "/ping"),
        ):
            statuses.append(await _request(middleware, method, path))
        return statuses

    assert asyncio.run(scenario()) == [200, 200, 200, 200]
    # Sync endpoints run in the worker threadpool and observe the request latch mode.
    assert observed == ["share", "exclusive", "share", "exclusive"]
    connection = driver.connections[0]
    latch_clauses = [
        "FOR SHARE" if "FOR SHARE" in query else "FOR UPDATE"
        for query in _latch_statements(connection)
    ]
    assert latch_clauses == ["FOR SHARE", "FOR UPDATE", "FOR SHARE"]
    # All protected requests reused the single pooled connection.
    assert len(driver.connections) == 1


def _event_context_sets(connection: _Connection) -> int:
    return sum(
        1 for query, _params in connection.statements if "abp.event_actor_id" in query
    )


def test_owner_sets_event_context_once(driver: _Driver) -> None:
    actor, trace = uuid4(), uuid4()
    with event_context(actor_id=actor, actor_kind="human", trace_id=trace):
        with module.platform_connection(DSN) as owner:
            connection = cast(_Connection, owner)
            assert _event_context_sets(connection) == 1
            params = [
                params
                for query, params in connection.statements
                if "abp.event_actor_id" in query
            ]
            assert params == [(str(actor), "human", str(trace))]


def test_matching_event_context_borrow_skips_set_config(driver: _Driver) -> None:
    actor, trace = uuid4(), uuid4()
    with event_context(actor_id=actor, actor_kind="human", trace_id=trace):
        with module.platform_connection(DSN) as owner:
            connection = cast(_Connection, owner)
            with module.platform_connection(DSN, row_factory=dict_row) as borrowed:
                assert borrowed is owner
            assert _event_context_sets(connection) == 1


def test_divergent_event_context_borrow_executes_and_stays_dirty(
    driver: _Driver,
) -> None:
    first, second, trace = uuid4(), uuid4(), uuid4()
    with event_context(actor_id=first, actor_kind="human", trace_id=trace):
        with module.platform_connection(DSN) as owner:
            connection = cast(_Connection, owner)
            assert _event_context_sets(connection) == 1
            with event_context(actor_id=second, actor_kind="service", trace_id=trace):
                with module.platform_connection(DSN):
                    pass
            assert _event_context_sets(connection) == 2
            with module.platform_connection(DSN):
                pass
            assert _event_context_sets(connection) == 3
            with event_context(actor_id=second, actor_kind="service", trace_id=trace):
                with module.platform_connection(DSN):
                    pass
            assert _event_context_sets(connection) == 4


def test_empty_event_context_borrow_skips_set_config(driver: _Driver) -> None:
    with module.platform_connection(DSN) as owner:
        connection = cast(_Connection, owner)
        params = [
            params
            for query, params in connection.statements
            if "abp.event_actor_id" in query
        ]
        assert params == [("", "", "")]
        with module.platform_connection(DSN):
            pass
        assert _event_context_sets(connection) == 1


def test_new_owner_transaction_resets_event_context_state(driver: _Driver) -> None:
    trace = uuid4()
    with event_context(actor_id=uuid4(), actor_kind="human", trace_id=trace):
        with module.platform_connection(DSN) as owner:
            connection = cast(_Connection, owner)
            with module.platform_connection(DSN):
                pass
            assert _event_context_sets(connection) == 1
    assert driver.connections[0] in _pooled()
    with event_context(actor_id=uuid4(), actor_kind="service", trace_id=trace):
        with module.platform_connection(DSN) as owner:
            assert owner is cast(psycopg.Connection[Any], driver.connections[0])
            assert _event_context_sets(driver.connections[0]) == 2
            with module.platform_connection(DSN):
                pass
            assert _event_context_sets(driver.connections[0]) == 2


def test_business_policy_impact_read_uses_shared_latch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    statements: list[str] = []

    class _Row:
        def execute(self, query: str, _params: object = None) -> _Row:
            statements.append(query)
            return self

        def fetchone(self) -> tuple[str]:
            return ("singleton",)

        @contextmanager
        def transaction(self) -> Iterator[_Row]:
            yield self

    @contextmanager
    def fake_connection(
        dsn: str, **_kwargs: object
    ) -> Iterator[psycopg.Connection[Any]]:
        assert dsn == DSN
        yield cast(psycopg.Connection[Any], _Row())

    class _NoHead:
        def head(self, _business_id: UUID, _policy_id: UUID) -> None:
            return None

    monkeypatch.setattr(impact_module, "platform_connection", fake_connection)
    monkeypatch.setattr(
        impact_module, "PostgresBusinessPolicyRepository", lambda _dsn: _NoHead()
    )
    assert (
        PostgresBusinessPolicyImpact(DSN).for_version(uuid4(), uuid4(), uuid4()) is None
    )
    assert statements == ["SELECT singleton FROM platform_access.state FOR SHARE"]
