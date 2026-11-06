"""Opt-in database timeout setup over fake driver I/O; never connects to PostgreSQL."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace, TracebackType
from typing import Any, cast

import psycopg
import pytest
from psycopg.pq import TransactionStatus
from psycopg.rows import RowFactory, dict_row, tuple_row

from agent_platform_api.persistence import connection as module

DSN = "postgresql://synthetic.invalid/dsh-callback?connect_timeout=99"


class Driver:
    def __init__(self) -> None:
        self.clock = 100.0
        self.after_connect: float | None = None
        self.calls: list[dict[str, object]] = []
        self.queries: list[tuple[str, object]] = []
        self.closed = 0
        self.row_factory: RowFactory[Any] = tuple_row
        self.fail_latch = False
        self.info = SimpleNamespace(transaction_status=TransactionStatus.IDLE)

    def connect(self, dsn: str, **kwargs: object) -> psycopg.Connection[Any]:
        assert dsn == DSN
        self.calls.append(kwargs)
        self.row_factory = cast(RowFactory[Any], kwargs["row_factory"])
        if self.after_connect is not None:
            self.clock = self.after_connect
        return cast(psycopg.Connection[Any], self)

    def __enter__(self) -> "Driver":
        return self

    def __exit__(
        self, _kind: type[BaseException] | None, _error: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        pass

    @contextmanager
    def cursor(self, **_kwargs: object) -> Iterator["Driver"]:
        yield self

    def execute(self, sql: str, params: object = None) -> "Driver":
        self.queries.append((sql, params))
        if self.fail_latch and "FOR UPDATE" in sql:
            raise psycopg.errors.LockNotAvailable("synthetic lock timeout")
        return self

    def fetchone(self) -> tuple[str]:
        return ("platform_access.state",)

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass

    def close(self) -> None:
        self.closed += 1


@pytest.fixture
def driver(monkeypatch: pytest.MonkeyPatch) -> Iterator[Driver]:
    module._reset_platform_connection_pool()
    value = Driver()
    assert module._active.get() is None
    assert module._database_deadline.get() is None
    assert module._active_database_limit.get() is None
    monkeypatch.setattr(psycopg, "connect", value.connect)
    monkeypatch.setattr(time, "monotonic", lambda: value.clock)
    yield value
    module._reset_platform_connection_pool()
    assert module._active.get() is None
    assert module._database_deadline.get() is None
    assert module._active_database_limit.get() is None


def timeouts(driver: Driver) -> list[int]:
    result = []
    for sql, params in driver.queries:
        if "statement_timeout" in sql:
            assert "lock_timeout" in sql and sql.count("true") == 2
            assert isinstance(params, tuple) and len(params) == 2 and params[0] == params[1]
            assert isinstance(params[0], str) and params[0].endswith("ms")
            result.append(int(params[0][:-2]))
    return result


def test_default_connection_keeps_existing_behavior(driver: Driver) -> None:
    with module.platform_connection(DSN, row_factory=dict_row) as owner:
        with module.platform_connection(DSN) as borrowed:
            assert owner is borrowed
        assert driver.row_factory is dict_row
    assert driver.calls == [{"row_factory": dict_row}]
    assert timeouts(driver) == []
    assert [query for query, _ in driver.queries[:2]] == [
        "SELECT to_regclass(%s)", "SELECT singleton FROM platform_access.state FOR UPDATE",
    ]
    assert driver.closed == 0


def test_timeout_precedes_security_latch_and_overrides_long_dsn(driver: Driver) -> None:
    with module.platform_database_deadline(100.75), module.platform_connection(DSN):
        pass
    assert driver.calls == [{"row_factory": tuple_row, "connect_timeout": 2}]
    assert "statement_timeout" in driver.queries[0][0]
    latch = next(i for i, (query, _) in enumerate(driver.queries) if "FOR UPDATE" in query)
    assert latch > 0
    assert timeouts(driver) == [750, 750]
    assert driver.closed == 0


def test_large_budget_still_caps_each_statement_at_one_second(driver: Driver) -> None:
    with module.platform_database_deadline(200), module.platform_connection(DSN):
        pass
    assert timeouts(driver) == [1000, 1000]
    assert driver.calls[0]["connect_timeout"] == 2


@pytest.mark.parametrize("expires", [99.0, 100.0, 100.0001])
def test_expired_entry_never_connects_or_queries(driver: Driver, expires: float) -> None:
    with pytest.raises(TimeoutError, match="^platform_database_deadline$"):
        with module.platform_database_deadline(expires), module.platform_connection(DSN):
            pytest.fail("expired scope must not enter")
    assert driver.calls == [] and driver.queries == []


def test_scope_expiring_before_connection_never_connects(driver: Driver) -> None:
    with module.platform_database_deadline(101):
        driver.clock = 102
        with pytest.raises(TimeoutError), module.platform_connection(DSN):
            pytest.fail("expired connection must not enter")
    assert driver.calls == [] and driver.queries == []


def test_connect_finishing_after_deadline_closes_without_queries(driver: Driver) -> None:
    driver.after_connect = 102
    with module.platform_database_deadline(101):
        with pytest.raises(TimeoutError), module.platform_connection(DSN):
            pytest.fail("late connection must not enter")
    assert len(driver.calls) == 1 and driver.queries == [] and driver.closed == 1


def test_nested_borrow_cannot_extend_shorter_transaction_deadline(driver: Driver) -> None:
    with module.platform_database_deadline(110), module.platform_connection(DSN) as owner:
        with module.platform_database_deadline(100.25), module.platform_connection(DSN) as borrowed:
            assert owner is borrowed
        driver.clock = 100.125
        with module.platform_database_deadline(190), module.platform_connection(DSN):
            pass
        driver.clock = 100.5
        count = len(driver.queries)
        with pytest.raises(TimeoutError), module.platform_connection(DSN, row_factory=dict_row):
            pytest.fail("borrow must retain the earlier deadline")
        assert len(driver.queries) == count and driver.row_factory is tuple_row
    assert timeouts(driver) == [1000, 1000, 250, 125]
    assert len(driver.calls) == 1 and driver.closed == 0


def test_deadline_can_be_added_to_existing_default_transaction(driver: Driver) -> None:
    with module.platform_connection(DSN) as owner:
        with module.platform_database_deadline(100.5), module.platform_connection(DSN) as borrowed:
            assert borrowed is owner
        driver.clock = 100.25
        with module.platform_connection(DSN):
            pass
    assert driver.calls == [{"row_factory": tuple_row}]
    assert timeouts(driver) == [500, 250]


def test_lock_timeout_propagates_without_retry_or_lost_cleanup(driver: Driver) -> None:
    driver.fail_latch = True
    with module.platform_database_deadline(101):
        with pytest.raises(psycopg.errors.LockNotAvailable), module.platform_connection(DSN):
            pytest.fail("failed lock must not enter")
    assert len(driver.calls) == 1 and driver.closed == 1
    assert timeouts(driver) == [1000]
    assert sum("FOR UPDATE" in sql for sql, _ in driver.queries) == 1


@pytest.mark.parametrize("expires", [float("nan"), float("inf"), float("-inf"), True])
def test_nonfinite_or_boolean_deadline_is_rejected(driver: Driver, expires: float) -> None:
    with pytest.raises(ValueError, match="^invalid_platform_database_deadline$"):
        with module.platform_database_deadline(expires):
            pytest.fail("invalid scope must not enter")
    assert driver.calls == [] and driver.queries == []
