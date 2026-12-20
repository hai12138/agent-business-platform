"""Platform data tables as 问数 datasets (CR-DATA-SPACES-20261221, phase 3).

A data table keeps its id as the dataset id. Its field revisions are the dataset revisions
(field keys are the source names), its records are copied to the analytics database after every
change, and that copy is what 问数 queries: the 问数 engine, rules and permissions stay unchanged.
Linked tables are not offered: their dataset can be chosen directly."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from agent_platform_api.datasets.domain import (
    Dataset,
    DatasetDefinition,
    DatasetError,
    DatasetRevision,
)
from agent_platform_api.datasets.storage import ExternalStorage

from .domain import DataSpaceError, TableDefinition
from .store import DataSpaceStore

logger = logging.getLogger(__name__)
ROLE = {"integer": "measure", "decimal": "measure"}


def dataset_definition(definition: TableDefinition) -> DatasetDefinition:
    fields = [
        {
            "source_name": f.key,
            "label": f.label[:80],
            "type": f.type,
            **({"enum_values": list(f.enum_values)} if f.type == "enum" else {}),
            "role": ROLE.get(f.type, "dimension"),
        }
        for f in definition.fields
    ]
    time_field = next((f.key for f in definition.active() if f.type in ("datetime", "date")), None)
    return DatasetDefinition.model_validate(
        {
            "fetch_mode": "synced",
            "time_semantics": "event" if time_field else "static",
            "primary_key": list(definition.identity),
            "time_field": time_field,
            "grain": "day" if time_field else None,
            "fields": fields,
        }
    )


class TableDatasets:
    """The dataset repository, with platform data tables answering as datasets."""

    def __init__(self, base: Any, store: DataSpaceStore) -> None:
        self.base, self.store = base, store

    def __getattr__(self, name: str) -> Any:
        return getattr(self.base, name)

    def _table(self, dataset_id: UUID) -> dict[str, Any] | None:
        try:
            table = self.store.table(dataset_id)
        except DataSpaceError:
            return None
        return None if table.get("link") else table

    def get(self, dataset_id: UUID) -> Dataset:
        try:
            return self.base.get(dataset_id)  # type: ignore[no-any-return]
        except DatasetError:
            table = self._table(dataset_id)
            if table is None:
                raise
        return Dataset.model_construct(
            id=table["id"], tenant_id=table["tenant_id"], name=table["name"],
            description=table["description"], source_id=table["space_id"],
            binding_id=table["space_id"], binding_revision=1, kind="data_table",
            locator={"table_id": str(table["id"])}, current_revision=table["revision"],
            created_by=table["created_by"], created_at=table["created_at"],
            updated_at=table["updated_at"], archived_at=table["archived_at"],
        )  # fmt: skip

    def revisions(self, dataset_id: UUID) -> tuple[DatasetRevision, ...]:
        found = self.base.revisions(dataset_id)
        if found or self._table(dataset_id) is None:
            return found  # type: ignore[no-any-return]
        return tuple(
            DatasetRevision(
                dataset_id=dataset_id,
                revision=r["revision"],
                state="confirmed",
                definition=dataset_definition(TableDefinition.model_validate(r["definition"])),
                created_by=r["changed_by"],
                created_at=r["changed_at"],
                confirmed_at=r["changed_at"],
            )
            for r in sorted(self.store.table_revisions(dataset_id), key=lambda r: r["revision"])
        )

    def latest_job(self, dataset_id: UUID, kind: str) -> Any:
        if self._table(dataset_id) is not None:
            return None
        return self.base.latest_job(dataset_id, kind)


class TableSync:
    """The sync repository; a data table's copy counts as a completed, duplicate-free sync."""

    def __init__(self, base: Any, store: DataSpaceStore) -> None:
        self.base, self.store = base, store

    def __getattr__(self, name: str) -> Any:
        return getattr(self.base, name)

    def latest_completed_run(self, dataset_id: UUID) -> dict[str, Any] | None:
        found = self.base.latest_completed_run(dataset_id)
        if found is not None:
            return found  # type: ignore[no-any-return]
        try:
            table = self.store.table(dataset_id)
        except DataSpaceError:
            return None
        if table.get("link"):
            return None
        return {
            "data_as_of": table["updated_at"],
            "schema_check": {"key_check": {"duplicates": 0}},
            "state": "completed",
        }


class TableCopy:
    """Copies a data table's active records to the analytics database (full replace)."""

    def __init__(self, store: DataSpaceStore, writer_dsn: str) -> None:
        self.store, self.storage = store, ExternalStorage(writer_dsn)

    def refresh(self, table_id: UUID) -> int:
        table = self.store.table(table_id)
        if table.get("link") or table["archived_at"] is not None:
            return 0
        definition = TableDefinition.model_validate(table["definition"])
        info = self.storage.ensure_table(
            table["space_id"], table_id, table["revision"], dataset_definition(definition)
        )
        names = [f.key for f in definition.fields if f.key in info.columns]
        rows = [[r["data"].get(n) for n in names] for r in self.store.all_rows(table_id)]
        staging = self.storage.begin_staging(info)
        try:
            self.storage.append(info, staging, names, rows, uuid4())
            return self.storage.swap(info, staging, list(definition.identity))
        except Exception:
            self.storage.drop_staging(info, staging)
            raise

    def __call__(self, table_id: UUID) -> None:
        try:
            self.refresh(table_id)
        except Exception as error:  # noqa: BLE001 - the copy is retried on the next change
            logger.warning("data table copy failed for %s: %s", table_id, type(error).__name__)


def now() -> datetime:
    return datetime.now(UTC)
