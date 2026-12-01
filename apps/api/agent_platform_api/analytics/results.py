"""Short-lived query results, readable only by the caller who ran the query."""

from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass, field
from threading import Lock
from typing import Any
from uuid import UUID, uuid4

from .execution import QueryResult


@dataclass
class StoredResult:
    result_id: UUID
    owner_id: UUID
    business_id: UUID
    result: QueryResult
    created: float = field(default_factory=time.monotonic)
    chart: dict[str, Any] | None = None


class ResultStore:
    def __init__(self, capacity: int = 200, ttl_seconds: float = 3600.0) -> None:
        self._items: OrderedDict[UUID, StoredResult] = OrderedDict()
        self._capacity, self._ttl, self._lock = capacity, ttl_seconds, Lock()

    def put(self, owner_id: UUID, business_id: UUID, result: QueryResult) -> StoredResult:
        stored = StoredResult(uuid4(), owner_id, business_id, result)
        with self._lock:
            self._items[stored.result_id] = stored
            while len(self._items) > self._capacity:
                self._items.popitem(last=False)
        return stored

    def get(self, result_id: UUID, owner_id: UUID) -> StoredResult | None:
        with self._lock:
            stored = self._items.get(result_id)
            if stored is None or stored.owner_id != owner_id:
                return None
            if time.monotonic() - stored.created > self._ttl:
                del self._items[result_id]
                return None
            self._items.move_to_end(result_id)
            return stored
