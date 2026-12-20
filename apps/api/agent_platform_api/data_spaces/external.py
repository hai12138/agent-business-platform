# ruff: noqa: E501
"""Data tables linked to an existing dataset (CR-DATA-SPACES-20261221, phase 3).

Reading uses the dataset's synced copy in the analytics database, shaped like platform records
so the same filters, sorting and grouping apply. Writing (optional, per table) goes to the source
itself: database rows by primary key (insert, or an update that must touch exactly one row),
REST create/update requests. A write whose outcome cannot be known is never retried."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from agent_platform_api.agent.session_time import platform_zone

from .domain import DataSpaceError, TableDefinition, TableField, TableQuery
from .store import run_query

logger = logging.getLogger(__name__)
TYPE_OF = {
    "text": "text",
    "enum": "enum",
    "integer": "integer",
    "decimal": "decimal",
    "boolean": "boolean",
    "date": "date",
    "datetime": "datetime",
}
HIDDEN = ("Sensitive", "Restricted")


class ExternalUnknown(Exception):
    """The source may or may not have applied the write."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def link_from_dataset(
    dataset: Any, revision: Any, write: dict[str, Any] | None
) -> tuple[TableDefinition, dict[str, Any]]:
    """The table definition and link of a dataset revision: one field per visible dataset field."""
    definition = revision.definition
    fields: list[TableField] = []
    columns: dict[str, str] = {}
    labels: set[str] = set()
    for item in definition.fields:
        if item.classification in HIDDEN:
            continue
        key = f"f{len(fields) + 1}"
        label = item.label.strip()[:40] or item.source_name[:40]
        while label in labels:
            label = (label[:36] + "_" + key)[:40]
        labels.add(label)
        values = list(item.enum_values) if item.type == "enum" else []
        fields.append(
            TableField.model_validate(
                {"key": key, "label": label, "type": TYPE_OF[item.type], "enum_values": values}
            )
        )
        columns[key] = item.source_name
    if not fields:
        raise DataSpaceError("linked_dataset_no_fields", 422)
    by_source = {v: k for k, v in columns.items()}
    key_fields = [by_source[name] for name in definition.primary_key if name in by_source]
    if write and write.get("enabled") and len(key_fields) != len(definition.primary_key or ("x",)):
        raise DataSpaceError("linked_write_requires_primary_key", 422)
    table_definition = TableDefinition(fields=tuple(fields), identity=tuple(key_fields[:3]))
    link = {
        "dataset_id": str(dataset.id),
        "dataset_revision": revision.revision,
        "kind": dataset.kind,
        "source_id": str(dataset.source_id),
        "columns": columns,
        "primary_key": key_fields,
        "write": _write_config(dataset.kind, write),
    }
    return table_definition, link


def _write_config(kind: str, write: dict[str, Any] | None) -> dict[str, Any] | None:
    if not write or not write.get("enabled"):
        return None
    if kind in ("postgresql_relation", "mysql_relation"):
        return {"enabled": True}
    if kind != "rest_endpoint":
        raise DataSpaceError("linked_write_unsupported", 422)
    config: dict[str, Any] = {"enabled": True}
    for action in ("create", "update"):
        spec = write.get(action)
        if spec is None:
            continue
        method, path = str(spec.get("method", "")).upper(), str(spec.get("path", ""))
        if method not in (("POST", "PUT") if action == "create" else ("PUT", "PATCH", "POST")):
            raise DataSpaceError("linked_write_method_invalid", 422, action)
        if not path.startswith("/") or path.startswith("//") or any(c in path for c in "?#\\\r\n"):
            raise DataSpaceError("linked_write_path_invalid", 422, path[:60])
        config[action] = {"method": method, "path": path}
    if "create" not in config and "update" not in config:
        raise DataSpaceError("linked_write_path_invalid", 422)
    return config


