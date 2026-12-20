"""Analytics-side storage of synced external datasets (writer role).

Schema `ext_<12 hex of source id>` (created by `analytics.create_ext_schema`), table
`d_<12 hex of dataset id>`. Every identifier goes through `sql.Identifier`."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from .domain import DatasetDefinition, DatasetError
from .key_integrity import duplicate_keys

SQL_TYPES = {
    "text": "text", "enum": "text", "integer": "bigint", "decimal": "numeric",
    "boolean": "boolean", "date": "date", "datetime": "timestamptz",
}  # fmt: skip
CATEGORY = {"enum": "text"}
META = ("_synced_at", "_run_id", "_deleted_at")


class StorageBlocked(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class TableInfo:
    schema: str
    table: str
    revision: int
    columns: dict[str, dict[str, Any]]  # source name -> {column, type, active}

    def active(self) -> dict[str, dict[str, Any]]:
        return {k: v for k, v in self.columns.items() if v.get("active", True)}


def schema_name(source_id: UUID) -> str:
    return "ext_" + source_id.hex[:12]


def table_name(dataset_id: UUID) -> str:
    return "d_" + dataset_id.hex[:12]


def column_name(source: str, used: set[str]) -> str:
    base = "c_" + re.sub(r"[^a-z0-9_]", "_", source.lower())
    base = base[:56]
    name, n = base, 1
    while name in used:
        n += 1
        name = f"{base}_{n}"
    used.add(name)
    return name


def sql_type(field_type: str) -> str:
    return SQL_TYPES[field_type]


class ExternalStorage:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _connect(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self._dsn)

    # -- schema and table -------------------------------------------------------------------
    def table(self, dataset_id: UUID) -> TableInfo | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT schema_name, table_name, dataset_revision, columns"
                " FROM analytics.ext_tables WHERE dataset_id = %s",
                (dataset_id,),
            ).fetchone()
        return TableInfo(row[0], row[1], row[2], row[3]) if row else None

    def ensure_table(
        self, source_id: UUID, dataset_id: UUID, revision: int, definition: DatasetDefinition
    ) -> TableInfo:
        existing = self.table(dataset_id)
        if existing is None:
            return self._create(source_id, dataset_id, revision, definition)
        if existing.revision == revision:
            return existing
        return self._evolve(existing, dataset_id, revision, definition)

    def _create(
        self, source_id: UUID, dataset_id: UUID, revision: int, definition: DatasetDefinition
    ) -> TableInfo:
        schema, table = schema_name(source_id), table_name(dataset_id)
        used: set[str] = set(META)
        columns = {
            f.source_name: {
                "column": column_name(f.source_name, used),
                "type": f.type,
                "active": True,
            }
            for f in definition.fields
        }
        with self._connect() as c:
            c.execute("SELECT analytics.create_ext_schema(%s)", (schema,))
            c.execute(self._create_sql(schema, table, columns, definition.primary_key, True))
            c.execute(
                "INSERT INTO analytics.ext_tables"
                " (dataset_id, schema_name, table_name, dataset_revision, columns)"
                " VALUES (%s,%s,%s,%s,%s)",
                (dataset_id, schema, table, revision, Jsonb(columns)),
            )
        return TableInfo(schema, table, revision, columns)

    @staticmethod
    def _create_sql(
        schema: str,
        table: str,
        columns: dict[str, dict[str, Any]],
        primary_key: Sequence[str],
        with_key: bool,
    ) -> sql.Composed:
        parts: list[sql.Composable] = [
            sql.SQL("{} {}").format(sql.Identifier(v["column"]), sql.SQL(sql_type(v["type"])))
            for v in columns.values()
        ]
        parts += [
            sql.SQL("_synced_at timestamptz NOT NULL DEFAULT now()"),
            sql.SQL("_run_id uuid"),
            sql.SQL("_deleted_at timestamptz"),
        ]
        if with_key and primary_key:
            parts.append(
                sql.SQL("PRIMARY KEY ({})").format(
                    sql.SQL(", ").join(sql.Identifier(columns[k]["column"]) for k in primary_key)
                )
            )
        return sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
            sql.Identifier(schema, table), sql.SQL(", ").join(parts)
        )

    def _evolve(
        self, existing: TableInfo, dataset_id: UUID, revision: int, definition: DatasetDefinition
    ) -> TableInfo:
        columns = {k: dict(v) for k, v in existing.columns.items()}
        used = {v["column"] for v in columns.values()} | set(META)
        wanted = {f.source_name: f for f in definition.fields}
        for name, info in columns.items():
            if name in wanted:
                if CATEGORY.get(info["type"], info["type"]) != CATEGORY.get(
                    wanted[name].type, wanted[name].type
                ):
                    raise StorageBlocked("schema_type_changed")
                info["active"] = True
            else:
                info["active"] = False
        added: list[str] = []
        for name, field in wanted.items():
            if name not in columns:
                columns[name] = {
                    "column": column_name(name, used),
                    "type": field.type,
                    "active": True,
                }
                added.append(name)
        with self._connect() as c:
            for name in added:
                c.execute(
                    sql.SQL("ALTER TABLE {} ADD COLUMN IF NOT EXISTS {} {}").format(
                        sql.Identifier(existing.schema, existing.table),
                        sql.Identifier(columns[name]["column"]),
                        sql.SQL(sql_type(columns[name]["type"])),
                    )
                )
            c.execute(
                "UPDATE analytics.ext_tables SET dataset_revision = %s, columns = %s,"
                " updated_at = now() WHERE dataset_id = %s",
                (revision, Jsonb(columns), dataset_id),
            )
        return TableInfo(existing.schema, existing.table, revision, columns)

    # -- writes -----------------------------------------------------------------------------
    @staticmethod
    def _insert(info: TableInfo, target: str, names: Sequence[str]) -> sql.Composed:
        columns = [info.columns[n]["column"] for n in names]
        return sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(info.schema, target),
            sql.SQL(", ").join(
                [
                    *(sql.Identifier(c) for c in columns),
                    sql.Identifier("_synced_at"),
                    sql.Identifier("_run_id"),
                ]
            ),
            sql.SQL(", ").join(
                [*(sql.Placeholder() for _ in columns), sql.SQL("now()"), sql.Placeholder()]
            ),
        )

    def upsert(
        self,
        info: TableInfo,
        names: Sequence[str],
        key: Sequence[str],
        rows: Sequence[Sequence[Any]],
        run_id: UUID,
    ) -> int:
        """Idempotent write by primary key; returns rows whose stored values changed or are new."""
        if not rows:
            return 0
        columns = [info.columns[n]["column"] for n in names]
        keys = [info.columns[k]["column"] for k in key]
        updates = [c for c in columns if c not in keys]
        changed = sql.SQL(" OR ").join(
            sql.SQL("{t}.{c} IS DISTINCT FROM EXCLUDED.{c}").format(
                t=sql.Identifier(info.table), c=sql.Identifier(c)
            )
            for c in updates
        ) or sql.SQL("false")
        target = sql.Identifier(info.schema, info.table)
        statement = sql.SQL(
            "INSERT INTO {t} ({cols}, _synced_at, _run_id) VALUES ({vals}, now(), %s)"
            " ON CONFLICT ({keys}) DO UPDATE SET {sets}, _synced_at = now(),"
            " _run_id = EXCLUDED._run_id,"
            " _deleted_at = NULL WHERE {changed} OR {t2}._deleted_at IS NOT NULL"
        ).format(
            t=target,
            cols=sql.SQL(", ").join(sql.Identifier(c) for c in columns),
            vals=sql.SQL(", ").join(sql.Placeholder() for _ in columns),
            keys=sql.SQL(", ").join(sql.Identifier(c) for c in keys),
            sets=sql.SQL(", ").join(
                sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(c)) for c in updates
            )
            or sql.SQL("{k} = EXCLUDED.{k}").format(k=sql.Identifier(keys[0])),
            changed=changed,
            t2=sql.Identifier(info.table),
        )
        written = 0
        with self._connect() as c, c.cursor() as cursor:
            for row in rows:
                cursor.execute(statement, (*row, run_id))
                written += max(cursor.rowcount, 0)
        return written

    def begin_staging(self, info: TableInfo) -> str:
        staging = info.table + "__staging"
        with self._connect() as c:
            c.execute(
                sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(info.schema, staging))
            )
            c.execute(
                sql.SQL("CREATE TABLE {} (LIKE {} INCLUDING DEFAULTS)").format(
                    sql.Identifier(info.schema, staging), sql.Identifier(info.schema, info.table)
                )
            )
        return staging

    def append(
        self,
        info: TableInfo,
        target: str,
        names: Sequence[str],
        rows: Sequence[Sequence[Any]],
        run_id: UUID,
    ) -> int:
        if not rows:
            return 0
        with self._connect() as c, c.cursor() as cursor:
            cursor.executemany(self._insert(info, target, names), [(*row, run_id) for row in rows])
        return len(rows)

    def swap(self, info: TableInfo, staging: str, key: Sequence[str]) -> int:
        """Replace the table content with the staging rows in one transaction."""
        main, stage = sql.Identifier(info.schema, info.table), sql.Identifier(info.schema, staging)
        with self._connect() as c:
            c.execute(sql.SQL("TRUNCATE {}").format(main))
            if key:
                pass
            c.execute(sql.SQL("INSERT INTO {} SELECT * FROM {}").format(main, stage))
            count = c.execute(sql.SQL("SELECT count(*) FROM {}").format(main)).fetchone()
            c.execute(sql.SQL("DROP TABLE {}").format(stage))
        return int(count[0]) if count else 0

    def reject_duplicates(
        self, info: TableInfo, staging: str, key: Sequence[str]
    ) -> tuple[int, int]:
        """Delete every staged row whose key occurs more than once; returns (rows, keys)."""
        if not key:
            return 0, 0
        columns = [info.columns[k]["column"] for k in key]
        stage = sql.Identifier(info.schema, staging)
        listed = sql.SQL(", ").join(sql.Identifier(c) for c in columns)
        match = sql.SQL(" AND ").join(
            sql.SQL("s.{c} = dup.{c}").format(c=sql.Identifier(c)) for c in columns
        )
        statement = sql.SQL(
            "WITH dup AS (SELECT {cols} FROM {stage} GROUP BY {cols} HAVING count(*) > 1),"
            " gone AS (DELETE FROM {stage} s USING dup WHERE {match} RETURNING 1)"
            " SELECT (SELECT count(*) FROM gone), (SELECT count(*) FROM dup)"
        ).format(cols=listed, stage=stage, match=match)
        with self._connect() as c:
            row = c.execute(statement).fetchone()
        return (int(row[0]), int(row[1])) if row else (0, 0)

    def key_duplicates(self, info: TableInfo, key: Sequence[str]) -> int:
        with self._connect() as c:
            return duplicate_keys(
                c, info.schema, info.table, [info.columns[k]["column"] for k in key]
            )

    def drop_staging(self, info: TableInfo, staging: str) -> None:
        with self._connect() as c:
            c.execute(
                sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(info.schema, staging))
            )

    def reconcile(
        self, info: TableInfo, key: Sequence[str], batches: Any, run_id: UUID
    ) -> tuple[int, int]:
        """Mark rows absent from the source deleted (soft) and clear the mark for returning rows."""
        keys_table = info.table + "__keys"
        key_columns = [info.columns[k]["column"] for k in key]
        with self._connect() as c:
            c.execute(
                sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(info.schema, keys_table))
            )
            c.execute(
                sql.SQL("CREATE TABLE {} AS SELECT {} FROM {} WITH NO DATA").format(
                    sql.Identifier(info.schema, keys_table),
                    sql.SQL(", ").join(sql.Identifier(k) for k in key_columns),
                    sql.Identifier(info.schema, info.table),
                )
            )
            insert = sql.SQL("INSERT INTO {} VALUES ({})").format(
                sql.Identifier(info.schema, keys_table),
                sql.SQL(", ").join(sql.Placeholder() for _ in key_columns),
            )
            with c.cursor() as cursor:
                for batch in batches:
                    cursor.executemany(insert, batch)
            main, keys = (
                sql.Identifier(info.schema, info.table),
                sql.Identifier(info.schema, keys_table),
            )
            match = sql.SQL(" AND ").join(
                sql.SQL("k.{c} = m.{c}").format(c=sql.Identifier(k)) for k in key_columns
            )
            marked = c.execute(
                sql.SQL(
                    "UPDATE {m} AS m SET _deleted_at = now() WHERE _deleted_at IS NULL"
                    " AND NOT EXISTS (SELECT 1 FROM {k} AS k WHERE {match})"
                ).format(m=main, k=keys, match=match)
            ).rowcount
            restored = c.execute(
                sql.SQL(
                    "UPDATE {m} AS m SET _deleted_at = NULL WHERE _deleted_at IS NOT NULL"
                    " AND EXISTS (SELECT 1 FROM {k} AS k WHERE {match})"
                ).format(m=main, k=keys, match=match)
            ).rowcount
            c.execute(sql.SQL("DROP TABLE {}").format(keys))
        return marked, restored

    def retention(self, info: TableInfo, days: int, time_field: str | None) -> tuple[int, int]:
        """(expired rows deleted, soft-deleted rows purged)."""
        table = sql.Identifier(info.schema, info.table)
        stamp = (
            sql.Identifier(info.columns[time_field]["column"])
            if time_field and time_field in info.columns
            else sql.Identifier("_synced_at")
        )
        with self._connect() as c:
            purged = c.execute(
                sql.SQL(
                    "DELETE FROM {} WHERE _deleted_at IS NOT NULL"
                    " AND _deleted_at < now() - %s * interval '1 day'"
                ).format(table),
                (days,),
            ).rowcount
            expired = c.execute(
                sql.SQL("DELETE FROM {} WHERE {} < now() - %s * interval '1 day'").format(
                    table, stamp
                ),
                (days,),
            ).rowcount
        return expired, purged

    def time_span(self, info: TableInfo, field: str) -> tuple[str, str] | None:
        """(first, last) calendar day of a stored time field, live rows only; None when empty."""
        column = info.active().get(field)
        if column is None or column.get("type") not in ("date", "datetime"):
            return None
        name = sql.Identifier(column["column"])
        with self._connect() as c:
            row = c.execute(
                sql.SQL(
                    "SELECT min({c})::date, max({c})::date FROM {t} WHERE _deleted_at IS NULL"
                ).format(c=name, t=sql.Identifier(info.schema, info.table))
            ).fetchone()
        if not row or row[0] is None or row[1] is None:
            return None
        return row[0].isoformat(), row[1].isoformat()

    def count(self, info: TableInfo, include_deleted: bool = True) -> int:
        where = sql.SQL("") if include_deleted else sql.SQL(" WHERE _deleted_at IS NULL")
        with self._connect() as c:
            row = c.execute(
                sql.SQL("SELECT count(*) FROM {}{}").format(
                    sql.Identifier(info.schema, info.table), where
                )
            ).fetchone()
        return int(row[0]) if row else 0


__all__ = ["DatasetError", "ExternalStorage", "StorageBlocked", "TableInfo"]
