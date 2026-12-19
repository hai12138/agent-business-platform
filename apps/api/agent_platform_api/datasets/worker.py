"""Dataset structure jobs executed outside any request (catalog reads only)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from agent_platform_api.analytics.isolation import run_outside_transaction
from agent_platform_api.capability.contracts import ProviderReference
from agent_platform_api.integrations.postgres_catalog import PostgresCatalogReader

from .analysis import build_description, valid_item_count, validate_items
from .domain import DatasetError, DatasetJob
from .repository import PostgresDatasetRepository
from .suggest import suggest_fields

logger = logging.getLogger(__name__)
WORKER_KINDS = ("list_relations", "read_structure", "analyze")

PG_TYPES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("smallint", "integer", "bigint", "smallserial", "serial", "bigserial"), "integer"),
    (("numeric", "decimal", "real", "double precision", "money"), "decimal"),
    (("boolean",), "boolean"),
    (("date",), "date"),
    (("timestamp",), "datetime"),
)


def map_pg_type(pg_type: str) -> str:
    lowered = pg_type.lower()
    if lowered.endswith("]"):
        return "text"
    for names, mapped in PG_TYPES:
        if any(
            lowered == name or lowered.startswith(name + "(") or lowered.startswith(name + " ")
            for name in names
        ):
            return mapped
    return "text"


def catalog_fields(structure: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "source_name": column["name"],
            "label": (column["comment"] or column["name"])[:80],
            "type": map_pg_type(column["type"]),
        }
        for column in structure["columns"]
    ]


class DatasetWorker:
    """`providers.catalog_reader(reference)` yields a catalog reader for a reviewed binding."""

    def __init__(
        self,
        repository: PostgresDatasetRepository,
        providers: Any,
        heartbeat_seconds: float = 10.0,
        reader: Callable[[ProviderReference], PostgresCatalogReader] | None = None,
        port: Callable[[], Any] | None = None,
    ) -> None:
        self._repository, self._heartbeat = repository, heartbeat_seconds
        self._port = port or (lambda: None)
        self._reader = reader or providers.catalog_reader

    def run_once(self, limit: int = 1) -> int:
        self._repository.recover_interrupted()
        handled = 0
        for _ in range(max(1, limit)):
            job = self._repository.claim(WORKER_KINDS)
            if job is None:
                break
            self._execute(job)
            handled += 1
        return handled

    def _execute(self, job: DatasetJob) -> None:
        stop = threading.Event()

        def beat() -> None:
            while not stop.wait(self._heartbeat):
                try:
                    self._repository.beat(job.id)
                except Exception:  # noqa: BLE001 - retried on the next beat
                    continue

        threading.Thread(target=beat, daemon=True).start()
        try:
            if job.kind == "analyze":
                self._analyze(job)
                return
            reader = self._reader(
                ProviderReference(
                    source_id=job.source_id,
                    binding_id=job.binding_id,
                    revision=job.binding_revision,
                )
            )
            if job.kind == "list_relations":
                result: dict[str, Any] = {"relations": reader.list_relations()}
            else:
                result = self._read_structure(job, reader)
            self._repository.finish(job.id, result)
        except Exception as error:  # noqa: BLE001 - recorded as a failed job with a stable code
            logger.exception("dataset job failed")
            code = getattr(error, "code", None) or (error.args[0] if error.args else None)
            self._repository.fail(
                job.id, str(code) if isinstance(code, str) and code else type(error).__name__
            )
        finally:
            stop.set()

    def _analyze(self, job: DatasetJob) -> None:
        assert job.dataset_id is not None
        port = self._port()
        if port is None:
            raise DatasetError("dataset_analysis_unavailable")
        dataset = self._repository.get(job.dataset_id)
        snapshot = self._repository.latest_snapshot(dataset.id)
        if snapshot is None:
            raise DatasetError("snapshot_required")
        draft = self._repository.draft_definition(dataset.id)
        description, analyzed = build_description(dataset, snapshot, draft)
        known = {
            f["source_name"]: map_pg_type(f["type"])
            if dataset.kind == "postgresql_relation"
            else f["type"]
            for f in description["fields"]
        }
        if draft:
            known.update({f.source_name: f.type for f in draft.fields})
        proposal = run_outside_transaction(port.analyze, description, job.requested_by, dataset.id)
        checked = validate_items(proposal, known)
        if not valid_item_count(checked):
            self._repository.fail_analysis(job.id, "proposal_invalid", proposal, checked["invalid"])
            return
        registry_id, revision = port.registry()
        self._repository.finish(
            job.id,
            {
                **checked,
                "model": {
                    "registry_id": str(registry_id) if registry_id else None,
                    "revision": revision,
                },
                "analyzed_fields": analyzed,
            },
            proposal,
        )

    def _read_structure(self, job: DatasetJob, reader: PostgresCatalogReader) -> dict[str, Any]:
        assert job.dataset_id is not None
        dataset = self._repository.get(job.dataset_id)
        draft = self._repository.draft_definition(dataset.id)
        withheld = (
            [f.source_name for f in draft.fields if f.classification != "Public"] if draft else []
        )
        structure = reader.read_structure(
            str(dataset.locator["schema"]), str(dataset.locator["relation"]), withheld
        )
        fields, patch = suggest_fields(structure, catalog_fields(structure))
        flagged = {f["source_name"] for f in fields if f.get("classification_suggested")}
        for column in structure[
            "columns"
        ]:  # a suggested sensitive column never leaks its statistics
            if column["name"] in flagged:
                column.pop("stats", None)
        snapshot = self._repository.add_snapshot(dataset.id, "catalog", structure)
        self._repository.merge_draft(dataset.id, fields, job.requested_by, patch)
        return {"snapshot_id": str(snapshot.id), "columns": len(structure["columns"])}