class ExternalTables:
    def __init__(
        self,
        datasets: Any,
        analytics_dsn: str | None,
        providers: Callable[[], Any],
        sync: Any = None,
    ) -> None:
        self.datasets, self.analytics_dsn, self._providers, self.sync = (
            datasets,
            analytics_dsn,
            providers,
            sync,
        )

    # -- reading ----------------------------------------------------------------------------
    def query(
        self, table: dict[str, Any], definition: TableDefinition, spec: TableQuery
    ) -> dict[str, Any]:
        link = table["link"]
        if not self.analytics_dsn:
            raise DataSpaceError("linked_storage_unavailable", 503)
        with psycopg.connect(self.analytics_dsn, row_factory=dict_row) as c:
            stored = c.execute(
                "SELECT schema_name, table_name, columns FROM analytics.ext_tables WHERE dataset_id = %s",
                (UUID(link["dataset_id"]),),
            ).fetchone()
            if stored is None:
                raise DataSpaceError("linked_dataset_not_synced", 409)
            source = _source(stored, definition, link, table["id"])
            return run_query(c, source, sql.SQL("TRUE"), [], definition, spec)

    # -- writing ----------------------------------------------------------------------------
    def apply(
        self, table: dict[str, Any], definition: TableDefinition, changes: list[dict[str, Any]]
    ) -> dict[str, Any]:
        link = table["link"]
        write = link.get("write") or {}
        if not write.get("enabled"):
            raise DataSpaceError("external_write_disabled", 409)
        if any(c["op"] == "deactivate" for c in changes):
            raise DataSpaceError("external_deactivate_unsupported", 422)
        dataset = self.datasets.get(UUID(link["dataset_id"]))
        providers = self._providers()
        if providers is None:
            raise DataSpaceError("external_write_unavailable", 503)
        from agent_platform_api.capability.contracts import ProviderReference

        reference = ProviderReference(
            source_id=dataset.source_id,
            binding_id=dataset.binding_id,
            revision=dataset.binding_revision,
        )
        try:
            binding = providers.checked_binding(reference, "TEST")
        except Exception as error:  # noqa: BLE001 - stable code for the person
            raise DataSpaceError(
                "external_write_failed", 409, str(getattr(error, "code", error))[:80]
            ) from None
        fields = {f.key: f for f in definition.fields}
        rows = [_source_values(link, fields, change) for change in changes]
        if dataset.kind == "rest_endpoint":
            written = self._rest(binding, providers.credentials, write, link, rows)
        else:
            written = self._database(binding, providers.credentials, dataset, link, rows)
        self._resync(dataset)
        return {"rows": written, "external": True}

    def _database(
        self,
        binding: Any,
        credentials: Any,
        dataset: Any,
        link: dict[str, Any],
        rows: list[dict[str, Any]],
    ) -> int:
        from agent_platform_api.integrations.configuration import MysqlBinding

        locator = dataset.locator
        mysql = isinstance(binding, MysqlBinding)
        try:
            if mysql:
                from agent_platform_api.integrations.mysql_conn import open_mysql

                connection = open_mysql(binding, credentials, default_code="write_failed")
            else:
                from agent_platform_api.integrations.postgres_catalog import PostgresCatalogReader

                connection = PostgresCatalogReader(binding, credentials)._open()  # noqa: SLF001
        except Exception as error:  # noqa: BLE001 - nothing was sent yet
            raise DataSpaceError(
                "external_write_failed", 409, str(getattr(error, "code", error))[:80]
            ) from None
        relation = (locator.get("schema"), locator.get("relation"))
        try:
            cursor = connection.cursor()
            for row in rows:
                values = {k: _db_value(v, mysql) for k, v in row["values"].items()}
                if row["op"] == "insert":
                    names = list(values)
                    statement = (
                        _mysql_insert(relation, names) if mysql else _pg_insert(relation, names)
                    )
                    cursor.execute(statement, [values[n] for n in names])
                else:
                    if not values:
                        continue
                    keys = {k: _db_value(v, mysql) for k, v in row["key"].items()}
                    statement = (
                        _mysql_update(relation, list(values), list(keys))
                        if mysql
                        else _pg_update(relation, list(values), list(keys))
                    )
                    cursor.execute(statement, [*values.values(), *keys.values()])
                    if cursor.rowcount != 1:
                        raise DataSpaceError(
                            "external_row_mismatch", 409, f"更新影响了 {cursor.rowcount} 行"
                        )
            connection.commit()
        except DataSpaceError:
            _rollback(connection)
            raise
        except TimeoutError:
            raise ExternalUnknown("写入超时，数据源可能已经保存") from None
        except Exception as error:  # noqa: BLE001 - the driver refused before commit: nothing kept
            _rollback(connection)
            raise DataSpaceError("external_write_failed", 409, type(error).__name__) from None
        finally:
            try:
                connection.close()
            except Exception:  # noqa: BLE001
                pass
        return len(rows)

    def _rest(
        self,
        binding: Any,
        credentials: Any,
        write: dict[str, Any],
        link: dict[str, Any],
        rows: list[dict[str, Any]],
    ) -> int:
        from urllib.parse import quote, urlencode

        from agent_platform_api.integrations.rest_rows import RestRowReader, set_path

        reader = RestRowReader(binding, credentials)
        headers, query = reader._auth()  # noqa: SLF001
        done = 0
        for row in rows:
            spec = write.get("create" if row["op"] == "insert" else "update")
            if spec is None:
                raise DataSpaceError(
                    "linked_write_path_invalid",
                    422,
                    "未配置" + ("新增" if row["op"] == "insert" else "修改") + "接口",
                )
            path = spec["path"]
            for name, value in row.get("key", {}).items():
                path = path.replace("{" + name + "}", quote(str(value), safe=""))
            if "{" in path:
                raise DataSpaceError("linked_write_path_invalid", 422, path[:60])
            body: dict[str, Any] = {}
            payload = (
                row["values"]
                if row["op"] == "insert" or spec["method"] == "PATCH"
                else {**row.get("current", {}), **row["values"]}
            )
            for name, value in payload.items():
                set_path(body, name, value)
            target = path + ("?" + urlencode(query) if query else "")
            try:
                status, _headers, _payload = reader._http(  # noqa: SLF001
                    target,
                    {**headers, "Content-Type": "application/json", "Accept": "application/json"},
                    spec["method"],
                    json.dumps(body, ensure_ascii=False, default=str).encode(),
                )
            except Exception as error:  # noqa: BLE001
                code = str(getattr(error, "code", error))
                if code == "timeout" or done:
                    raise ExternalUnknown(
                        f"第 {done + 1} 条请求结果未知（{code}），前 {done} 条已写入"
                    ) from None
                raise DataSpaceError("external_write_failed", 409, code[:80]) from None
            if not 200 <= status < 300:
                if done:
                    raise ExternalUnknown(
                        f"第 {done + 1} 条被拒绝（HTTP {status}），前 {done} 条已写入"
                    )
                raise DataSpaceError("external_write_failed", 409, f"HTTP {status}")
            done += 1
        return done

    def _resync(self, dataset: Any) -> None:
        if self.sync is None:
            return
        try:
            self.sync.enqueue(dataset.id, dataset.source_id, "manual", None)
        except Exception:  # noqa: BLE001 - an open run or missing config only delays the copy
            logger.info("linked write: sync not queued for %s", dataset.id)


