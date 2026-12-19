# ruff: noqa: E501
"""REST dataset sync steps (schema check, full, incremental, reconcile) used by `SyncEngine`."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import UUID

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.integrations.rest_rows import RestRowReader, dig

from .domain import Dataset, DatasetDefinition
from .rest_plan import rest_plan
from .storage import TableInfo

if TYPE_CHECKING:
    from .sync import SyncEngine

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def present(item: Any, path: str) -> bool:
    for part in path.split("."):
        if not isinstance(item, dict) or part not in item:
            return False
        item = item[part]
    return True


def leaf_paths(item: Any, prefix: str = "") -> set[str]:
    found: set[str] = set()
    if isinstance(item, dict):
        for key, value in item.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, dict):
                found |= leaf_paths(value, path)
            elif not isinstance(value, list):
                found.add(path)
    return found


def compatible(kind: str, value: Any) -> bool:
    if value is None or kind in ("text", "enum"):
        return True
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "decimal":
        return isinstance(value, int | float) and not isinstance(value, bool)
    if kind == "date":
        return isinstance(value, str) and bool(_DATE.match(value))
    return isinstance(value, str) and "T" in value or isinstance(value, str) and " " in value


def parse_temporal(value: Any, kind: str) -> Any:
    """JSON strings become dates / datetimes for date fields; anything else passes through."""
    if not isinstance(value, str):
        return value
    try:
        if kind == "datetime":
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        if kind == "date" and _DATE.match(value):
            return date.fromisoformat(value)
    except ValueError:
        return value
    return value


class RestSync:
    def __init__(self, engine: SyncEngine) -> None:
        self.engine = engine

    @staticmethod
    def _plan(definition: DatasetDefinition) -> dict[str, Any]:
        rest = definition.rest
        params = {p.purpose: p.name for p in rest.params} if rest else {}
        return {
            "list_path": rest.list_path if rest else "",
            "page": params.get("page"),
            "page_size": params.get("page_size"),
            "time_from": params.get("time_from"),
            "time_to": params.get("time_to"),
        }

    def _pages(
        self, reader: RestRowReader, dataset: Dataset, definition: DatasetDefinition,
        config: dict[str, Any], window: tuple[Any, Any] = (None, None),
    ) -> Any:  # fmt: skip
        plan = self._plan(definition)
        names = [f.source_name for f in definition.fields]
        kinds = [f.type for f in definition.fields]
        size = int(config.get("page_size") or 100)
        try:
            for batch in reader.read_pages(
                str(dataset.locator["path"]), {}, plan["list_path"], names,
                page_size=size, time_window=window, plan=rest_plan(definition, dataset.locator),
            ):  # fmt: skip
                yield [
                    tuple(parse_temporal(v, k) for v, k in zip(row, kinds, strict=True))
                    for row in batch
                ]
        except CapabilityConflict as stop:
            if stop.args and stop.args[0] == "page_limit":
                from .sync import SyncAborted

                raise SyncAborted("page_limit") from None
            raise

    def schema_check(
        self, reader: RestRowReader, dataset: Dataset, definition: DatasetDefinition, config: dict[str, Any]
    ) -> dict[str, Any]:  # fmt: skip
        from .sync import SyncBlocked

        plan = self._plan(definition)
        size = int(config.get("page_size") or 100)
        read = rest_plan(definition, dataset.locator)
        query: list[tuple[str, str]] = []
        if read.page_size_param or read.limit_param:
            query.append(
                (
                    (
                        read.limit_param
                        if read.pagination in ("offset", "cursor")
                        else read.page_size_param
                    )
                    or "",
                    str(size),
                )
            )
        if read.pagination == "page_number" and read.page_param:
            query.append((read.page_param, "1"))
        if read.pagination == "offset" and read.offset_param:
            query.append((read.offset_param, "0"))
        query = [(k, v) for k, v in query if k and k not in read.body_params]
        items = reader_items(reader, str(dataset.locator["path"]), query, plan["list_path"], read)
        declared = {f.source_name: f.type for f in definition.fields}
        if items:
            for name, kind in declared.items():
                if not any(present(item, name) for item in items):
                    raise SyncBlocked("schema_missing_field")
                if any(
                    not compatible(kind, dig(item, name)) for item in items if present(item, name)
                ):
                    raise SyncBlocked("schema_type_changed")
        seen = set().union(*(leaf_paths(item) for item in items)) if items else set()
        return {"new_fields": sorted(seen - set(declared)), "checked_columns": len(declared)}

    def full(
        self, run_id: UUID, reader: RestRowReader, dataset: Dataset, definition: DatasetDefinition,
        info: TableInfo, outcome: dict[str, Any], started: float, config: dict[str, Any],
    ) -> None:  # fmt: skip
        e = self.engine
        names = [f.source_name for f in definition.fields]
        staging = e._storage.begin_staging(info)
        try:
            for batch in self._pages(reader, dataset, definition, config):
                outcome["rows_read"] += len(batch)
                e._guard(outcome["rows_read"], started)
                good = e._validated(batch, definition, definition.primary_key, outcome)
                e._storage.append(info, staging, names, good, run_id)
                e._sync.beat(run_id, outcome["rows_read"])
            e._reject_duplicates(info, staging, definition.primary_key, outcome)
            outcome["rows_written"] = e._storage.swap(info, staging, definition.primary_key)
        except BaseException:
            e._storage.drop_staging(info, staging)
            raise

    def incremental(
        self, run_id: UUID, reader: RestRowReader, dataset: Dataset, definition: DatasetDefinition,
        info: TableInfo, config: dict[str, Any], outcome: dict[str, Any], started: float,
    ) -> Any:  # fmt: skip
        from .sync import SyncAborted, decode_cursor, encode_cursor

        e = self.engine
        plan = self._plan(definition)
        names = [f.source_name for f in definition.fields]
        kinds = {f.source_name: f.type for f in definition.fields}
        position = names.index(config["cursor_field"])
        stored = decode_cursor(config["cursor_value"])
        after = (
            stored - timedelta(seconds=config["lookback_seconds"]) if stored is not None else None
        )
        window: tuple[Any, Any] = (
            (plan["time_from"], after.isoformat()) if after is not None else None,
            (plan["time_to"], datetime.now().astimezone().isoformat()) if plan["time_to"] else None,
        )
        cursor = stored
        unique: dict[str, Any] = {}
        try:
            for batch in self._pages(reader, dataset, definition, config, window):
                outcome["rows_read"] += len(batch)
                e._guard(outcome["rows_read"], started)
                good = e._validated(batch, definition, definition.primary_key, outcome)
                good = e._unique(good, definition, unique, outcome)
                outcome["rows_written"] += e._storage.upsert(
                    info, names, definition.primary_key, good, run_id
                )
                seen = [row[position] for row in good if row[position] is not None]
                if seen and (cursor is None or max(seen) > cursor):
                    cursor = max(seen)
                    outcome["cursor_after"] = encode_cursor(cursor)
                    e._sync.record_cursor(dataset.id, outcome["cursor_after"])
                e._sync.beat(run_id, outcome["rows_read"], outcome["rows_written"])
        except SyncAborted:
            outcome["cursor_after"] = encode_cursor(cursor)
            raise
        del kinds
        return cursor

    def reconcile(
        self, run_id: UUID, reader: RestRowReader, dataset: Dataset, definition: DatasetDefinition,
        info: TableInfo, outcome: dict[str, Any], config: dict[str, Any],
    ) -> None:  # fmt: skip
        e = self.engine
        names = [f.source_name for f in definition.fields]
        positions = [names.index(k) for k in definition.primary_key]

        def keys() -> Any:
            for batch in self._pages(reader, dataset, definition, config):
                outcome["rows_read"] += len(batch)
                e._guard(outcome["rows_read"], e._clock())
                good = e._validated(batch, definition, definition.primary_key, outcome)
                yield [tuple(row[i] for i in positions) for row in good]

        marked, restored = e._storage.reconcile(info, definition.primary_key, keys(), run_id)
        outcome["rows_written"] = marked
        outcome["schema_check"] = {
            **outcome.get("schema_check", {}),
            "reconcile": {"marked_deleted": marked, "restored": restored},
        }


def reader_items(
    reader: RestRowReader,
    path: str,
    query: list[tuple[str, str]],
    list_path: str,
    read: Any = None,
) -> list[Any]:
    from agent_platform_api.integrations.rest_rows import list_items

    method = read.method if read is not None else "GET"
    body = dict(read.body_template) if read is not None and method != "GET" else None
    return list_items(reader.fetch(path, query, method=method, body=body), list_path)
