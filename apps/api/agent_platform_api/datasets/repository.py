"""PostgreSQL storage of datasets, revisions, structure snapshots and jobs."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.errors import CrossTenantReferenceError
from agent_platform_api.authorization.tenancy import creation_tenant, view_ids

from .domain import (
    SOURCE_KIND,
    Dataset,
    DatasetDefinition,
    DatasetError,
    DatasetJob,
    DatasetRevision,
    StructureSnapshot,
)

SCHEMA = "platform_dataset"
_DATASET = (
    "id, tenant_id, name, description, source_id, binding_id, binding_revision, kind, locator,"
    " current_revision, created_by, created_at, updated_at, archived_at"
)
_JOB = (
    "id, tenant_id, dataset_id, source_id, binding_id, binding_revision, kind, state, request,"
    " result, error_code, requested_by, created_at, heartbeat_at, finished_at, raw_output,"
    " validation_errors"
)


class PostgresDatasetRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._dsn, row_factory=dict_row)

    # -- datasets ---------------------------------------------------------------------------
    def create(
        self,
        *,
        name: str,
        description: str,
        source_id: UUID,
        binding_id: UUID,
        binding_revision: int,
        kind: str,
        locator: dict[str, Any],
        actor: UUID,
    ) -> Dataset:
        tenant = creation_tenant()
        with self._connect() as c:
            source = c.execute(
                "SELECT tenant_id FROM platform_integration.sources WHERE id = %s", (source_id,)
            ).fetchone()
            if source is None:
                raise DatasetError("source_not_found", 404)
            if source["tenant_id"] != tenant:
                raise CrossTenantReferenceError()
            binding = c.execute(
                "SELECT payload FROM platform_integration.bindings WHERE id = %s AND revision = %s"
                " AND source_id = %s",
                (binding_id, binding_revision, source_id),
            ).fetchone()
            if binding is None:
                raise DatasetError("binding_not_found", 404)
            wanted = SOURCE_KIND[kind]
            if (
                binding["payload"].get("kind") != wanted
                or binding["payload"].get("environment") != "TEST"
            ):
                raise DatasetError("binding_kind_mismatch", 422)
            row = c.execute(
                f"INSERT INTO {SCHEMA}.datasets (id, tenant_id, name, description, source_id,"
                " binding_id, binding_revision, kind, locator, created_by)"
                f" VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {_DATASET}",
                (
                    uuid4(),
                    tenant,
                    name,
                    description,
                    source_id,
                    binding_id,
                    binding_revision,
                    kind,
                    Jsonb(locator),
                    actor,
                ),
            ).fetchone()
        assert row is not None
        return Dataset.model_validate(row)

    def get(self, dataset_id: UUID) -> Dataset:
        with self._connect() as c:
            row = c.execute(
                f"SELECT {_DATASET} FROM {SCHEMA}.datasets WHERE id = %s", (dataset_id,)
            ).fetchone()
        if row is None:
            raise DatasetError("dataset_not_found", 404)
        return Dataset.model_validate(row)

    def archive(self, dataset_id: UUID) -> Dataset:
        """Hidden from lists and pickers; refused while a business (问数 model) references it."""
        needle = '"dataset_id": "' + str(dataset_id) + '"'
        with self._connect() as c:
            modeled = c.execute(
                "SELECT to_regclass('platform_business.drafts') IS NOT NULL AS present"
            ).fetchone()
            used = (
                modeled
                and modeled["present"]
                and c.execute(
                    "SELECT 1 WHERE EXISTS (SELECT 1 FROM platform_business.drafts"
                    " WHERE strpos(blueprint::text, %s) > 0) OR EXISTS (SELECT 1 FROM"
                    " platform_business.versions WHERE strpos(snapshot::text, %s) > 0)",
                    (needle, needle),
                ).fetchone()
            )
            if used:
                raise DatasetError("dataset_in_use", 409)
            row = c.execute(
                f"UPDATE {SCHEMA}.datasets SET archived_at = coalesce(archived_at, now()),"
                f" updated_at = now() WHERE id = %s RETURNING {_DATASET}",
                (dataset_id,),
            ).fetchone()
            synced = c.execute(
                "SELECT to_regclass('platform_dataset.sync_config') IS NOT NULL AS present"
            ).fetchone()
            if synced and synced["present"]:
                c.execute(
                    "UPDATE platform_dataset.sync_config SET state = 'paused',"
                    " state_reason = 'dataset_archived', updated_at = now() WHERE dataset_id = %s",
                    (dataset_id,),
                )
        if row is None:
            raise DatasetError("dataset_not_found", 404)
        return Dataset.model_validate(row)

    def list_all(self) -> tuple[Dataset, ...]:
        with self._connect() as c:
            rows = c.execute(
                f"SELECT {_DATASET} FROM {SCHEMA}.datasets WHERE archived_at IS NULL"
                " AND (%s::uuid[] IS NULL OR tenant_id = ANY(%s)) ORDER BY created_at, id",
                (view_ids(), view_ids()),
            ).fetchall()
        return tuple(Dataset.model_validate(r) for r in rows)

    # -- revisions --------------------------------------------------------------------------
    def revisions(self, dataset_id: UUID) -> tuple[DatasetRevision, ...]:
        with self._connect() as c:
            rows = c.execute(
                f"SELECT dataset_id, revision, state, definition, created_by, created_at,"
                f" confirmed_at FROM {SCHEMA}.dataset_revisions WHERE dataset_id = %s"
                " ORDER BY revision",
                (dataset_id,),
            ).fetchall()
        return tuple(DatasetRevision.model_validate(r) for r in rows)

    def revision(self, dataset_id: UUID, revision: int) -> DatasetRevision:
        found = [r for r in self.revisions(dataset_id) if r.revision == revision]
        if not found:
            raise DatasetError("revision_not_found", 404)
        return found[0]

    def save_draft(
        self, dataset_id: UUID, expected: int, definition: DatasetDefinition, actor: UUID
    ) -> DatasetRevision:
        """Update the open draft, or open the next draft after a confirmed revision."""
        payload = Jsonb(definition.model_dump(mode="json"))
        with self._connect() as c:
            self._lock(c, dataset_id)
            latest = self._latest(c, dataset_id)
            if latest is None:
                if expected != 0:
                    raise DatasetError("revision_conflict")
                number = 1
            elif latest["revision"] != expected:
                raise DatasetError("revision_conflict")
            elif latest["state"] == "draft":
                c.execute(
                    f"UPDATE {SCHEMA}.dataset_revisions SET definition = %s"
                    " WHERE dataset_id = %s AND revision = %s",
                    (payload, dataset_id, expected),
                )
                c.execute(
                    f"UPDATE {SCHEMA}.datasets SET updated_at = now() WHERE id = %s", (dataset_id,)
                )
                return self._revision(c, dataset_id, expected)
            else:
                number = expected + 1
            c.execute(
                f"INSERT INTO {SCHEMA}.dataset_revisions"
                " (dataset_id, revision, state, definition, created_by)"
                " VALUES (%s,%s,'draft',%s,%s)",
                (dataset_id, number, payload, actor),
            )
            c.execute(
                f"UPDATE {SCHEMA}.datasets SET updated_at = now() WHERE id = %s", (dataset_id,)
            )
            return self._revision(c, dataset_id, number)

    def confirm(self, dataset_id: UUID, expected: int) -> DatasetRevision:
        with self._connect() as c:
            self._lock(c, dataset_id)
            latest = self._latest(c, dataset_id)
            if latest is None or latest["revision"] != expected:
                raise DatasetError("revision_conflict")
            if latest["state"] != "draft":
                raise DatasetError("no_draft_to_confirm")
            c.execute(
                f"UPDATE {SCHEMA}.dataset_revisions SET state = 'confirmed', confirmed_at = now()"
                " WHERE dataset_id = %s AND revision = %s",
                (dataset_id, expected),
            )
            c.execute(
                f"UPDATE {SCHEMA}.datasets SET current_revision = %s, updated_at = now()"
                " WHERE id = %s",
                (expected, dataset_id),
            )
            return self._revision(c, dataset_id, expected)

    def merge_draft(
        self,
        dataset_id: UUID,
        fields: list[dict[str, Any]],
        actor: UUID,
        patch: dict[str, Any] | None = None,
    ) -> bool:
        """Open the first draft from a structure read, or append the fields a draft lacks.
        A latest confirmed revision is left alone. Returns whether a draft changed."""
        with self._connect() as c:
            self._lock(c, dataset_id)
            latest = self._latest(c, dataset_id)
            if latest is not None and latest["state"] == "confirmed":
                return False
            if latest is None:
                definition = DatasetDefinition.model_validate({**(patch or {}), "fields": fields})
                c.execute(
                    f"INSERT INTO {SCHEMA}.dataset_revisions"
                    " (dataset_id, revision, state, definition, created_by)"
                    " VALUES (%s, 1, 'draft', %s, %s)",
                    (dataset_id, Jsonb(definition.model_dump(mode="json")), actor),
                )
                return True
            current = DatasetDefinition.model_validate(latest["definition"])
            known = {f.source_name for f in current.fields}
            added = [f for f in fields if f["source_name"] not in known]
            if not added or len(current.fields) + len(added) > 300:
                return False
            merged = DatasetDefinition.model_validate(
                {
                    **current.model_dump(mode="json"),
                    "fields": [*(f.model_dump(mode="json") for f in current.fields), *added],
                }
            )
            c.execute(
                f"UPDATE {SCHEMA}.dataset_revisions SET definition = %s"
                " WHERE dataset_id = %s AND revision = %s",
                (Jsonb(merged.model_dump(mode="json")), dataset_id, latest["revision"]),
            )
            return True

    def draft_definition(self, dataset_id: UUID) -> DatasetDefinition | None:
        revisions = self.revisions(dataset_id)
        return revisions[-1].definition if revisions and revisions[-1].state == "draft" else None

    @staticmethod
    def _lock(c: psycopg.Connection[dict[str, Any]], dataset_id: UUID) -> None:
        row = c.execute(
            f"SELECT 1 FROM {SCHEMA}.datasets WHERE id = %s FOR UPDATE", (dataset_id,)
        ).fetchone()
        if row is None:
            raise DatasetError("dataset_not_found", 404)

    @staticmethod
    def _latest(c: psycopg.Connection[dict[str, Any]], dataset_id: UUID) -> dict[str, Any] | None:
        return c.execute(
            f"SELECT revision, state, definition FROM {SCHEMA}.dataset_revisions"
            " WHERE dataset_id = %s ORDER BY revision DESC LIMIT 1",
            (dataset_id,),
        ).fetchone()

    @staticmethod
    def _revision(
        c: psycopg.Connection[dict[str, Any]], dataset_id: UUID, revision: int
    ) -> DatasetRevision:
        row = c.execute(
            "SELECT dataset_id, revision, state, definition, created_by, created_at, confirmed_at"
            f" FROM {SCHEMA}.dataset_revisions WHERE dataset_id = %s AND revision = %s",
            (dataset_id, revision),
        ).fetchone()
        assert row is not None
        return DatasetRevision.model_validate(row)

    # -- snapshots --------------------------------------------------------------------------
    def add_snapshot(
        self, dataset_id: UUID, source: str, content: dict[str, Any]
    ) -> StructureSnapshot:
        with self._connect() as c:
            row = c.execute(
                f"INSERT INTO {SCHEMA}.structure_snapshots (id, dataset_id, source, content)"
                " VALUES (%s,%s,%s,%s) RETURNING id, dataset_id, read_at, source, content",
                (uuid4(), dataset_id, source, Jsonb(content)),
            ).fetchone()
        assert row is not None
        return StructureSnapshot.model_validate(row)

    def latest_snapshot(self, dataset_id: UUID) -> StructureSnapshot | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT id, dataset_id, read_at, source, content"
                f" FROM {SCHEMA}.structure_snapshots WHERE dataset_id = %s"
                " ORDER BY read_at DESC, id LIMIT 1",
                (dataset_id,),
            ).fetchone()
        return StructureSnapshot.model_validate(row) if row else None

    # -- jobs -------------------------------------------------------------------------------
    def enqueue(
        self,
        *,
        kind: str,
        tenant_id: UUID,
        dataset_id: UUID | None,
        source_id: UUID,
        binding_id: UUID,
        binding_revision: int,
        request: dict[str, Any],
        actor: UUID,
    ) -> DatasetJob:
        try:
            with self._connect() as c:
                row = c.execute(
                    f"INSERT INTO {SCHEMA}.dataset_jobs (id, tenant_id, dataset_id, source_id,"
                    " binding_id, binding_revision, kind, state, request, requested_by)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,'queued',%s,%s)"
                    f" RETURNING {_JOB}",
                    (
                        uuid4(),
                        tenant_id,
                        dataset_id,
                        source_id,
                        binding_id,
                        binding_revision,
                        kind,
                        Jsonb(request),
                        actor,
                    ),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise DatasetError("job_already_open") from None
        assert row is not None
        return DatasetJob.model_validate(row)

    def source_binding(
        self, source_id: UUID, binding_id: UUID, binding_revision: int
    ) -> tuple[UUID, str]:
        """(tenant of the data source, binding kind) of a TEST binding of that source."""
        with self._connect() as c:
            row = c.execute(
                "SELECT s.tenant_id, b.payload->>'kind' AS kind, b.environment"
                " FROM platform_integration.sources s JOIN platform_integration.bindings b"
                " ON b.source_id = s.id WHERE s.id = %s AND b.id = %s AND b.revision = %s",
                (source_id, binding_id, binding_revision),
            ).fetchone()
        if row is None:
            raise DatasetError("binding_not_found", 404)
        if row["environment"] != "TEST":
            raise DatasetError("execution_environment_not_enabled")
        return row["tenant_id"], row["kind"]

    def latest_job(self, dataset_id: UUID, kind: str) -> DatasetJob | None:
        with self._connect() as c:
            row = c.execute(
                f"SELECT {_JOB} FROM {SCHEMA}.dataset_jobs WHERE dataset_id = %s AND kind = %s"
                " ORDER BY created_at DESC, id DESC LIMIT 1",
                (dataset_id, kind),
            ).fetchone()
        return DatasetJob.model_validate(row) if row else None

    def job(self, job_id: UUID) -> DatasetJob:
        with self._connect() as c:
            row = c.execute(
                f"SELECT {_JOB} FROM {SCHEMA}.dataset_jobs WHERE id = %s", (job_id,)
            ).fetchone()
        if row is None:
            raise DatasetError("job_not_found", 404)
        return DatasetJob.model_validate(row)

    def claim(self, kinds: tuple[str, ...]) -> DatasetJob | None:
        with self._connect() as c:
            row = c.execute(
                f"UPDATE {SCHEMA}.dataset_jobs SET state = 'running', heartbeat_at = now()"
                f" WHERE id = (SELECT id FROM {SCHEMA}.dataset_jobs WHERE state = 'queued'"
                " AND kind = ANY(%s) ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED)"
                f" RETURNING {_JOB}",
                (list(kinds),),
            ).fetchone()
        return DatasetJob.model_validate(row) if row else None

    def beat(self, job_id: UUID) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {SCHEMA}.dataset_jobs SET heartbeat_at = now()"
                " WHERE id = %s AND state IN ('queued', 'running')",
                (job_id,),
            )

    def finish(self, job_id: UUID, result: dict[str, Any], raw_output: Any = None) -> None:
        raw = (
            None
            if raw_output is None
            else Jsonb(raw_output if isinstance(raw_output, dict) else {"value": raw_output})
        )
        with self._connect() as c:
            c.execute(
                f"UPDATE {SCHEMA}.dataset_jobs SET state = 'completed', result = %s,"
                " raw_output = %s, finished_at = now() WHERE id = %s AND state = 'running'",
                (Jsonb(result), raw, job_id),
            )

    def fail(self, job_id: UUID, code: str, detail: list[Any] | None = None) -> None:
        with self._connect() as c:
            c.execute(
                f"UPDATE {SCHEMA}.dataset_jobs SET state = 'failed', error_code = %s,"
                " validation_errors = COALESCE(%s, validation_errors), finished_at = now()"
                " WHERE id = %s AND state IN ('queued', 'running')",
                (code[:80], Jsonb(detail) if detail else None, job_id),
            )

    def fail_analysis(
        self, job_id: UUID, code: str, raw_output: Any, validation_errors: list[Any]
    ) -> None:
        raw = raw_output if isinstance(raw_output, dict) else {"value": raw_output}
        with self._connect() as c:
            c.execute(
                f"UPDATE {SCHEMA}.dataset_jobs SET state = 'failed', error_code = %s,"
                " raw_output = %s, validation_errors = %s, finished_at = now()"
                " WHERE id = %s AND state = 'running'",
                (code[:80], Jsonb(raw), Jsonb(validation_errors), job_id),
            )

    def recover_interrupted(self, max_age_seconds: int = 60) -> int:
        with self._connect() as c:
            return c.execute(
                f"UPDATE {SCHEMA}.dataset_jobs SET state = 'failed', error_code = 'interrupted',"
                " finished_at = now() WHERE state = 'running'"
                " AND coalesce(heartbeat_at, created_at) < now() - %s * interval '1 second'",
                (max_age_seconds,),
            ).rowcount
