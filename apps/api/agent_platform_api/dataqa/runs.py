# ruff: noqa: E501
"""Draft requests and accuracy-test runs of 问数 models (platform DB)."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.datasets.domain import DatasetError

S = "platform_dataqa"
EXPLORE = (
    "id, business_id, draft, version_id, question, state, requested_by, created_at,"
    " heartbeat_at, finished_at, result, raw_output, validation_errors, error_code"
)
DRAFT = (
    "id, business_id, revision, state, requested_by, created_at, heartbeat_at, finished_at,"
    " result, raw_output, validation_errors, error_code"
)
RUN = (
    "id, business_id, version_id, state, requested_by, created_at, heartbeat_at, finished_at,"
    " selection_accuracy, numeric_ok, permission_ok, permission_detail, model, error_code"
)


class QaRuns:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._dsn, row_factory=dict_row)

    # -- draft requests ---------------------------------------------------------------------
    def enqueue_draft(self, business_id: UUID, revision: int, actor: UUID) -> dict[str, Any]:
        try:
            with self._connect() as c:
                row = c.execute(
                    f"INSERT INTO {S}.draft_request (id, business_id, revision, state, requested_by)"
                    f" VALUES (%s,%s,%s,'queued',%s) RETURNING {DRAFT}",
                    (uuid4(), business_id, revision, actor),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise DatasetError("job_already_open") from None
        assert row is not None
        return row

    def latest_draft(self, business_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"SELECT {DRAFT} FROM {S}.draft_request WHERE business_id = %s"
                " ORDER BY created_at DESC, id LIMIT 1",
                (business_id,),
            ).fetchone()

    def claim_draft(self) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"UPDATE {S}.draft_request SET state = 'running', heartbeat_at = now() WHERE id = ("
                f" SELECT id FROM {S}.draft_request WHERE state = 'queued'"
                " ORDER BY created_at, id FOR UPDATE SKIP LOCKED LIMIT 1)"
                f" RETURNING {DRAFT}"
            ).fetchone()

    def beat_draft(self, request_id: UUID) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.draft_request SET heartbeat_at = now() WHERE id = %s AND state = 'running'",
                (request_id,),
            )

    def finish_draft(
        self, request_id: UUID, state: str, *, result: Any = None, raw: Any = None,
        errors: Any = None, code: str | None = None,
    ) -> None:  # fmt: skip
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.draft_request SET state = %s, result = %s, raw_output = %s,"
                " validation_errors = %s, error_code = %s, finished_at = now()"
                " WHERE id = %s AND state = 'running'",
                (state, Jsonb(result) if result is not None else None,
                 Jsonb(raw) if raw is not None else None,
                 Jsonb(errors) if errors is not None else None, code, request_id),
            )  # fmt: skip

    def draft(self, request_id: UUID) -> dict[str, Any]:
        with self._connect() as c:
            row = c.execute(
                f"SELECT {DRAFT} FROM {S}.draft_request WHERE id = %s", (request_id,)
            ).fetchone()
        if row is None:
            raise DatasetError("job_not_found", 404)
        return row

    # -- AI-assisted explore requests ---------------------------------------------------------
    def enqueue_explore(
        self, business_id: UUID, version_id: UUID | None, question: str, actor: UUID
    ) -> dict[str, Any]:
        try:
            with self._connect() as c:
                row = c.execute(
                    f"INSERT INTO {S}.explore_request (id, business_id, draft, version_id, question,"
                    f" state, requested_by) VALUES (%s,%s,%s,%s,%s,'queued',%s) RETURNING {EXPLORE}",
                    (uuid4(), business_id, version_id is None, version_id, question, actor),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise DatasetError("job_already_open") from None
        assert row is not None
        return row

    def latest_explore(self, business_id: UUID, actor: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"SELECT {EXPLORE} FROM {S}.explore_request WHERE business_id = %s AND requested_by = %s"
                " ORDER BY created_at DESC, id LIMIT 1",
                (business_id, actor),
            ).fetchone()

    def claim_explore(self) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"UPDATE {S}.explore_request SET state = 'running', heartbeat_at = now() WHERE id = ("
                f" SELECT id FROM {S}.explore_request WHERE state = 'queued'"
                " ORDER BY created_at, id FOR UPDATE SKIP LOCKED LIMIT 1)"
                f" RETURNING {EXPLORE}"
            ).fetchone()

    def beat_explore(self, request_id: UUID) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.explore_request SET heartbeat_at = now() WHERE id = %s AND state = 'running'",
                (request_id,),
            )

    def finish_explore(
        self, request_id: UUID, state: str, *, result: Any = None, raw: Any = None,
        errors: Any = None, code: str | None = None,
    ) -> None:  # fmt: skip
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.explore_request SET state = %s, result = %s, raw_output = %s,"
                " validation_errors = %s, error_code = %s, finished_at = now()"
                " WHERE id = %s AND state = 'running'",
                (state, Jsonb(result) if result is not None else None,
                 Jsonb(raw) if raw is not None else None,
                 Jsonb(errors) if errors is not None else None, code, request_id),
            )  # fmt: skip

    def explore_request(self, request_id: UUID) -> dict[str, Any]:
        with self._connect() as c:
            row = c.execute(
                f"SELECT {EXPLORE} FROM {S}.explore_request WHERE id = %s", (request_id,)
            ).fetchone()
        if row is None:
            raise DatasetError("job_not_found", 404)
        return row

    # -- evaluation runs --------------------------------------------------------------------
    def enqueue_evaluation(
        self, business_id: UUID, version_id: UUID, actor: UUID
    ) -> dict[str, Any]:
        try:
            with self._connect() as c:
                row = c.execute(
                    f"INSERT INTO {S}.evaluation_run (id, business_id, version_id, state, requested_by)"
                    f" VALUES (%s,%s,%s,'queued',%s) RETURNING {RUN}",
                    (uuid4(), business_id, version_id, actor),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise DatasetError("job_already_open") from None
        assert row is not None
        return row

    def claim_evaluation(self) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"UPDATE {S}.evaluation_run SET state = 'running', heartbeat_at = now() WHERE id = ("
                f" SELECT id FROM {S}.evaluation_run WHERE state = 'queued'"
                " ORDER BY created_at, id FOR UPDATE SKIP LOCKED LIMIT 1)"
                f" RETURNING {RUN}"
            ).fetchone()

    def beat_evaluation(self, run_id: UUID) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.evaluation_run SET heartbeat_at = now() WHERE id = %s AND state = 'running'",
                (run_id,),
            )

    def finish_evaluation(
        self, run_id: UUID, *, accuracy: float, numeric_ok: bool, permission_ok: bool,
        permission_detail: list[str], model: Any, cases: list[dict[str, Any]],
    ) -> None:  # fmt: skip
        with self._connect() as c:
            for position, case in enumerate(cases):
                c.execute(
                    f"INSERT INTO {S}.evaluation_case (run_id, position, question, negative,"
                    " selection_ok, numeric_ok, detail, chosen) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (run_id, position, case["question"], case["negative"], case["selection_ok"],
                     case["numeric_ok"], case["detail"],
                     Jsonb(case["chosen"]) if case["chosen"] is not None else None),
                )  # fmt: skip
            c.execute(
                f"UPDATE {S}.evaluation_run SET state = 'completed', selection_accuracy = %s,"
                " numeric_ok = %s, permission_ok = %s, permission_detail = %s, model = %s,"
                " finished_at = now() WHERE id = %s AND state = 'running'",
                (
                    accuracy,
                    numeric_ok,
                    permission_ok,
                    Jsonb(permission_detail),
                    Jsonb(model),
                    run_id,
                ),
            )

    def fail_evaluation(self, run_id: UUID, code: str) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {S}.evaluation_run SET state = 'failed', error_code = %s, finished_at = now()"
                " WHERE id = %s AND state IN ('queued','running')",
                (code, run_id),
            )

    def latest_evaluation(self, version_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            run = c.execute(
                f"SELECT {RUN} FROM {S}.evaluation_run WHERE version_id = %s"
                " ORDER BY created_at DESC, id LIMIT 1",
                (version_id,),
            ).fetchone()
            if run is None:
                return None
            run["cases"] = c.execute(
                f"SELECT position, question, negative, selection_ok, numeric_ok, detail, chosen"
                f" FROM {S}.evaluation_case WHERE run_id = %s ORDER BY position",
                (run["id"],),
            ).fetchall()
        return run

    def latest_completed(self, version_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"SELECT {RUN} FROM {S}.evaluation_run WHERE version_id = %s AND state = 'completed'"
                " ORDER BY created_at DESC, id LIMIT 1",
                (version_id,),
            ).fetchone()

    def recover(self, max_age_seconds: int = 120) -> int:
        """Running work without a recent heartbeat is failed as interrupted."""
        total = 0
        with self._connect() as c:
            for table, extra in (
                ("draft_request", ""),
                ("evaluation_run", ""),
                ("explore_request", ""),
            ):
                total += c.execute(
                    f"UPDATE {S}.{table} SET state = 'failed', error_code = 'interrupted',"
                    " finished_at = now() WHERE state = 'running' AND coalesce(heartbeat_at, created_at)"
                    " < now() - %s * interval '1 second'" + extra,
                    (max_age_seconds,),
                ).rowcount
        return total
