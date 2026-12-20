"""Dataset application: current-actor authority, tenant-owned storage, local REST reads."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.capability.management import ManagementAuthorization

from . import openapi
from .domain import (
    RELATION_KINDS,
    Dataset,
    DatasetDefinition,
    DatasetError,
    DatasetJob,
    DatasetKind,
    DatasetRevision,
    PostgresLocator,
    RestLocator,
    StructureSnapshot,
)
from .repository import PostgresDatasetRepository


def rest_fields(candidate: dict[str, Any]) -> list[dict[str, Any]]:
    """Draft field descriptions from one list candidate (name, type, enum; default Public)."""
    return [
        {
            "source_name": f["source_name"],
            "label": f.get("description", f["source_name"].rsplit(".", 1)[-1])[:80],
            "type": f["type"],
            **({"enum_values": f["enum_values"]} if f.get("enum_values") else {}),
        }
        for f in candidate["fields"]
    ]


class DatasetApplication:
    def __init__(self, access: AccessApplication, repository: PostgresDatasetRepository) -> None:
        self.access, self.repository = access, repository
        self.authority = ManagementAuthorization(access)

    def _actor(self) -> UUID:
        return self.access.current_subject().id

    def _dataset(self, dataset_id: UUID, action: str) -> Dataset:
        self.authority.require(action, "dataset", dataset_id)
        return self.repository.get(dataset_id)

    def archive(self, dataset_id: UUID) -> Dataset:
        self.authority.require("update", "dataset", dataset_id)
        return self.repository.archive(dataset_id)

    # -- datasets ---------------------------------------------------------------------------
    def create(
        self,
        *,
        name: str,
        description: str,
        source_id: UUID,
        binding_id: UUID,
        binding_revision: int,
        kind: DatasetKind,
        locator: dict[str, Any],
    ) -> Dataset:
        self.authority.require("create", "dataset", None)
        self.authority.require("read", "data_source", source_id)
        checked = (
            PostgresLocator.model_validate(locator).model_dump(by_alias=True)
            if kind in RELATION_KINDS
            else RestLocator.model_validate(locator).model_dump()
        )
        return self.repository.create(
            name=name,
            description=description,
            source_id=source_id,
            binding_id=binding_id,
            binding_revision=binding_revision,
            kind=kind,
            locator=checked,
            actor=self._actor(),
        )

    def datasets(self) -> tuple[Dataset, ...]:
        self.authority.require_query("dataset")
        return tuple(
            d
            for d in self.repository.list_all()
            if self.authority.decision("read", "dataset", d.id).allowed
        )

    def dataset(self, dataset_id: UUID) -> Dataset:
        return self._dataset(dataset_id, "read")

    def revisions(self, dataset_id: UUID) -> tuple[DatasetRevision, ...]:
        self._dataset(dataset_id, "read")
        return self.repository.revisions(dataset_id)

    def revision(self, dataset_id: UUID, revision: int) -> DatasetRevision:
        self._dataset(dataset_id, "read")
        return self.repository.revision(dataset_id, revision)

    def save_draft(
        self, dataset_id: UUID, expected: int, definition: DatasetDefinition
    ) -> DatasetRevision:
        dataset = self._dataset(dataset_id, "update")
        if (dataset.kind == "rest_endpoint") != (definition.rest is not None):
            raise DatasetError("definition_kind_mismatch", 422)
        return self.repository.save_draft(dataset_id, expected, definition, self._actor())

    def confirm(self, dataset_id: UUID, expected: int) -> DatasetRevision:
        self._dataset(dataset_id, "confirm")
        return self.repository.confirm(dataset_id, expected)

    # -- structure --------------------------------------------------------------------------
    def read_structure(self, dataset_id: UUID) -> DatasetJob:
        dataset = self._dataset(dataset_id, "update")
        if dataset.kind not in RELATION_KINDS:
            raise DatasetError("structure_job_requires_postgresql", 422)
        return self.repository.enqueue(
            kind="read_structure",
            tenant_id=dataset.tenant_id,
            dataset_id=dataset.id,
            source_id=dataset.source_id,
            binding_id=dataset.binding_id,
            binding_revision=dataset.binding_revision,
            request={},
            actor=self._actor(),
        )

    def describe_rest(
        self,
        dataset_id: UUID,
        *,
        openapi_document: dict[str, Any] | None,
        sample: Any,
        endpoint: str | None,
        list_path: str | None,
    ) -> StructureSnapshot:
        dataset = self._dataset(dataset_id, "update")
        if dataset.kind != "rest_endpoint":
            raise DatasetError("rest_dataset_required", 422)
        if (openapi_document is None) == (sample is None):
            raise DatasetError("exactly_one_of_openapi_or_sample", 422)
        locator_path = str(dataset.locator.get("path", ""))
        if openapi_document is not None:
            content = openapi.describe_endpoint(openapi_document, endpoint or locator_path or None)
            source = "openapi"
        else:
            content = openapi.infer_sample(sample)
            source = "sample"
        candidates = content["list_candidates"]
        chosen = next(
            (c for c in candidates if list_path is None or c["list_path"] == list_path), None
        )
        if chosen is None:
            raise DatasetError("list_path_not_found", 422)
        content = {**content, "selected_list_path": chosen["list_path"]}
        snapshot = self.repository.add_snapshot(dataset_id, source, content)
        self.repository.merge_draft(
            dataset_id,
            rest_fields(chosen),
            self._actor(),
            {
                "rest": {
                    "params": [
                        {
                            "name": p["name"],
                            "in": "query",
                            "required": p["required"],
                            "purpose": p["purpose"],
                        }
                        for p in content["params"]
                    ],
                    "list_path": chosen["list_path"],
                }
            },
        )
        return snapshot

    def latest_snapshot(self, dataset_id: UUID) -> StructureSnapshot:
        self._dataset(dataset_id, "read")
        snapshot = self.repository.latest_snapshot(dataset_id)
        if snapshot is None:
            raise DatasetError("snapshot_not_found", 404)
        return snapshot

    def latest_job(self, dataset_id: UUID, kind: str) -> DatasetJob | None:
        self._dataset(dataset_id, "read")
        if kind not in ("read_structure", "analyze"):
            raise DatasetError("job_kind_unsupported", 422)
        return self.repository.latest_job(dataset_id, kind)

    def analyze(self, dataset_id: UUID) -> DatasetJob:
        dataset = self._dataset(dataset_id, "analyze")
        if self.repository.latest_snapshot(dataset_id) is None:
            raise DatasetError("snapshot_required", 422)
        draft = self.repository.draft_definition(dataset_id)
        if draft is not None and any(f.classification_suggested for f in draft.fields):
            raise DatasetError("classification_review_required", 409)
        return self.repository.enqueue(
            kind="analyze",
            tenant_id=dataset.tenant_id,
            dataset_id=dataset.id,
            source_id=dataset.source_id,
            binding_id=dataset.binding_id,
            binding_revision=dataset.binding_revision,
            request={},
            actor=self._actor(),
        )

    def list_relations(
        self, source_id: UUID, binding_id: UUID, binding_revision: int
    ) -> DatasetJob:
        self.authority.require("create", "dataset", None)
        self.authority.require("read", "data_source", source_id)
        tenant, kind = self.repository.source_binding(source_id, binding_id, binding_revision)
        if kind not in ("postgresql", "mysql"):
            raise DatasetError("database_binding_required", 422)
        return self.repository.enqueue(
            kind="list_relations",
            tenant_id=tenant,
            dataset_id=None,
            source_id=source_id,
            binding_id=binding_id,
            binding_revision=binding_revision,
            request={},
            actor=self._actor(),
        )

    def job(self, job_id: UUID) -> DatasetJob:
        found = self.repository.job(job_id)
        if found.dataset_id is not None:
            self.authority.require("read", "dataset", found.dataset_id)
        else:
            self.authority.require("read", "data_source", found.source_id)
        return found
