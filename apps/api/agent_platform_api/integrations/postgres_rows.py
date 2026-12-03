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
        except (psycopg.Error, OSError):
            raise CapabilityConflict("source_read_failed") from None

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
        except (psycopg.Error, OSError):
            raise CapabilityConflict("source_read_failed") from None

    def read_keys(
        self, schema: str, relation: str, key_columns: Sequence[str], batch: int = BATCH_ROWS
    ) -> Iterator[list[Row]]:
        return self.read_full(schema, relation, key_columns, batch)

    def source_columns(self, schema: str, relation: str) -> dict[str, str]:
        structure = self.read_structure(schema, relation)
        return {column["name"]: column["type"] for column in structure["columns"]}


def ensure_declared(columns: Sequence[str], available: dict[str, str]) -> None:
    if any(column not in available for column in columns):
        raise CapabilityConflict("schema_missing_field")
