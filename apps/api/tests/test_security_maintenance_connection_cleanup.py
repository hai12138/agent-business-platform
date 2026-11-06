"""Connection ownership regressions over the actual platform boundary and driver exit.

Only connect/cursor I/O is synthetic. The installed psycopg Connection.__exit__ runs
unchanged, so deferred commit and rollback behavior is not reimplemented by the test.
Run with the separately reviewed connection-cleanup patch actually applied. This does
not replace the dedicated PostgreSQL deferred-constraint and session cleanup tests.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace, TracebackType
from typing import Any, cast
from uuid import UUID

import psycopg
import pytest
from psycopg.pq import TransactionStatus
from psycopg.rows import RowFactory, dict_row, tuple_row

from agent_platform_api.authorization.errors import LastAdministratorError
from agent_platform_api.events.context import current_event_context, event_context
from agent_platform_api.persistence import connection as module

DSN = "postgresql://synthetic.invalid/connection-boundary"


class LastAdminViolation(psycopg.DatabaseError):
    sqlstate = "P1002"


class CursorBoundary:
    def __init__(self, driver: "DriverBoundary") -> None:
        self.driver = driver

    def execute(self, query: str, params: object = None) -> "CursorBoundary":
        self.driver.statements.append((query, params))
        stage = "catalog" if "to_regclass" in query else "latch"
        if self.driver.fail_at == stage:
            raise self.driver.setup_error
        return self

    def fetchone(self) -> tuple[str]:
        return ("platform_access.state",)


class DriverBoundary:
    def __init__(self) -> None:
        self.row_factory: RowFactory[Any] = tuple_row
        self.closed = False
        self.connects = self.enters = self.exits = self.commits = self.rollbacks = 0
        self.closes = 0
        self.commit_error: Exception | None = None
        self.rollback_error: Exception | None = None
        self.fail_at: str | None = None
        self.setup_error = RuntimeError("synthetic setup failure")
        self.statements: list[tuple[str, object]] = []
        self.info = SimpleNamespace(transaction_status=TransactionStatus.IDLE)
        self.transaction_active_at_exit: list[object] = []
        self.transaction_active_at_close: list[object] = []

    def connect(self, dsn: str, *, row_factory: RowFactory[Any]) -> psycopg.Connection[Any]:
        assert dsn == DSN
        self.connects += 1
        self.row_factory = row_factory
        return cast(psycopg.Connection[Any], self)

    def __enter__(self) -> "DriverBoundary":
        self.enters += 1
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.exits += 1
        self.transaction_active_at_exit.append(module._active.get())
        psycopg.Connection.__exit__(cast(psycopg.Connection[Any], self), kind, error, traceback)

    @contextmanager
    def cursor(self, *, row_factory: RowFactory[Any]) -> Iterator[CursorBoundary]:
        assert row_factory is tuple_row
        yield CursorBoundary(self)

    def execute(self, query: str, params: object) -> None:
        self.statements.append((query, params))
        if self.fail_at == "event":
            raise self.setup_error

    def commit(self) -> None:
        self.commits += 1
        if self.commit_error is not None:
            raise self.commit_error

    def rollback(self) -> None:
        self.rollbacks += 1
        if self.rollback_error is not None:
            raise self.rollback_error

    def close(self) -> None:
        self.transaction_active_at_close.append(module._active.get())
        self.closes += 1
        self.closed = True


@pytest.fixture
def driver(monkeypatch: pytest.MonkeyPatch) -> DriverBoundary:
    module._reset_platform_connection_pool()
    assert module._active.get() is None
    boundary = DriverBoundary()
    monkeypatch.setattr(psycopg, "connect", boundary.connect)
    return boundary


def assert_released(driver: DriverBoundary) -> None:
    assert driver.closed and driver.closes >= 1
    assert driver.transaction_active_at_exit == []
    assert driver.transaction_active_at_close == [None] * driver.closes
    assert module._active.get() is None
    module.require_standalone_dispatch()


def assert_pooled(driver: DriverBoundary) -> None:
    assert not driver.closed and driver.closes == 0
    assert driver.transaction_active_at_exit == []
    assert driver.transaction_active_at_close == []
    assert driver.row_factory is tuple_row
    pooled = [
        connection
        for connections in module._pool_idle.values()
        for connection, _born in connections
    ]
    assert any(
        connection is cast(psycopg.Connection[Any], driver)
        for connection in pooled
    )
    assert module._active.get() is None
    module.require_standalone_dispatch()


def test_owned_success_preserves_latch_context_and_returns_after_commit(
    driver: DriverBoundary,
) -> None:
    actor, trace = UUID(int=10), UUID(int=20)
    with event_context(actor_id=actor, actor_kind="human", trace_id=trace):
        original = current_event_context()
        with module.platform_connection(DSN, row_factory=dict_row) as connection:
            assert connection is cast(psycopg.Connection[Any], driver)
            assert module._active.get() == (
                DSN,
                cast(psycopg.Connection[Any], driver),
                "exclusive",
            )
            assert driver.row_factory is dict_row
            assert driver.statements[:2] == [
                ("SELECT to_regclass(%s)", ("platform_access.state",)),
                ("SELECT singleton FROM platform_access.state FOR UPDATE", None),
            ]
            assert driver.statements[2][1] == (str(actor), "human", str(trace))
            assert not driver.closed and driver.commits == 0
        assert current_event_context() is original
    assert current_event_context() is None
    assert (driver.connects, driver.enters, driver.exits) == (1, 0, 0)
    assert (driver.commits, driver.rollbacks) == (1, 0)
    assert_pooled(driver)


@pytest.mark.parametrize("error_type", [RuntimeError, psycopg.DatabaseError, LastAdminViolation])
def test_deferred_commit_failure_closes_and_preserves_error_mapping_and_context(
    driver: DriverBoundary, error_type: type[Exception]
) -> None:
    failure = error_type("synthetic deferred failure")
    driver.commit_error = failure
    expected = LastAdministratorError if error_type is LastAdminViolation else error_type
    with event_context(actor_id=UUID(int=1), actor_kind="human", trace_id=UUID(int=2)):
        original = current_event_context()
        with pytest.raises(expected) as raised, module.platform_connection(DSN):
            assert module._active.get() == (
                DSN,
                cast(psycopg.Connection[Any], driver),
                "exclusive",
            )
        assert current_event_context() is original
    if error_type is LastAdminViolation:
        assert raised.value.__cause__ is failure
        assert str(raised.value) == "last access administrator must be retained"
    else:
        assert raised.value is failure
    assert (driver.commits, driver.rollbacks, driver.closes) == (1, 1, 1)
    assert_released(driver)


@pytest.mark.parametrize("rollback_fails", [False, True])
@pytest.mark.parametrize("body_type", [RuntimeError, LastAdminViolation])
def test_body_failure_keeps_original_error_and_closes_even_when_driver_rollback_fails(
    driver: DriverBoundary, rollback_fails: bool, body_type: type[Exception]
) -> None:
    failure = body_type("synthetic body failure")
    if rollback_fails:
        driver.rollback_error = psycopg.DatabaseError("synthetic rollback failure")
    expected = LastAdministratorError if body_type is LastAdminViolation else body_type
    with pytest.raises(expected) as raised, module.platform_connection(DSN):
        raise failure
    if body_type is LastAdminViolation:
        assert raised.value.__cause__ is failure
    else:
        assert raised.value is failure
    assert (driver.commits, driver.rollbacks) == (0, 1)
    assert_released(driver)


@pytest.mark.parametrize("stage", ["catalog", "latch", "event"])
def test_setup_failure_closes_and_restores_context_before_any_body_executes(
    driver: DriverBoundary, stage: str
) -> None:
    driver.fail_at = stage
    with pytest.raises(RuntimeError) as raised, module.platform_connection(DSN):
        pytest.fail("setup failure must not yield a transaction")
    assert raised.value is driver.setup_error
    assert (driver.commits, driver.rollbacks) == (0, 1)
    assert_released(driver)


@pytest.mark.parametrize("borrow_fails", [False, True])
def test_borrowed_connection_restores_row_factory_without_early_commit_or_close(
    driver: DriverBoundary, borrow_fails: bool
) -> None:
    with module.platform_connection(DSN) as owner:
        try:
            with module.platform_connection(DSN, row_factory=dict_row) as borrowed:
                assert borrowed is owner is cast(psycopg.Connection[Any], driver)
                assert driver.row_factory is dict_row
                assert module._active.get() == (DSN, owner, "exclusive")
                with pytest.raises(RuntimeError, match="standalone"):
                    module.require_standalone_dispatch()
                if borrow_fails:
                    raise ValueError("synthetic borrow failure")
        except ValueError as error:
            assert borrow_fails and str(error) == "synthetic borrow failure"
        assert driver.row_factory is tuple_row
        assert module._active.get() == (DSN, owner, "exclusive")
        assert (driver.connects, driver.enters, driver.exits, driver.closes) == (1, 0, 0, 0)
        assert (driver.commits, driver.rollbacks) == (0, 0)
    assert (driver.commits, driver.rollbacks) == (1, 0)
    assert_pooled(driver)


def test_borrow_setup_failure_restores_factory_and_retains_live_owner(
    driver: DriverBoundary,
) -> None:
    with module.platform_connection(DSN) as owner:
        driver.fail_at = "event"
        # A divergent event context forces the borrow to run set_config again.
        with event_context(actor_id=UUID(int=31), actor_kind="human", trace_id=UUID(int=32)):
            with pytest.raises(RuntimeError) as raised:
                with module.platform_connection(DSN, row_factory=dict_row):
                    pytest.fail("event setup failure cannot yield a borrowed connection")
        assert raised.value is driver.setup_error
        assert driver.row_factory is tuple_row
        assert module._active.get() == (DSN, owner, "exclusive")
        assert not driver.closed and driver.exits == 0
    assert_pooled(driver)


def test_cross_database_borrow_is_rejected_without_altering_owner(driver: DriverBoundary) -> None:
    with module.platform_connection(DSN) as owner:
        with pytest.raises(RuntimeError, match="cross-database"):
            with module.platform_connection(DSN + "-other", row_factory=dict_row):
                pytest.fail("cross-database borrow must not yield")
        assert driver.row_factory is tuple_row
        assert module._active.get() == (DSN, owner, "exclusive")
        assert not driver.closed and driver.connects == 1 and driver.exits == 0
    assert_pooled(driver)


def test_connect_failure_never_installs_transaction_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module._reset_platform_connection_pool()
    failure = psycopg.OperationalError("synthetic connect failure")

    def unavailable(*_args: object, **_kwargs: object) -> None:
        raise failure

    monkeypatch.setattr(psycopg, "connect", unavailable)
    with pytest.raises(psycopg.OperationalError) as raised, module.platform_connection(DSN):
        pytest.fail("failed connect cannot yield a transaction")
    assert raised.value is failure and module._active.get() is None
    module.require_standalone_dispatch()


def test_transaction_after_failed_commit_opens_a_new_owned_connection(
    driver: DriverBoundary, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver.commit_error = LastAdminViolation("synthetic deferred failure")
    with pytest.raises(LastAdministratorError), module.platform_connection(DSN):
        pass
    assert_released(driver)
    replacement = DriverBoundary()
    monkeypatch.setattr(psycopg, "connect", replacement.connect)
    with module.platform_connection(DSN) as connection:
        assert connection is cast(psycopg.Connection[Any], replacement)
        assert module._active.get() == (DSN, connection, "exclusive")
        assert not replacement.closed and replacement.connects == 1
    assert driver.connects == 1 and replacement.commits == 1
    assert_pooled(replacement)
