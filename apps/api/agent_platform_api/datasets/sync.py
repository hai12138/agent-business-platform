# ruff: noqa: E501
"""Dataset sync execution: schema check, full / incremental / reconcile runs, retention.

Runs only in the worker. Row values are never logged or stored outside the analytics table;
run records keep counts and reason codes."""

from __future__ import annotations

import logging
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from agent_platform_api.integrations.postgres_rows import BATCH_ROWS
from agent_platform_api.integrations.readers import RowReaderPort

from .domain import Dataset, DatasetDefinition
from .repository import PostgresDatasetRepository
from .storage import CATEGORY, ExternalStorage, StorageBlocked, TableInfo
from .sync_repository import PostgresSyncRepository
from .sync_rest import RestSync
from .typemap import map_source_type

logger = logging.getLogger(__name__)
MAX_ROWS = 1_000_000
MAX_SECONDS = 30 * 60
BACKOFF_SECONDS = (60, 300, 900)
MAX_RETRIES = 3
RECONCILE_DAYS = 7


class SyncBlocked(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class SyncAborted(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def encode_cursor(value: Any) -> dict[str, str] | None:
    if value is None:
        return None
    kind = (
        "datetime" if isinstance(value, datetime)
        else "date" if isinstance(value, date)
        else "integer" if isinstance(value, int)
        else "decimal"
    )  # fmt: skip
    text = value.isoformat() if isinstance(value, date) else str(value)
    return {"type": kind, "value": text}


def decode_cursor(raw: Any) -> Any:
    if not isinstance(raw, dict):
        return None
    kind, text = raw.get("type"), str(raw.get("value"))
    if kind == "datetime":
        return datetime.fromisoformat(text)
    if kind == "date":
        return date.fromisoformat(text)
    if kind == "integer":
        return int(text)
    return Decimal(text)


def convert(value: Any, kind: str) -> tuple[Any, str | None]:
    """(stored value, rejection reason code)."""
    if value is None:
        return None, None
    if kind in ("text", "enum"):
        if isinstance(value, bytes):
            return value.decode("utf-8", "replace"), None
        if isinstance(value, set | frozenset):  # MySQL SET
            return ",".join(sorted(str(v) for v in value)), None
        return (value if isinstance(value, str) else str(value)), None
    if kind == "boolean":
        if isinstance(value, bool):
            return value, None
        if isinstance(value, int) and value in (0, 1):  # MySQL tinyint(1)
            return bool(value), None
        if isinstance(value, bytes) and value in (b"\x00", b"\x01"):  # MySQL bit(1)
            return value == b"\x01", None
        return None, "type_boolean"
    if kind == "integer":
        if isinstance(value, bool):
            return None, "type_integer"
        if isinstance(value, int):
            return value, None
        if isinstance(value, Decimal | float) and value == int(value):
            return int(value), None
        return None, "type_integer"
    if kind == "decimal":
        if isinstance(value, bool) or not isinstance(value, int | float | Decimal):
            return None, "type_decimal"
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            return None, "type_decimal"
        return (number, None) if number.is_finite() else (None, "type_decimal")
    if kind == "date":
        return (
            (value, None)
            if isinstance(value, date) and not isinstance(value, datetime)
            else (None, "type_date")
        )
    if kind == "datetime":
        if not isinstance(value, datetime):
            return None, "type_datetime"
        return (value if value.tzinfo else value.replace(tzinfo=UTC)), None
    return None, "type_unknown"


class SyncEngine:
    def __init__(
        self,
        repository: PostgresDatasetRepository,
        sync: PostgresSyncRepository,
        storage: ExternalStorage,
        reader: Callable[[Dataset], RowReaderPort],
        *,
        max_rows: int = MAX_ROWS,
        max_seconds: float = MAX_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        batch: int = BATCH_ROWS,
    ) -> None:
        self._datasets, self._sync, self._storage, self._reader = repository, sync, storage, reader
        self._max_rows, self._max_seconds, self._clock = max_rows, max_seconds, clock
        self._batch = batch

    # -- one run ----------------------------------------------------------------------------
    def run(self, run: dict[str, Any]) -> None:
        run_id, dataset_id = run["id"], run["dataset_id"]
        config = self._sync.config(dataset_id)
        dataset = self._datasets.get(dataset_id)
        outcome: dict[str, Any] = {"rows_read": 0, "rows_written": 0, "rows_rejected": 0,
                                   "rejected_reasons": {}, "cursor_before": config["cursor_value"] if config else None}  # fmt: skip
        try:
            consent = self._sync.consent(dataset.source_id)
            if config is None or not consent or not consent["allowed"]:
                raise SyncAborted("storage_consent_required")
            definition = self._datasets.revision(dataset_id, config["dataset_revision"]).definition
            reader: Any = self._reader(dataset)
            rest = dataset.kind == "rest_endpoint"
            rest_sync = RestSync(self)
            if rest:
                reader.bucket.rate = float(config["requests_per_second"] or 2)
                outcome["schema_check"] = rest_sync.schema_check(
                    reader, dataset, definition, config
                )
            else:
                outcome["schema_check"] = self._schema_check(reader, dataset, definition)
            info = self._storage.ensure_table(
                dataset.source_id, dataset_id, config["dataset_revision"], definition
            )
            started = self._clock()
            now = datetime.now(UTC)
            if run["kind"] == "reconcile" and rest:
                rest_sync.reconcile(run_id, reader, dataset, definition, info, outcome, config)
                outcome["data_as_of"] = now
            elif rest and config["mode"] == "full":
                rest_sync.full(run_id, reader, dataset, definition, info, outcome, started, config)
                outcome["data_as_of"] = now
            elif rest:
                cursor = rest_sync.incremental(
                    run_id, reader, dataset, definition, info, config, outcome, started
                )
                outcome["cursor_after"] = encode_cursor(cursor)
                outcome["data_as_of"] = cursor if isinstance(cursor, datetime) else now
            elif run["kind"] == "reconcile":
                self._reconcile(run_id, reader, dataset, definition, info, outcome)
                outcome["data_as_of"] = now
            elif config["mode"] == "full":
                self._full(run_id, reader, dataset, definition, info, outcome, started)
                outcome["data_as_of"] = now
            else:
                cursor = self._incremental(
                    run_id, reader, dataset, definition, info, config, outcome, started
                )
                outcome["cursor_after"] = encode_cursor(cursor)
                outcome["data_as_of"] = cursor if isinstance(cursor, datetime) else now
            self._finish_checks(info, definition, outcome)
            self._complete(run, config, outcome, "completed", None)
        except SyncAborted as stop:
            self._complete(run, config, outcome, "aborted", stop.code)
        except (SyncBlocked, StorageBlocked) as blocked:
            self._sync.set_state(dataset_id, "blocked", blocked.code)
            self._sync.finish(run_id, "failed", **outcome, error_code=blocked.code)
        except Exception as error:  # noqa: BLE001 - stable code recorded, retried with backoff
            logger.exception("dataset sync failed")
            code = getattr(error, "code", None) or (error.args[0] if error.args else None)
            self._sync.failure(dataset_id, BACKOFF_SECONDS, MAX_RETRIES)
            self._sync.finish(
                run_id,
                "failed",
                **outcome,
                error_code=str(code) if isinstance(code, str) and code else type(error).__name__,
            )

    def _complete(
        self,
        run: dict[str, Any],
        config: dict[str, Any] | None,
        outcome: dict[str, Any],
        state: str,
        code: str | None,
    ) -> None:
        self._sync.finish(run["id"], state, **outcome, error_code=code)
        if config is None:
            return
        reconcile = run["kind"] == "reconcile"
        self._sync.after_run(
            run["dataset_id"],
            next_run_at=None
            if reconcile
            else datetime.now(UTC) + timedelta(seconds=config["interval_seconds"]),
            cursor=outcome.get("cursor_after"),
            reset_failures=state == "completed",
            reconciled=reconcile and state == "completed",
        )

    # -- pieces -----------------------------------------------------------------------------
    @staticmethod
    def _schema_check(
        reader: RowReaderPort, dataset: Dataset, definition: DatasetDefinition
    ) -> dict[str, Any]:
        source = reader.source_columns(
            str(dataset.locator["schema"]), str(dataset.locator["relation"])
        )
        declared = {f.source_name: f.type for f in definition.fields}
        if any(name not in source for name in declared):
            raise SyncBlocked("schema_missing_field")
        for name, kind in declared.items():
            if kind != "text" and CATEGORY.get(kind, kind) != map_source_type(
                getattr(reader, "dialect", "postgres"), source[name]
            ):
                raise SyncBlocked("schema_type_changed")
        return {"new_fields": sorted(set(source) - set(declared)), "checked_columns": len(declared)}

    def _guard(self, rows_read: int, started: float) -> None:
        if rows_read > self._max_rows:
            raise SyncAborted("row_limit")
        if self._clock() - started > self._max_seconds:
            raise SyncAborted("time_limit")

    def _reject_duplicates(
        self, info: TableInfo, staging: str, key: tuple[str, ...], outcome: dict[str, Any]
    ) -> None:
        rows, keys = self._storage.reject_duplicates(info, staging, key)
        self._note_duplicates(outcome, rows, keys)

    @staticmethod
    def _note_duplicates(outcome: dict[str, Any], rows: int, keys: int) -> None:
        if not rows:
            return
        reasons = dict(outcome["rejected_reasons"])
        reasons["duplicate_key"] = reasons.get("duplicate_key", 0) + rows
        outcome["rejected_reasons"] = reasons
        outcome["rows_rejected"] += rows
        outcome["duplicate_keys"] = outcome.get("duplicate_keys", 0) + keys

    def _unique(
        self,
        rows: list[tuple[Any, ...]],
        definition: DatasetDefinition,
        state: dict[str, Any],
        outcome: dict[str, Any],
    ) -> list[tuple[Any, ...]]:
        """Rows of a key seen more than once in this run are rejected, never picked."""
        names = [f.source_name for f in definition.fields]
        positions = [names.index(k) for k in definition.primary_key]
        if not positions:
            return rows
        seen: set[tuple[Any, ...]] = state.setdefault("seen", set())
        duplicated: set[tuple[Any, ...]] = state.setdefault("duplicated", set())
        counts: Counter[tuple[Any, ...]] = Counter(tuple(r[i] for i in positions) for r in rows)
        kept: list[tuple[Any, ...]] = []
        rejected = 0
        new_keys: set[tuple[Any, ...]] = set()
        for row in rows:
            key = tuple(row[i] for i in positions)
            if counts[key] > 1 or key in seen or key in duplicated:
                rejected += 1
                if key not in duplicated:
                    duplicated.add(key)
                    new_keys.add(key)
                continue
            kept.append(row)
        seen.update(counts)
        self._note_duplicates(outcome, rejected, len(new_keys))
        return kept

    def _finish_checks(
        self, info: TableInfo, definition: DatasetDefinition, outcome: dict[str, Any]
    ) -> None:
        check: dict[str, Any] = dict(outcome.get("schema_check") or {})
        if outcome.get("duplicate_keys"):
            check["duplicate_keys"] = outcome["duplicate_keys"]
            check["warnings"] = [*check.get("warnings", []), "duplicate_keys"]
        if definition.primary_key:
            check["key_check"] = {
                "duplicates": self._storage.key_duplicates(info, definition.primary_key)
            }
        outcome["schema_check"] = check

    @staticmethod
    def _validated(
        rows: Iterable[tuple[Any, ...]],
        definition: DatasetDefinition,
        key: tuple[str, ...],
        outcome: dict[str, Any],
    ) -> list[tuple[Any, ...]]:
        kinds = [f.type for f in definition.fields]
        names = [f.source_name for f in definition.fields]
        key_positions = [names.index(k) for k in key]
        reasons: Counter[str] = Counter(outcome["rejected_reasons"])
        good: list[tuple[Any, ...]] = []
        for row in rows:
            converted, reject = [], None
            for value, kind in zip(row, kinds, strict=True):
                stored, reason = convert(value, kind)
                if reason:
                    reject = reason
                    break
                converted.append(stored)
            if reject is None and any(converted[i] is None for i in key_positions):
                reject = "null_primary_key"
            if reject:
                reasons[reject] += 1
                outcome["rows_rejected"] += 1
            else:
                good.append(tuple(converted))
        outcome["rejected_reasons"] = dict(reasons)
        return good

    def _full(
        self,
        run_id: UUID,
        reader: RowReaderPort,
        dataset: Dataset,
        definition: DatasetDefinition,
        info: TableInfo,
        outcome: dict[str, Any],
        started: float,
    ) -> None:
        names = [f.source_name for f in definition.fields]
        staging = self._storage.begin_staging(info)
        try:
            for batch in reader.read_full(
                str(dataset.locator["schema"]),
                str(dataset.locator["relation"]),
                names,
                self._batch,
            ):
                outcome["rows_read"] += len(batch)
                self._guard(outcome["rows_read"], started)
                good = self._validated(batch, definition, definition.primary_key, outcome)
                self._storage.append(info, staging, names, good, run_id)
                self._sync.beat(run_id, outcome["rows_read"])
            self._reject_duplicates(info, staging, definition.primary_key, outcome)
            outcome["rows_written"] = self._storage.swap(info, staging, definition.primary_key)
        except BaseException:
            self._storage.drop_staging(info, staging)
            raise

    def _incremental(
        self,
        run_id: UUID,
        reader: RowReaderPort,
        dataset: Dataset,
        definition: DatasetDefinition,
        info: TableInfo,
        config: dict[str, Any],
        outcome: dict[str, Any],
        started: float,
    ) -> Any:
        names = [f.source_name for f in definition.fields]
        cursor_field = config["cursor_field"]
        position = names.index(cursor_field)
        stored = decode_cursor(config["cursor_value"])
        after = stored
        if (
            stored is not None
            and config["lookback_seconds"]
            and isinstance(stored, date | datetime)
        ):
            after = stored - timedelta(seconds=config["lookback_seconds"])
        cursor = stored
        unique: dict[str, Any] = {}
        try:
            for batch in reader.read_incremental(
                str(dataset.locator["schema"]),
                str(dataset.locator["relation"]),
                names,
                cursor_field,
                definition.primary_key,
                after,
                self._batch,
            ):
                outcome["rows_read"] += len(batch)
                self._guard(outcome["rows_read"], started)
                last_raw = batch[-1][position]
                good = self._validated(batch, definition, definition.primary_key, outcome)
                good = self._unique(good, definition, unique, outcome)
                outcome["rows_written"] += self._storage.upsert(
                    info, names, definition.primary_key, good, run_id
                )
                last, _reason = convert(
                    last_raw,
                    next(f.type for f in definition.fields if f.source_name == cursor_field),
                )
                if last is not None and (cursor is None or last > cursor):
                    cursor = last
                    outcome["cursor_after"] = encode_cursor(cursor)
                    self._sync.record_cursor(dataset.id, outcome["cursor_after"])
                self._sync.beat(run_id, outcome["rows_read"], outcome["rows_written"])
        except SyncAborted:
            outcome["cursor_after"] = encode_cursor(cursor)
            raise
        return cursor

    def _reconcile(
        self,
        run_id: UUID,
        reader: RowReaderPort,
        dataset: Dataset,
        definition: DatasetDefinition,
        info: TableInfo,
        outcome: dict[str, Any],
    ) -> None:
        key = definition.primary_key

        def keys() -> Iterator[list[tuple[Any, ...]]]:
            for batch in reader.read_keys(
                str(dataset.locator["schema"]), str(dataset.locator["relation"]), key
            ):
                outcome["rows_read"] += len(batch)
                yield batch

        marked, restored = self._storage.reconcile(info, key, keys(), run_id)
        outcome["rows_written"] = marked
        outcome["schema_check"] = {
            **outcome.get("schema_check", {}),
            "reconcile": {"marked_deleted": marked, "restored": restored},
        }

    # -- retention --------------------------------------------------------------------------
    def retain(self, dataset_id: UUID) -> tuple[int, int] | None:
        config = self._sync.config(dataset_id)
        if config is None or config["retention_mode"] != "days":
            return None
        info = self._storage.table(dataset_id)
        if info is None:
            return None
        definition = self._datasets.revision(dataset_id, config["dataset_revision"]).definition
        result = self._storage.retention(info, int(config["retention_days"]), definition.time_field)
        self._sync.after_run(
            dataset_id, next_run_at=None, cursor=None, reset_failures=False, retained=True
        )
        return result
