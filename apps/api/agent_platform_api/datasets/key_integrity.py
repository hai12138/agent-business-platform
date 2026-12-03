"""Uniqueness of declared keys in stored dataset tables (identifier-safe SQL)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import psycopg
from psycopg import sql


def duplicate_keys(
    connection: psycopg.Connection[Any],
    schema: str,
    table: str,
    key_columns: Sequence[str],
    limit: int = 20,
) -> int:
    """Number of key values that occur more than once (counted up to `limit`)."""
    if not key_columns:
        return 0
    columns = sql.SQL(", ").join(sql.Identifier(c) for c in key_columns)
    statement = sql.SQL(
        "SELECT count(*) FROM (SELECT 1 FROM {} GROUP BY {} HAVING count(*) > 1 LIMIT %s) d"
    ).format(sql.Identifier(schema, table), columns)
    row = connection.execute(statement, (max(1, limit),)).fetchone()
    return int(row[0]) if row else 0
