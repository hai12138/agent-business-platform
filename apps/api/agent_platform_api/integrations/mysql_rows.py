"""Business-row reads for dataset sync from MySQL, same contract as `postgres_rows.py`:
declared columns only, read-only transaction, keyset pages or a streaming cursor. Identifiers are
validated and quoted; values are parameters only."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

import pymysql  # type: ignore[import-untyped]
from pymysql.cursors import SSCursor  # type: ignore[import-untyped]

from agent_platform_api.capability.errors import CapabilityConflict

from .db_errors import mysql_code
from .mysql_catalog import MysqlCatalogReader
from .mysql_conn import quote

BATCH_ROWS = 5000
STATEMENT_TIMEOUT_MS = 30000
Row = tuple[Any, ...]


class MysqlRowReader(MysqlCatalogReader):
    @staticmethod
    def _columns(columns: Sequence[str]) -> str:
        return ", ".join(quote(c) for c in columns)

    def _fail(self, error: BaseException) -> CapabilityConflict:
        return CapabilityConflict(mysql_code(error, "source_read_failed"))

    def read_incremental(
        self,
        schema: str,
        relation: str,
        columns: Sequence[str],
        cursor_field: str,
        key_columns: Sequence[str],
        after: Any = None,
        batch: int = BATCH_ROWS,
    ) -> Iterator[list[Row]]:
        self._check_schema(schema)
        order = [cursor_field, *[k for k in key_columns if k != cursor_field]]
        positions = [list(columns).index(c) for c in order]
        ordering = ", ".join(quote(c) for c in order)
        last: tuple[Any, ...] | None = None
        connection = self._session(STATEMENT_TIMEOUT_MS)
        try:
            with connection.cursor() as cursor:
                while True:
                    if last is not None:
                        where = f" WHERE ({ordering}) > ({', '.join(['%s'] * len(order))})"
                        params: tuple[Any, ...] = (*last, batch)
                    elif after is not None:
                        where, params = f" WHERE {quote(cursor_field)} > %s", (after, batch)
                    else:
                        where, params = "", (batch,)
                    cursor.execute(
                        f"SELECT {self._columns(columns)} FROM {quote(relation)}{where}"  # noqa: S608
                        f" ORDER BY {ordering} LIMIT %s",
                        params,
                    )
                    rows = [tuple(r) for r in cursor.fetchall()]
                    if not rows:
                        return
                    yield rows
                    last = tuple(rows[-1][i] for i in positions)
                    if len(rows) < batch:
                        return
        except (pymysql.Error, OSError) as error:
            raise self._fail(error) from None
        finally:
            connection.close()

    def read_full(
        self, schema: str, relation: str, columns: Sequence[str], batch: int = BATCH_ROWS
    ) -> Iterator[list[Row]]:
        self._check_schema(schema)
        connection = self._session(STATEMENT_TIMEOUT_MS)
        try:
            with connection.cursor(SSCursor) as cursor:
                cursor.execute(f"SELECT {self._columns(columns)} FROM {quote(relation)}")  # noqa: S608
                while True:
                    rows = [tuple(r) for r in cursor.fetchmany(batch)]
                    if not rows:
                        return
                    yield rows
        except (pymysql.Error, OSError) as error:
            raise self._fail(error) from None
        finally:
            connection.close()

    def read_keys(
        self, schema: str, relation: str, key_columns: Sequence[str], batch: int = BATCH_ROWS
    ) -> Iterator[list[Row]]:
        return self.read_full(schema, relation, key_columns, batch)

    def read_filtered(
        self,
        schema: str,
        relation: str,
        columns: Sequence[str],
        predicates: Sequence[tuple[str, Sequence[Any]]],
        max_rows: int,
        timeout_ms: int | None = None,
        time_range: tuple[str, Any, Any] | None = None,
    ) -> list[Row]:
        self._check_schema(schema)
        conditions: list[str] = []
        params: list[Any] = []
        for column, values in predicates:
            values = list(values)
            conditions.append(
                f"{quote(column)} IN ({', '.join(['%s'] * len(values))})" if values else "1 = 0"
            )
            params.extend(values)
        if time_range is not None:
            column, start, end = time_range
            if start is not None:
                conditions.append(f"{quote(column)} >= %s")
                params.append(start)
            if end is not None:
                conditions.append(f"{quote(column)} < %s")
                params.append(end)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        params.append(max_rows + 1)
        try:
            connection = self._session(timeout_ms or STATEMENT_TIMEOUT_MS)
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        f"SELECT {self._columns(columns)} FROM {quote(relation)}{where} LIMIT %s",  # noqa: S608
                        params,
                    )
                    return [tuple(r) for r in cursor.fetchall()]
            finally:
                connection.close()
        except CapabilityConflict:
            raise
        except (pymysql.Error, OSError) as error:
            raise self._fail(error) from None

    def key_is_unique(self, schema: str, relation: str, key_columns: Sequence[str]) -> bool:
        self._check_schema(schema)
        keys = self._columns(key_columns)
        try:
            connection = self._session(15000)
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        f"SELECT 1 FROM {quote(relation)} GROUP BY {keys}"  # noqa: S608
                        " HAVING COUNT(*) > 1 LIMIT 1"
                    )
                    return cursor.fetchone() is None
            finally:
                connection.close()
        except CapabilityConflict:
            raise
        except (pymysql.Error, OSError) as error:
            raise self._fail(error) from None

    def run_select(
        self, statement: str, max_rows: int, timeout_ms: int = 15000
    ) -> tuple[list[str], list[Row]]:
        """A platform-built, already scoped SELECT on the source (read-only, bounded)."""
        try:
            connection = self._session(timeout_ms)
            try:
                with connection.cursor() as cursor:
                    cursor.execute(statement)
                    columns = [d[0] for d in cursor.description or ()]
                    return columns, [tuple(r) for r in cursor.fetchmany(max_rows + 1)]
            finally:
                connection.close()
        except CapabilityConflict:
            raise
        except (pymysql.Error, OSError) as error:
            raise self._fail(error) from None

    def source_columns(self, schema: str, relation: str) -> dict[str, str]:
        structure = self.read_structure(schema, relation)
        return {column["name"]: column["type"] for column in structure["columns"]}
