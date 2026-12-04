# ruff: noqa: E501
"""Protection of live 问数 queries: platform default limits, one semaphore and one circuit
breaker per data source."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from .engine import QaError

MAX_ROWS_PER_DATASET = 200_000
MAX_QUERY_SECONDS = 30.0
MAX_CONCURRENT_PER_SOURCE = 2
BREAKER_FAILURES = 3
BREAKER_OPEN_SECONDS = 60.0
TOO_LARGE = "数据量过大，请将该数据集改为同步型"


class Deadline:
    """The 30 s budget of one query."""

    def __init__(
        self, seconds: float = MAX_QUERY_SECONDS, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._clock, self._end = clock, clock() + seconds

    def check(self) -> None:
        if self._clock() > self._end:
            raise QaError("live_timeout", TOO_LARGE + "（取数超过 30 秒）")

    def remaining(self) -> float:
        return max(0.0, self._end - self._clock())


class SourceGuard:
    """Semaphore (2 concurrent live queries) and breaker (consecutive failures open it for 1 min)."""

    def __init__(
        self,
        concurrent: int = MAX_CONCURRENT_PER_SOURCE,
        failures: int = BREAKER_FAILURES,
        open_seconds: float = BREAKER_OPEN_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._concurrent, self._failures, self._open, self._clock = (
            concurrent,
            failures,
            open_seconds,
            clock,
        )
        self._lock = threading.Lock()
        self._slots: dict[str, threading.BoundedSemaphore] = {}
        self._failed: dict[str, int] = {}
        self._opened_at: dict[str, float] = {}

    def _slot(self, source: str) -> threading.BoundedSemaphore:
        with self._lock:
            return self._slots.setdefault(source, threading.BoundedSemaphore(self._concurrent))

    def is_open(self, source: str) -> bool:
        with self._lock:
            opened = self._opened_at.get(source)
            if opened is None:
                return False
            if self._clock() - opened >= self._open:
                del self._opened_at[source]
                self._failed[source] = 0
                return False
            return True

    @contextmanager
    def use(self, source: str, wait: float = 5.0) -> Iterator[None]:
        if self.is_open(source):
            raise QaError(
                "source_circuit_open", "数据源连续出错，已暂停实时取数 1 分钟，请稍后再试"
            )
        slot = self._slot(source)
        if not slot.acquire(timeout=wait):
            raise QaError("source_busy", "该数据源正在处理其他实时查询，请稍后再试")
        try:
            yield
        except QaError as error:
            if error.code in ("source_failed", "live_timeout"):
                self._record_failure(source)
            raise
        except Exception:
            self._record_failure(source)
            raise
        else:
            with self._lock:
                self._failed[source] = 0
        finally:
            slot.release()

    def _record_failure(self, source: str) -> None:
        with self._lock:
            self._failed[source] = self._failed.get(source, 0) + 1
            if self._failed[source] >= self._failures:
                self._opened_at[source] = self._clock()