def _rollback(connection: Any) -> None:
    try:
        connection.rollback()
    except Exception:  # noqa: BLE001
        pass


def _source_values(
    link: dict[str, Any], fields: dict[str, TableField], change: dict[str, Any]
) -> dict[str, Any]:
    columns = link["columns"]
    data = change.get("data") or change.get("set") or {}
    out: dict[str, Any] = {
        "op": change["op"],
        "values": {columns[k]: v for k, v in data.items() if k in columns},
    }
    if change["op"] != "insert":
        before = change.get("before") or {}
        out["key"] = {columns[k]: before.get(k) for k in link["primary_key"]}
        if any(v is None for v in out["key"].values()):
            raise DataSpaceError("external_row_key_missing", 422)
        out["current"] = {columns[k]: v for k, v in before.items() if k in columns}
    return out


def _db_value(value: Any, mysql: bool) -> Any:
    if isinstance(value, str) and len(value) == 20 and value.endswith("Z") and value[10] == "T":
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return moment.astimezone(platform_zone()[0]).replace(tzinfo=None) if mysql else moment
    return value


def _q(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


def _mysql_insert(relation: tuple[Any, Any], names: list[str]) -> str:
    target = _q(str(relation[0])) + "." + _q(str(relation[1]))
    return f"INSERT INTO {target} ({', '.join(_q(n) for n in names)}) VALUES ({', '.join(['%s'] * len(names))})"


def _mysql_update(relation: tuple[Any, Any], names: list[str], keys: list[str]) -> str:
    target = _q(str(relation[0])) + "." + _q(str(relation[1]))
    return f"UPDATE {target} SET {', '.join(_q(n) + ' = %s' for n in names)} WHERE {' AND '.join(_q(k) + ' = %s' for k in keys)}"


def _pg_insert(relation: tuple[Any, Any], names: list[str]) -> sql.Composed:
    return sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(str(relation[0]), str(relation[1])),
        sql.SQL(", ").join(sql.Identifier(n) for n in names),
        sql.SQL(", ").join(sql.Placeholder() for _ in names),
    )


