"""Business-row reads for dataset sync: declared columns only, read-only, keyset or server cursor.

Same connection rules as the catalog reader (credential port, approved-address pinning, read-only
transaction, `search_path=pg_catalog`) with a 30 s statement timeout per batch. Identifiers go
through `sql.Identifier`; values are parameters only."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

import psycopg
from psycopg import sql

from agent_platform_api.capability.errors import CapabilityConflict

from .db_errors import pg_code
from .postgres_catalog import PostgresCatalogReader

BATCH_ROWS = 5000
STATEMENT_TIMEOUT_MS = 30000
Row = tuple[Any, ...]


class PostgresRowReader(PostgresCatalogReader):
    def _rows(self) -> psycopg.Connection[Any]:
        return self._session(STATEMENT_TIMEOUT_MS)

    @staticmethod
    def _columns(columns: Sequence[str]) -> sql.Composable:
        return sql.SQL(", ").join(sql.Identifier(c) for c in columns)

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
        """Keyset pages ordered by (cursor, key...); each batch is one statement."""
        order = [cursor_field, *[k for k in key_columns if k != cursor_field]]
        positions = [list(columns).index(c) for c in order]
        relation_name = sql.Identifier(schema, relation)
        ordering = sql.SQL(", ").join(sql.Identifier(c) for c in order)
        last: tuple[Any, ...] | None = None
        try:
            with self._rows() as connection:
                while True:
                    where: sql.Composable
                    if last is not None:
                        where = sql.SQL(" WHERE ({}) > ({})").format(
                            ordering, sql.SQL(", ").join(sql.Placeholder() for _ in order)
                        )
                        params: tuple[Any, ...] = (*last, batch)
                    elif after is not None:
                        where = sql.SQL(" WHERE {} > %s").format(sql.Identifier(cursor_field))
                        params = (after, batch)
                    else:
                        where, params = sql.SQL(""), (batch,)
                    statement = sql.SQL("SELECT {} FROM {}{} ORDER BY {} LIMIT %s").format(
                        self._columns(columns), relation_name, where, ordering
                    )
                    rows = connection.execute(statement, params).fetchall()
                    if not rows:
                        return
                    yield rows
                    last = tuple(rows[-1][i] for i in positions)
                    if len(rows) < batch:
                        return
        except (psycopg.Error, OSError) as error:
            raise CapabilityConflict(pg_code(error, "source_read_failed")) from None

    def read_full(
        self, schema: str, relation: str, columns: Sequence[str], batch: int = BATCH_ROWS
    ) -> Iterator[list[Row]]:
        """All rows through a named server-side cursor."""
        statement = sql.SQL("SELECT {} FROM {}").format(
            self._columns(columns), sql.Identifier(schema, relation)
        )
        try:
            with self._rows() as connection, connection.cursor(name="dataset_sync") as cursor:  # noqa: E501
                cursor.execute(statement)
                while True:
                    rows = cursor.fetchmany(batch)
                    if not rows:
                        return
                    yield rows
        except (psycopg.Error, OSError) as error:
            raise CapabilityConflict(pg_code(error, "source_read_failed")) from None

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
        """Rows matching `column IN values` predicates and, when given, `start <= column < end`
        (either bound may be None), at most `max_rows + 1`. Values are parameters only."""
        conditions: list[sql.Composable] = [
            sql.SQL("{} = ANY(%s)").format(sql.Identifier(column)) for column, _ in predicates
        ]
        params: list[Any] = [list(values) for _, values in predicates]
        if time_range is not None:
            column, start, end = time_range
            if start is not None:
                conditions.append(sql.SQL("{} >= %s").format(sql.Identifier(column)))
                params.append(start)
            if end is not None:
                conditions.append(sql.SQL("{} < %s").format(sql.Identifier(column)))
                params.append(end)
        where = (
            sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions) if conditions else sql.SQL("")
        )
        statement = sql.SQL("SELECT {} FROM {}{} LIMIT %s").format(
            self._columns(columns), sql.Identifier(schema, relation), where
        )
        params.append(max_rows + 1)
        try:
            with self._session(timeout_ms or STATEMENT_TIMEOUT_MS) as connection:
                return list(connection.execute(statement, params).fetchall())
        except (psycopg.Error, OSError) as error:
            raise CapabilityConflict(pg_code(error, "source_read_failed")) from None

    def key_is_unique(self, schema: str, relation: str, key_columns: Sequence[str]) -> bool:
        """Bounded source-side uniqueness check: stops at the first duplicated key."""
        keys = self._columns(key_columns)
        statement = sql.SQL("SELECT 1 FROM {} GROUP BY {} HAVING count(*) > 1 LIMIT 1").format(
            sql.Identifier(schema, relation), keys
        )
        try:
            with self._session(15000) as connection:
                return connection.execute(statement).fetchone() is None
        except (psycopg.Error, OSError) as error:
            raise CapabilityConflict(pg_code(error, "source_read_failed")) from None

    def run_select(
        self, statement: str, max_rows: int, timeout_ms: int = 15000
    ) -> tuple[list[str], list[Row]]:
        """A platform-built, already scoped SELECT on the source (read-only, bounded)."""
        try:
            with self._session(timeout_ms) as connection:
                cursor = connection.execute(statement)
                columns = [d.name for d in cursor.description or []]
                return columns, list(cursor.fetchmany(max_rows + 1))
        except (psycopg.Error, OSError) as error:
            raise CapabilityConflict(pg_code(error, "source_read_failed")) from None

    def source_columns(self, schema: str, relation: str) -> dict[str, str]:
        structure = self.read_structure(schema, relation)
        return {column["name"]: column["type"] for column in structure["columns"]}


def ensure_declared(columns: Sequence[str], available: dict[str, str]) -> None:
    if any(column not in available for column in columns):
        raise CapabilityConflict("schema_missing_field")
