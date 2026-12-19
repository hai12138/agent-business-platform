"""What dataset structure reads, sync and live queries need from a database source reader.

PostgreSQL and MySQL readers both satisfy these protocols, so callers never name a driver."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any, Protocol

Row = tuple[Any, ...]


class CatalogReaderPort(Protocol):
    def list_relations(self) -> list[dict[str, Any]]: ...

    def read_structure(
        self, schema: str, relation: str, withheld_columns: Sequence[str] = ()
    ) -> dict[str, Any]: ...


class RowReaderPort(CatalogReaderPort, Protocol):
    def read_incremental(
        self,
        schema: str,
        relation: str,
        columns: Sequence[str],
        cursor_field: str,
        key_columns: Sequence[str],
        after: Any = None,
        batch: int = 5000,
    ) -> Iterator[list[Row]]: ...

    def read_full(
        self, schema: str, relation: str, columns: Sequence[str], batch: int = 5000
    ) -> Iterator[list[Row]]: ...

    def read_keys(
        self, schema: str, relation: str, key_columns: Sequence[str], batch: int = 5000
    ) -> Iterator[list[Row]]: ...

    def read_filtered(
        self,
        schema: str,
        relation: str,
        columns: Sequence[str],
        predicates: Sequence[tuple[str, Sequence[Any]]],
        max_rows: int,
        timeout_ms: int | None = None,
        time_range: tuple[str, Any, Any] | None = None,
    ) -> list[Row]: ...

    def key_is_unique(self, schema: str, relation: str, key_columns: Sequence[str]) -> bool: ...

    def run_select(
        self, statement: str, max_rows: int, timeout_ms: int = 15000
    ) -> tuple[list[str], list[Row]]: ...

    def source_columns(self, schema: str, relation: str) -> dict[str, str]: ...