def _pg_update(relation: tuple[Any, Any], names: list[str], keys: list[str]) -> sql.Composed:
    return sql.SQL("UPDATE {} SET {} WHERE {}").format(
        sql.Identifier(str(relation[0]), str(relation[1])),
        sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(n)) for n in names),
        sql.SQL(" AND ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in keys),
    )


def _source(
    stored: dict[str, Any], definition: TableDefinition, link: dict[str, Any], table_id: UUID
) -> sql.Composable:
    """The synced copy as record-shaped rows: `data` keyed by table field key."""
    columns = stored["columns"]
    parts: list[sql.Composable] = []
    for field in definition.active():
        source = link["columns"].get(field.key)
        column = columns.get(source, {}) if source else {}
        if not column.get("column") or not column.get("active", True):
            continue
        name = sql.Identifier(column["column"])
        expr: sql.Composable
        if field.type == "datetime":
            expr = sql.SQL(
                "to_char({} AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')"
            ).format(name)
        elif field.type == "date":
            expr = sql.SQL("{}::text").format(name)
        elif field.type in ("text", "enum"):
            expr = sql.SQL("{}::text").format(name)
        else:
            expr = name
        parts.append(sql.SQL("{}, {}").format(sql.Literal(field.key), expr))
    keys = [link["columns"][k] for k in link.get("primary_key", [])]
    key_columns = [sql.Identifier(columns[k]["column"]) for k in keys if k in columns]
    identity = (
        sql.SQL("md5(concat_ws(chr(31), {}))::uuid").format(
            sql.SQL(", ").join(sql.SQL("{}::text").format(k) for k in key_columns)
        )
        if key_columns
        else sql.SQL("md5(ctid::text)::uuid")
    )
    return sql.SQL(
        "(SELECT {identity} AS id, {table}::uuid AS table_id, jsonb_build_object({pairs}) AS data, NULL::text AS identity,"
        " 1 AS version, 'active'::text AS state, NULL::uuid AS created_by, _synced_at AS created_at,"
        " NULL::uuid AS updated_by, _synced_at AS updated_at FROM {relation} WHERE _deleted_at IS NULL) AS linked"
    ).format(
        identity=identity,
        table=sql.Literal(str(table_id)),
        pairs=sql.SQL(", ").join(parts) if parts else sql.SQL(""),
        relation=sql.Identifier(stored["schema_name"], stored["table_name"]),
    )
