"""Read-only MySQL catalog reads for dataset structure, same contract as `postgres_catalog.py`.

`schema` of a relation is the database the binding names. Structure comes from
`information_schema`; statistics come from one bounded sampling query (the first rows of the table,
never a full scan) and values are returned only for low-cardinality columns that are neither
withheld by the caller nor sensitive by name."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

import pymysql  # type: ignore[import-untyped]

from agent_platform_api.capability.errors import CapabilityConflict

from .configuration import MysqlBinding
from .credentials import CredentialPort
from .db_errors import mysql_code
from .mysql_conn import Connector, open_mysql, quote, read_only_session

MAX_RELATIONS = 500
MAX_COLUMNS = 300
MAX_STAT_COLUMNS = 100
SAMPLE_ROWS = 10000
MAX_COMMON_VALUES = 20
MAX_VALUE_CHARS = 50
MAX_COMMENT_CHARS = 500
KINDS = {"BASE TABLE": "table", "VIEW": "view", "SYSTEM VIEW": "view"}
TEXTUAL = ("char", "varchar", "tinytext", "text", "mediumtext", "longtext", "enum", "set")
_ENUM_VALUE = re.compile(r"'((?:[^']|'')*)'")


def parse_enum(column_type: str) -> list[str]:
    """Values of `enum('a','b')` / `set(...)` (a doubled quote stands for one)."""
    if not column_type.lower().startswith(("enum(", "set(")):
        return []
    return [m.replace("''", "'")[:MAX_VALUE_CHARS] for m in _ENUM_VALUE.findall(column_type)][:100]


def _sensitive_by_name(name: str, comment: str) -> bool:
    from agent_platform_api.datasets.suggest import classification_of

    return classification_of(name, comment) is not None


class MysqlCatalogReader:
    dialect = "mysql"

    def __init__(
        self,
        binding: MysqlBinding,
        credentials: CredentialPort,
        connect: Connector | None = None,
    ) -> None:
        self.binding, self.credentials = binding, credentials
        self._connect = connect

    def _session(self, timeout_ms: int = 5000) -> Any:
        connection = open_mysql(
            self.binding,
            self.credentials,
            read_timeout=max(5, timeout_ms // 1000 + 2),
            connector=self._connect,
        )
        try:
            read_only_session(connection, timeout_ms)
        except (pymysql.Error, OSError) as error:
            connection.close()
            raise CapabilityConflict(mysql_code(error, "catalog_unavailable")) from None
        return connection

    def _check_schema(self, schema: str) -> None:
        if schema != self.binding.database:
            raise CapabilityConflict("relation_not_found")

    def list_relations(self) -> list[dict[str, Any]]:
        try:
            connection = self._session()
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT table_schema, table_name, table_type, table_comment, table_rows"
                        " FROM information_schema.tables WHERE table_schema = %s"
                        " ORDER BY table_name LIMIT %s",
                        (self.binding.database, MAX_RELATIONS + 1),
                    )
                    rows = cursor.fetchall()
            finally:
                connection.close()
        except CapabilityConflict:
            raise
        except (pymysql.Error, OSError) as error:
            raise CapabilityConflict(mysql_code(error, "catalog_unavailable")) from None
        if len(rows) > MAX_RELATIONS:
            raise CapabilityConflict("catalog_too_large")
        return [
            {
                "schema": row[0],
                "name": row[1],
                "kind": KINDS.get(str(row[2]), "table"),
                "comment": ("" if row[3] == "VIEW" else row[3] or "")[:MAX_COMMENT_CHARS],
                "estimated_rows": max(-1, int(row[4])) if row[4] is not None else -1,
            }
            for row in rows
        ]

    def read_structure(
        self, schema: str, relation: str, withheld_columns: Sequence[str] = ()
    ) -> dict[str, Any]:
        self._check_schema(schema)
        try:
            connection = self._session()
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT table_type, table_comment, table_rows"
                        " FROM information_schema.tables"
                        " WHERE table_schema = %s AND table_name = %s",
                        (schema, relation),
                    )
                    found = cursor.fetchone()
                    if found is None:
                        raise CapabilityConflict("relation_not_found")
                    try:
                        cursor.execute(f"SELECT * FROM {quote(relation)} LIMIT 0")  # noqa: S608
                    except pymysql.Error as error:
                        raise CapabilityConflict(mysql_code(error, "catalog_unavailable")) from None
                    cursor.execute(
                        "SELECT column_name, column_type, is_nullable, column_comment, column_key"
                        " FROM information_schema.columns"
                        " WHERE table_schema = %s AND table_name = %s"
                        " ORDER BY ordinal_position LIMIT %s",
                        (schema, relation, MAX_COLUMNS + 1),
                    )
                    columns = cursor.fetchall()
                    if len(columns) > MAX_COLUMNS:
                        raise CapabilityConflict("relation_too_wide")
                    stats = self._stats(cursor, relation, columns, set(withheld_columns))
            finally:
                connection.close()
        except CapabilityConflict:
            raise
        except (pymysql.Error, OSError) as error:
            raise CapabilityConflict(mysql_code(error, "catalog_unavailable")) from None
        kind, comment, estimated = found
        keys = [row[0] for row in columns if row[4] == "PRI"]
        return {
            "dialect": "mysql",
            "schema": schema,
            "relation": relation,
            "kind": KINDS.get(str(kind), "table"),
            "comment": (comment or "")[:MAX_COMMENT_CHARS],
            "estimated_rows": max(-1, int(estimated)) if estimated is not None else -1,
            "primary_key": keys,
            "columns": [
                {
                    "name": row[0],
                    "type": row[1],
                    "not_null": row[2] == "NO",
                    "comment": (row[3] or "")[:MAX_COMMENT_CHARS],
                    **({"enum_values": parse_enum(row[1])} if parse_enum(row[1]) else {}),
                    **({"stats": stats[row[0]]} if row[0] in stats else {}),
                }
                for row in columns
            ],
        }

    @staticmethod
    def _stats(
        cursor: Any, relation: str, columns: Sequence[Sequence[Any]], withheld: set[str]
    ) -> dict[str, dict[str, Any]]:
        """Null fraction and distinct count of a bounded sample; values only for low-cardinality
        text columns that are not withheld and not sensitive by name."""
        wanted = [
            c
            for c in columns
            if c[0] not in withheld
            and not str(c[1]).lower().startswith(("blob", "json", "geometry"))
        ][:MAX_STAT_COLUMNS]
        if not wanted:
            return {}
        parts = ", ".join(f"COUNT({quote(c[0])}), COUNT(DISTINCT {quote(c[0])})" for c in wanted)
        cursor.execute(
            f"SELECT COUNT(*), {parts} FROM (SELECT * FROM {quote(relation)} LIMIT {SAMPLE_ROWS}) s"  # noqa: S608
        )
        row = cursor.fetchone()
        total = int(row[0]) if row else 0
        found: dict[str, dict[str, Any]] = {}
        for index, column in enumerate(wanted):
            present, distinct = int(row[1 + 2 * index]), float(row[2 + 2 * index])
            entry: dict[str, Any] = {
                "null_fraction": round(1 - present / total, 4) if total else None,
                "distinct": distinct,
                "common_values": [],
            }
            textual = str(column[1]).lower().startswith(TEXTUAL)
            if (
                textual
                and 0 < distinct <= MAX_COMMON_VALUES
                and not _sensitive_by_name(column[0], column[3] or "")
            ):
                cursor.execute(
                    f"SELECT v FROM (SELECT {quote(column[0])} AS v FROM {quote(relation)}"  # noqa: S608
                    f" LIMIT {SAMPLE_ROWS}) s WHERE v IS NOT NULL GROUP BY v"
                    " ORDER BY COUNT(*) DESC, v LIMIT %s",
                    (MAX_COMMON_VALUES,),
                )
                entry["common_values"] = [str(v)[:MAX_VALUE_CHARS] for (v,) in cursor.fetchall()]
            found[column[0]] = entry
        return found
