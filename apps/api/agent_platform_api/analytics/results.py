"""Short-lived query results, readable only by the caller who ran the query."""

from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass, field
from threading import Lock
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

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


class DatabaseResultStore(ResultStore):
    """Results shared between the API and the agent worker processes through the analytics store.

    Written with the writer account, read through the reader's view; owner-bound like the memory
    store and short-lived (older rows are removed on write)."""

    def __init__(self, writer_dsn: str, reader_dsn: str, ttl_seconds: float = 3600.0) -> None:
        super().__init__(ttl_seconds=ttl_seconds)
        self._writer, self._reader = writer_dsn, reader_dsn

    def put(self, owner_id: UUID, business_id: UUID, result: QueryResult) -> StoredResult:
        stored = StoredResult(uuid4(), owner_id, business_id, result)
        payload = {
            "columns": result.columns,
            "rows": result.rows,
            "caption": result.caption,
            "field_columns": result.field_columns,
        }
        with psycopg.connect(self._writer) as connection:
            connection.execute(
                "DELETE FROM analytics.query_result"
                " WHERE created_at < now() - %s * interval '1 second'",
                (self._ttl,),
            )
            connection.execute(
                "INSERT INTO analytics.query_result (result_id, owner_id, business_id, payload)"
                " VALUES (%s,%s,%s,%s)",
                (stored.result_id, owner_id, business_id, Jsonb(payload)),
            )
        return stored

    def get(self, result_id: UUID, owner_id: UUID) -> StoredResult | None:
        with psycopg.connect(self._reader) as connection:
            row = connection.execute(
                "SELECT business_id, payload FROM analytics_views.query_result"
                " WHERE result_id = %s AND owner_id = %s"
                " AND created_at > now() - %s * interval '1 second'",
                (result_id, owner_id, self._ttl),
            ).fetchone()
        if row is None:
            return None
        payload = row[1]
        result = QueryResult(
            columns=payload["columns"],
            rows=payload["rows"],
            caption=payload["caption"],
            field_columns=payload.get("field_columns", {}),
        )
        return StoredResult(result_id, owner_id, row[0], result)
