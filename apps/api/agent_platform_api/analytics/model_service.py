"""Draft, freeze, publish and evidence of a Business's process analytics model (platform DB)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from .execution import AnalyticsError, ProcessAnalytics, PublishedModel
from .model_schema import (
    ModelContent,
    content_hash,
    coverage_issues,
    structural_issues,
    to_process_query,
)
from .semantic import FieldDef, build_engine

SCHEMA = "platform_process_analytics"
HEARTBEAT_SECONDS = 10
HEARTBEAT_STALE_SECONDS = 60


class ModelError(Exception):
    def __init__(self, code: str, status: int = 422, issues: list[str] | None = None) -> None:
        super().__init__(code)
        self.code, self.status, self.issues = code, status, issues or []


@dataclass(frozen=True)
class Draft:
    revision: int
    content: ModelContent
    updated_at: datetime | None


@dataclass(frozen=True)
class Version:
    id: UUID
    business_id: UUID
    number: int
    content: ModelContent
    content_hash: str
    created_at: datetime


@dataclass(frozen=True)
class Run:
    id: UUID
    business_id: UUID
    version_id: UUID
    content_hash: str
    model_registry_id: UUID | None
    model_registry_version: str | None
    state: str
    selection_accuracy: float | None
    numeric_ok: bool | None
    permission_ok: bool | None
    coverage_ok: bool | None
    passed: bool | None
    error_code: str | None
    created_at: datetime
    finished_at: datetime | None


_RUN = (
    "id, business_id, version_id, content_hash, model_registry_id, model_registry_version, state,"
    " selection_accuracy, numeric_ok, permission_ok, coverage_ok, passed, error_code, created_at,"
    " finished_at"
)


def _run(row: tuple[Any, ...]) -> Run:
    values = list(row)
    if values[7] is not None:
        values[7] = float(values[7])
    return Run(*values)


class ModelRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _connect(self) -> psycopg.Connection[tuple[Any, ...]]:
        return psycopg.connect(self._dsn)

    def draft(self, business_id: UUID) -> Draft:
        with self._connect() as c:
            row = c.execute(
                f"SELECT revision, content, updated_at FROM {SCHEMA}.model_draft"
                " WHERE business_id = %s",
                (business_id,),
            ).fetchone()
        if row is None:
            return Draft(0, ModelContent(), None)
        return Draft(row[0], ModelContent.model_validate(row[1]), row[2])

    def save(self, business_id: UUID, expected: int, content: ModelContent, actor: UUID) -> Draft:
        payload = Jsonb(content.model_dump(mode="json"))
        with self._connect() as c:
            if expected == 0:
                row = c.execute(
                    f"INSERT INTO {SCHEMA}.model_draft (business_id, revision, content, updated_by)"
                    " VALUES (%s, 1, %s, %s) ON CONFLICT DO NOTHING"
                    " RETURNING revision, updated_at",
                    (business_id, payload, actor),
                ).fetchone()
            else:
                row = c.execute(
                    f"UPDATE {SCHEMA}.model_draft SET revision = revision + 1, content = %s,"
                    " updated_by = %s, updated_at = now() WHERE business_id = %s AND revision = %s"
                    " RETURNING revision, updated_at",
                    (payload, actor, business_id, expected),
                ).fetchone()
        if row is None:
            raise ModelError("model_revision_conflict", 409)
        return Draft(row[0], content, row[1])

    def freeze(self, business_id: UUID, content: ModelContent, actor: UUID) -> Version:
        identity = uuid4()
        with self._connect() as c:
            number = c.execute(
                f"SELECT coalesce(max(number), 0) + 1 FROM {SCHEMA}.model_version"
                " WHERE business_id = %s",
                (business_id,),
            ).fetchone()
            assert number is not None
            digest = content_hash(content)
            row = c.execute(
                f"INSERT INTO {SCHEMA}.model_version"
                " (id, business_id, number, content, content_hash, created_by)"
                " VALUES (%s,%s,%s,%s,%s,%s) RETURNING created_at",
                (
                    identity,
                    business_id,
                    number[0],
                    Jsonb(content.model_dump(mode="json")),
                    digest,
                    actor,
                ),
            ).fetchone()
        assert row is not None
        return Version(identity, business_id, number[0], content, digest, row[0])

    def versions(self, business_id: UUID) -> list[Version]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT id, business_id, number, content, content_hash, created_at"
                f" FROM {SCHEMA}.model_version WHERE business_id = %s ORDER BY number DESC",
                (business_id,),
            ).fetchall()
        return [
            Version(r[0], r[1], r[2], ModelContent.model_validate(r[3]), r[4], r[5]) for r in rows
        ]

    def version(self, business_id: UUID, version_id: UUID) -> Version | None:
        return next((v for v in self.versions(business_id) if v.id == version_id), None)

    def published_id(self, business_id: UUID) -> UUID | None:
        with self._connect() as c:
            row = c.execute(
                f"SELECT version_id FROM {SCHEMA}.model_publication WHERE business_id = %s",
                (business_id,),
            ).fetchone()
        return None if row is None else row[0]

    def publish(self, business_id: UUID, version_id: UUID, actor: UUID) -> None:
        with self._connect() as c:
            c.execute(
                f"INSERT INTO {SCHEMA}.model_publication"
                " (business_id, version_id, revision, published_by) VALUES (%s,%s,1,%s)"
                " ON CONFLICT (business_id) DO UPDATE SET version_id = EXCLUDED.version_id,"
                f" revision = {SCHEMA}.model_publication.revision + 1,"
                " published_by = EXCLUDED.published_by, published_at = now()",
                (business_id, version_id, actor),
            )

    def create_run(
        self,
        version: Version,
        actor: UUID,
        registry: tuple[UUID | None, str | None],
        restricted_user: UUID | None = None,
    ) -> Run:
        identity = uuid4()
        self.interrupt_stale_runs()
        try:
            row = self._insert_run(identity, version, actor, registry, restricted_user)
        except psycopg.errors.UniqueViolation as error:
            raise ModelError("evaluation_in_progress", 409) from error
        assert row is not None
        return _run(row)

    def _insert_run(
        self,
        identity: UUID,
        version: Version,
        actor: UUID,
        registry: tuple[UUID | None, str | None],
        restricted_user: UUID | None,
    ) -> tuple[Any, ...] | None:
        with self._connect() as c:
            return c.execute(
                f"INSERT INTO {SCHEMA}.evaluation_run (id, business_id, version_id, content_hash,"
                " model_registry_id, model_registry_version, state, requested_by,"
                " restricted_user_id)"
                f" VALUES (%s,%s,%s,%s,%s,%s,'queued',%s,%s) RETURNING {_RUN}",
                (
                    identity,
                    version.business_id,
                    version.id,
                    version.content_hash,
                    *registry,
                    actor,
                    restricted_user,
                ),
            ).fetchone()

    def queued_runs(self, limit: int = 5) -> list[tuple[UUID, UUID, UUID | None]]:
        """(run id, requester, restricted user) of runs waiting for a worker, oldest first."""
        with self._connect() as c:
            rows = c.execute(
                f"SELECT id, requested_by, restricted_user_id FROM {SCHEMA}.evaluation_run"
                " WHERE state = 'queued' ORDER BY created_at LIMIT %s",
                (limit,),
            ).fetchall()
        return [(r[0], r[1], r[2]) for r in rows]

    # -- draft requests ------------------------------------------------------------------------
    def create_draft_request(self, business_id: UUID, actor: UUID) -> UUID:
        identity = uuid4()
        self.interrupt_stale_runs()
        try:
            with self._connect() as c:
                c.execute(
                    f"INSERT INTO {SCHEMA}.draft_request (id, business_id, requested_by, state)"
                    " VALUES (%s,%s,%s,'queued')",
                    (identity, business_id, actor),
                )
        except psycopg.errors.UniqueViolation as error:
            raise ModelError("draft_in_progress", 409) from error
        return identity

    def draft_request(self, identity: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT id, business_id, requested_by, state, proposal, error_code, created_at,"
                f" finished_at, raw_output, validation_errors FROM {SCHEMA}.draft_request"
                " WHERE id = %s",
                (identity,),
            ).fetchone()
        if row is None:
            return None
        keys = (
            "id",
            "business_id",
            "requested_by",
            "state",
            "proposal",
            "error_code",
            "created_at",
            "finished_at",
            "raw_output",
            "validation_errors",
        )
        return dict(zip(keys, row, strict=True))

    def queued_draft_requests(self, limit: int = 5) -> list[tuple[UUID, UUID, UUID]]:
        with self._connect() as c:
            rows = c.execute(
                f"SELECT id, business_id, requested_by FROM {SCHEMA}.draft_request"
                " WHERE state = 'queued' ORDER BY created_at LIMIT %s",
                (limit,),
            ).fetchall()
        return [(r[0], r[1], r[2]) for r in rows]

    def start_draft_request(self, identity: UUID) -> bool:
        with self._connect() as c:
            return bool(
                c.execute(
                    f"UPDATE {SCHEMA}.draft_request SET state = 'running', heartbeat_at = now()"
                    " WHERE id = %s AND state = 'queued'",
                    (identity,),
                ).rowcount
            )

    def beat_draft_request(self, identity: UUID) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {SCHEMA}.draft_request SET heartbeat_at = now()"
                " WHERE id = %s AND state IN ('queued', 'running')",
                (identity,),
            )

    def finish_draft_request(self, identity: UUID, proposal: dict[str, Any]) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {SCHEMA}.draft_request SET state = 'completed', proposal = %s,"
                " finished_at = now() WHERE id = %s",
                (Jsonb(proposal), identity),
            )

    def fail_draft_request(
        self,
        identity: UUID,
        code: str,
        raw_output: dict[str, Any] | None = None,
        validation_errors: list[str] | None = None,
    ) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {SCHEMA}.draft_request SET state = 'failed', error_code = %s,"
                " raw_output = %s, validation_errors = %s, finished_at = now() WHERE id = %s",
                (
                    code[:80],
                    Jsonb(raw_output) if raw_output is not None else None,
                    Jsonb(validation_errors) if validation_errors is not None else None,
                    identity,
                ),
            )

    def interrupt_stale_runs(self, max_age_seconds: int = HEARTBEAT_STALE_SECONDS) -> int:
        """Open runs whose heartbeat stopped (or that never started beating) cannot finish."""
        total = 0
        for table in ("evaluation_run", "draft_request"):
            try:
                with self._connect() as c:
                    total += c.execute(
                        f"UPDATE {SCHEMA}.{table} SET state = 'failed',"
                        " error_code = 'interrupted', finished_at = now()"
                        " WHERE state IN ('queued', 'running')"
                        " AND coalesce(heartbeat_at, created_at)"
                        " < now() - %s * interval '1 second'",
                        (max_age_seconds,),
                    ).rowcount
            except psycopg.errors.UndefinedTable:
                continue
        return total

    def start_run(self, run_id: UUID) -> bool:
        """Claim a queued run; False when another worker already did."""
        with self._connect() as c:
            return bool(
                c.execute(
                    f"UPDATE {SCHEMA}.evaluation_run SET state = 'running', heartbeat_at = now()"
                    " WHERE id = %s AND state = 'queued'",
                    (run_id,),
                ).rowcount
            )

    def beat(self, run_id: UUID) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {SCHEMA}.evaluation_run SET heartbeat_at = now()"
                " WHERE id = %s AND state IN ('queued', 'running')",
                (run_id,),
            )

    def finish_run(
        self,
        run_id: UUID,
        *,
        accuracy: float,
        numeric_ok: bool,
        permission_ok: bool,
        coverage_ok: bool,
        passed: bool,
        cases: list[dict[str, Any]],
    ) -> None:
        with self._connect() as c:
            for case in cases:
                c.execute(
                    f"INSERT INTO {SCHEMA}.evaluation_case_result"
                    " (run_id, example_id, negative, selection_ok, numeric_ok, selection, detail)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (
                        run_id,
                        case["example_id"],
                        case["negative"],
                        case["selection_ok"],
                        case["numeric_ok"],
                        Jsonb(case["selection"]) if case["selection"] is not None else None,
                        case["detail"],
                    ),
                )
            c.execute(
                f"UPDATE {SCHEMA}.evaluation_run SET state = 'completed', selection_accuracy = %s,"
                " numeric_ok = %s, permission_ok = %s, coverage_ok = %s, passed = %s,"
                " finished_at = now() WHERE id = %s",
                (accuracy, numeric_ok, permission_ok, coverage_ok, passed, run_id),
            )

    def fail_run(self, run_id: UUID, code: str) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {SCHEMA}.evaluation_run SET state = 'failed', error_code = %s,"
                " finished_at = now() WHERE id = %s",
                (code[:80], run_id),
            )

    def run(self, run_id: UUID) -> Run | None:
        with self._connect() as c:
            row = c.execute(
                f"SELECT {_RUN} FROM {SCHEMA}.evaluation_run WHERE id = %s", (run_id,)
            ).fetchone()
        return None if row is None else _run(row)

    def runs(self, business_id: UUID, version_id: UUID) -> list[Run]:
        with self._connect() as c:
            rows = c.execute(
                f"SELECT {_RUN} FROM {SCHEMA}.evaluation_run"
                " WHERE business_id = %s AND version_id = %s ORDER BY created_at DESC",
                (business_id, version_id),
            ).fetchall()
        return [_run(r) for r in rows]

    def cases(self, run_id: UUID) -> list[dict[str, Any]]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT example_id, negative, selection_ok, numeric_ok, selection, detail"
                f" FROM {SCHEMA}.evaluation_case_result WHERE run_id = %s ORDER BY example_id",
                (run_id,),
            ).fetchall()
        keys = ("example_id", "negative", "selection_ok", "numeric_ok", "selection", "detail")
        return [dict(zip(keys, r, strict=True)) for r in rows]


class AnalyticsModelService:
    """Rules of the analytics model lifecycle; transport and authorization live elsewhere."""

    def __init__(
        self,
        repository: ModelRepository,
        analytics: ProcessAnalytics,
        registry: Callable[[], tuple[UUID | None, str | None]] = lambda: (None, None),
    ) -> None:
        self.repository, self.analytics, self._registry = repository, analytics, registry

    # -- runtime -------------------------------------------------------------------------------
    def published(self, business_id: UUID) -> PublishedModel | None:
        """Latest published version, or None: the standard metrics then stand alone."""
        identity = self.repository.published_id(business_id)
        if identity is None:
            return None
        version = self.repository.version(business_id, identity)
        if version is None:
            return None
        return PublishedModel(version.id, version.content, version.content_hash)

    # -- draft ---------------------------------------------------------------------------------
    def save_draft(
        self, business_id: UUID, expected: int, content: ModelContent, actor: UUID
    ) -> Draft:
        return self.repository.save(business_id, expected, content, actor)

    def field_types(self, business_id: UUID) -> tuple[dict[str, str], list[FieldDef]]:
        try:
            catalog = self.analytics.load_catalog(business_id)
        except AnalyticsError as error:
            raise ModelError(error.code, error.status) from error
        return {f.field_id: f.field_type for f in catalog.fields}, list(catalog.fields)

    # -- freeze --------------------------------------------------------------------------------
    def validate(self, business_id: UUID, content: ModelContent) -> list[str]:
        """Every problem that blocks freezing: references, MetricFlow validation, and an
        executable expected selection for each example."""
        types, fields = self.field_types(business_id)
        issues = structural_issues(content, types)
        if issues:
            return issues
        try:
            catalog = self.analytics.load_catalog(business_id)
            build_engine(business_id, fields, content, catalog.node_limits, catalog.process_limit)
        except Exception as error:  # noqa: BLE001 - any manifest problem blocks freezing
            return [f"manifest_invalid:{type(error).__name__}"]
        published = PublishedModel(UUID(int=0), content, content_hash(content))
        scope = self.analytics.administrator_scope(business_id)
        import datetime as dt

        today = dt.date.today()
        for example in content.examples:
            if example.expected is None:
                continue
            try:
                self.analytics.execute(scope, to_process_query(example.expected, today), published)
            except (AnalyticsError, ValueError):
                issues.append(f"example_not_executable:{example.id}")
        return issues

    def freeze(self, business_id: UUID, expected_revision: int, actor: UUID) -> Version:
        draft = self.repository.draft(business_id)
        if draft.revision != expected_revision or draft.revision == 0:
            raise ModelError("model_revision_conflict", 409)
        issues = self.validate(business_id, draft.content)
        if issues:
            raise ModelError("model_invalid", 422, issues)
        return self.repository.freeze(business_id, draft.content, actor)

    # -- publish -------------------------------------------------------------------------------
    def passing_run(self, version: Version) -> Run | None:
        """Evidence bound to the version hash and to the model currently registered for tests."""
        current = self._registry()
        for run in self.repository.runs(version.business_id, version.id):
            if (
                run.state == "completed"
                and run.passed is True
                and run.content_hash == version.content_hash
                and (run.model_registry_id, run.model_registry_version) == current
            ):
                return run
        return None

    def publish(self, business_id: UUID, version_id: UUID, actor: UUID) -> None:
        version = self.repository.version(business_id, version_id)
        if version is None:
            raise ModelError("model_version_not_found", 404)
        if coverage_issues(version.content):
            raise ModelError("evaluation_required", 409, coverage_issues(version.content))
        if self.passing_run(version) is None:
            raise ModelError("evaluation_required", 409)
        self.repository.publish(business_id, version_id, actor)
