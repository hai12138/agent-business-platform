# ruff: noqa: E501
"""PostgreSQL storage of storage consent, sync configuration and sync runs (platform DB)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .domain import DatasetError

S = "platform_dataset"
CONFIG = (
    "dataset_id, dataset_revision, mode, cursor_field, lookback_seconds, interval_seconds,"
    " retention_mode, retention_days, weekly_reconcile, page_size, requests_per_second,"
    " state, state_reason, cursor_value,"
    " next_run_at, last_reconcile_at, last_retention_at, consecutive_failures, updated_by, updated_at"
)
RUN = (
    "id, dataset_id, source_id, kind, state, requested_by, created_at, started_at, finished_at,"
    " heartbeat_at, rows_read, rows_written, rows_rejected, rejected_reasons, cursor_before,"
    " cursor_after, data_as_of, schema_check, error_code"
)


class PostgresSyncRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._dsn, row_factory=dict_row)

    # -- consent ----------------------------------------------------------------------------
    def consent(self, source_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"SELECT source_id, tenant_id, allowed, set_by, set_at, note FROM {S}.source_storage_consent WHERE source_id = %s",
                (source_id,),
            ).fetchone()

    def set_consent(self, source_id: UUID, allowed: bool, note: str, actor: UUID) -> dict[str, Any]:
        with self._connect() as c:
            source = c.execute(
                "SELECT tenant_id FROM platform_integration.sources WHERE id = %s", (source_id,)
            ).fetchone()
            if source is None:
                raise DatasetError("source_not_found", 404)
            row = c.execute(
                f"INSERT INTO {S}.source_storage_consent (source_id, tenant_id, allowed, set_by, note)"
                " VALUES (%s,%s,%s,%s,%s) ON CONFLICT (source_id) DO UPDATE SET allowed = EXCLUDED.allowed,"
                " set_by = EXCLUDED.set_by, set_at = now(), note = EXCLUDED.note"
                " RETURNING source_id, tenant_id, allowed, set_by, set_at, note",
                (source_id, source["tenant_id"], allowed, actor, note),
            ).fetchone()
            c.execute(
                f"INSERT INTO {S}.source_storage_consent_history (source_id, tenant_id, allowed, set_by, note)"
                " VALUES (%s,%s,%s,%s,%s)",
                (source_id, source["tenant_id"], allowed, actor, note),
            )
            if not allowed:
                c.execute(
                    f"UPDATE {S}.sync_config SET state = 'paused', state_reason = 'consent_revoked',"
                    " updated_at = now() WHERE state = 'active' AND dataset_id IN"
                    f" (SELECT id FROM {S}.datasets WHERE source_id = %s)",
                    (source_id,),
                )
        assert row is not None
        return row

    # -- config -----------------------------------------------------------------------------
    def config(self, dataset_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"SELECT {CONFIG} FROM {S}.sync_config WHERE dataset_id = %s", (dataset_id,)
            ).fetchone()

    def save_config(self, dataset_id: UUID, values: dict[str, Any], actor: UUID) -> dict[str, Any]:
        with self._connect() as c:
            row = c.execute(
                f"INSERT INTO {S}.sync_config (dataset_id, dataset_revision, mode, cursor_field,"
                " lookback_seconds, interval_seconds, retention_mode, retention_days, weekly_reconcile,"
                " page_size, requests_per_second, updated_by) VALUES (%(d)s,%(rev)s,%(mode)s,%(cursor)s,%(lookback)s,%(interval)s,"
                " %(rmode)s,%(rdays)s,%(weekly)s,%(psize)s,%(rps)s,%(actor)s)"
                " ON CONFLICT (dataset_id) DO UPDATE SET dataset_revision = EXCLUDED.dataset_revision,"
                " mode = EXCLUDED.mode, cursor_field = EXCLUDED.cursor_field,"
                " lookback_seconds = EXCLUDED.lookback_seconds, interval_seconds = EXCLUDED.interval_seconds,"
                " retention_mode = EXCLUDED.retention_mode, retention_days = EXCLUDED.retention_days,"
                " weekly_reconcile = EXCLUDED.weekly_reconcile, page_size = EXCLUDED.page_size,"
                " requests_per_second = EXCLUDED.requests_per_second, updated_by = EXCLUDED.updated_by,"
                " updated_at = now(),"
                " cursor_value = CASE WHEN sync_config.mode = EXCLUDED.mode AND"
                " sync_config.cursor_field IS NOT DISTINCT FROM EXCLUDED.cursor_field"
                " THEN sync_config.cursor_value END"
                f" RETURNING {CONFIG}",
                {"d": dataset_id, "rev": values["dataset_revision"], "mode": values["mode"],
                 "cursor": values.get("cursor_field"), "lookback": values["lookback_seconds"],
                 "interval": values["interval_seconds"], "rmode": values["retention_mode"],
                 "rdays": values.get("retention_days"), "weekly": values["weekly_reconcile"],
                    "psize": values.get("page_size"), "rps": values.get("requests_per_second"),
                 "actor": actor},
            ).fetchone()  # fmt: skip
        assert row is not None
        return row

    def set_state(
        self, dataset_id: UUID, state: str, reason: str | None, actor: UUID | None = None
    ) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.sync_config SET state = %s, state_reason = %s, updated_at = now(),"
                " consecutive_failures = CASE WHEN %s = 'active' THEN 0 ELSE consecutive_failures END,"
                " next_run_at = CASE WHEN %s = 'active' THEN now() ELSE next_run_at END,"
                " updated_by = coalesce(%s, updated_by) WHERE dataset_id = %s",
                (state, reason, state, state, actor, dataset_id),
            )

    def after_run(
        self, dataset_id: UUID, *, next_run_at: datetime | None, cursor: Any, reset_failures: bool,
        reconciled: bool = False, retained: bool = False,
    ) -> None:  # fmt: skip
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.sync_config SET cursor_value = coalesce(%s, cursor_value),"
                " next_run_at = coalesce(%s, next_run_at),"
                " consecutive_failures = CASE WHEN %s THEN 0 ELSE consecutive_failures END,"
                " last_reconcile_at = CASE WHEN %s THEN now() ELSE last_reconcile_at END,"
                " last_retention_at = CASE WHEN %s THEN now() ELSE last_retention_at END"
                " WHERE dataset_id = %s",
                (
                    Jsonb(cursor) if cursor is not None else None,
                    next_run_at,
                    reset_failures,
                    reconciled,
                    retained,
                    dataset_id,
                ),
            )

    def record_cursor(self, dataset_id: UUID, cursor: Any) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.sync_config SET cursor_value = %s WHERE dataset_id = %s",
                (Jsonb(cursor), dataset_id),
            )

    def failure(self, dataset_id: UUID, delays: tuple[int, ...], limit: int) -> tuple[int, bool]:
        """Count one failure; returns (failures, blocked)."""
        with self._connect() as c:
            row = c.execute(
                f"UPDATE {S}.sync_config SET consecutive_failures = consecutive_failures + 1"
                " WHERE dataset_id = %s RETURNING consecutive_failures",
                (dataset_id,),
            ).fetchone()
            failures = int(row["consecutive_failures"]) if row else 0
            if failures > limit:
                c.execute(
                    f"UPDATE {S}.sync_config SET state = 'blocked', state_reason = 'repeated_failure' WHERE dataset_id = %s",
                    (dataset_id,),
                )
                return failures, True
            delay = delays[min(failures, len(delays)) - 1]
            c.execute(
                f"UPDATE {S}.sync_config SET next_run_at = now() + %s * interval '1 second' WHERE dataset_id = %s",
                (delay, dataset_id),
            )
        return failures, False

    def due(self) -> list[dict[str, Any]]:
        with self._connect() as c:
            return c.execute(
                f"SELECT c.*, d.source_id FROM {S}.sync_config c JOIN {S}.datasets d ON d.id = c.dataset_id"
                f" JOIN {S}.source_storage_consent k ON k.source_id = d.source_id AND k.allowed"
                " WHERE c.state = 'active' AND c.next_run_at <= now() AND NOT EXISTS"
                f" (SELECT 1 FROM {S}.sync_runs r WHERE r.dataset_id = c.dataset_id AND r.state IN ('queued','running'))"
                " ORDER BY c.next_run_at LIMIT 50"
            ).fetchall()

    def retention_due(self) -> list[dict[str, Any]]:
        with self._connect() as c:
            return c.execute(
                f"SELECT c.dataset_id, c.retention_days FROM {S}.sync_config c WHERE c.retention_mode = 'days'"
                " AND (c.last_retention_at IS NULL OR c.last_retention_at < now() - interval '1 day')"
            ).fetchall()

    # -- runs -------------------------------------------------------------------------------
    def enqueue(
        self, dataset_id: UUID, source_id: UUID, kind: str, actor: UUID | None
    ) -> dict[str, Any]:
        try:
            with self._connect() as c:
                row = c.execute(
                    f"INSERT INTO {S}.sync_runs (id, dataset_id, source_id, kind, state, requested_by)"
                    f" VALUES (%s,%s,%s,%s,'queued',%s) RETURNING {RUN}",
                    (uuid4(), dataset_id, source_id, kind, actor),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise DatasetError("sync_run_already_open") from None
        assert row is not None
        return row

    def claim(self) -> dict[str, Any] | None:
        """Start the oldest queued run whose data source has no running sync."""
        with self._connect() as c:
            candidates = c.execute(
                f"SELECT id FROM {S}.sync_runs q WHERE q.state = 'queued' AND NOT EXISTS"
                f" (SELECT 1 FROM {S}.sync_runs r WHERE r.source_id = q.source_id AND r.state = 'running')"
                " ORDER BY q.created_at, q.id LIMIT 5"
            ).fetchall()
        for candidate in candidates:
            try:
                with self._connect() as c:
                    row = c.execute(
                        f"UPDATE {S}.sync_runs SET state = 'running', started_at = now(), heartbeat_at = now()"
                        f" WHERE id = %s AND state = 'queued' RETURNING {RUN}",
                        (candidate["id"],),
                    ).fetchone()
                if row is not None:
                    return row
            except psycopg.errors.UniqueViolation:
                continue
        return None

    def beat(
        self, run_id: UUID, rows_read: int | None = None, rows_written: int | None = None
    ) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.sync_runs SET heartbeat_at = now(), rows_read = coalesce(%s, rows_read),"
                " rows_written = coalesce(%s, rows_written) WHERE id = %s AND state = 'running'",
                (rows_read, rows_written, run_id),
            )

    def finish(self, run_id: UUID, state: str, **values: Any) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.sync_runs SET state = %s, finished_at = now(), rows_read = %s,"
                " rows_written = %s, rows_rejected = %s, rejected_reasons = %s, cursor_before = %s,"
                " cursor_after = %s, data_as_of = %s, schema_check = %s, error_code = %s"
                " WHERE id = %s AND state IN ('queued','running')",
                (state, values.get("rows_read", 0), values.get("rows_written", 0), values.get("rows_rejected", 0),
                 Jsonb(values.get("rejected_reasons", {})), Jsonb(values.get("cursor_before")),
                 Jsonb(values.get("cursor_after")), values.get("data_as_of"),
                 Jsonb(values.get("schema_check")), values.get("error_code"), run_id),
            )  # fmt: skip

    def run(self, run_id: UUID) -> dict[str, Any]:
        with self._connect() as c:
            row = c.execute(f"SELECT {RUN} FROM {S}.sync_runs WHERE id = %s", (run_id,)).fetchone()
        if row is None:
            raise DatasetError("sync_run_not_found", 404)
        return row

    def latest_completed_run(self, dataset_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"SELECT {RUN} FROM {S}.sync_runs WHERE dataset_id = %s AND state = 'completed'"
                " ORDER BY created_at DESC, id LIMIT 1",
                (dataset_id,),
            ).fetchone()

    def runs(self, dataset_id: UUID, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
        with self._connect() as c:
            return c.execute(
                f"SELECT {RUN} FROM {S}.sync_runs WHERE dataset_id = %s ORDER BY created_at DESC, id"
                " LIMIT %s OFFSET %s",
                (dataset_id, limit, offset),
            ).fetchall()

    def recover_interrupted(self, max_age_seconds: int = 120) -> list[UUID]:
        with self._connect() as c:
            rows = c.execute(
                f"UPDATE {S}.sync_runs SET state = 'failed', error_code = 'interrupted', finished_at = now()"
                " WHERE state = 'running' AND coalesce(heartbeat_at, started_at) < now() - %s * interval '1 second'"
                " RETURNING dataset_id",
                (max_age_seconds,),
            ).fetchall()
        return [row["dataset_id"] for row in rows]
