"""Dataset structure jobs executed outside any request (catalog reads only)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from agent_platform_api.capability.contracts import ProviderReference
from agent_platform_api.integrations.postgres_catalog import PostgresCatalogReader

from .domain import DatasetJob
from .repository import PostgresDatasetRepository

logger = logging.getLogger(__name__)
WORKER_KINDS = ("list_relations", "read_structure")  # "analyze" is reserved for E1b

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
    ) -> None:
        self._repository, self._heartbeat = repository, heartbeat_seconds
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
        snapshot = self._repository.add_snapshot(dataset.id, "catalog", structure)
        patch: dict[str, Any] = {}
        if structure["primary_key"]:
            patch["primary_key"] = structure["primary_key"]
        self._repository.merge_draft(dataset.id, catalog_fields(structure), job.requested_by, patch)
        return {"snapshot_id": str(snapshot.id), "columns": len(structure["columns"])}
