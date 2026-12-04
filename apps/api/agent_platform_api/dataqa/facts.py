"""Dataset facts for 问数 readiness and queries, read from the dataset and sync repositories."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from agent_platform_api.business.readiness import DatasetState
from agent_platform_api.datasets.domain import DatasetError
from agent_platform_api.datasets.relations import TargetSync, target_sync
from agent_platform_api.datasets.repository import PostgresDatasetRepository
from agent_platform_api.datasets.sync_repository import PostgresSyncRepository


class PostgresDataQaFacts:
    def __init__(self, datasets: PostgresDatasetRepository, sync: PostgresSyncRepository) -> None:
        self._datasets, self._sync = datasets, sync

    def dataset(self, dataset_id: UUID, revision: int) -> DatasetState | None:
        try:
            self._datasets.get(dataset_id)
            revisions = self._datasets.revisions(dataset_id)
        except DatasetError:
            return None
        found = next((r for r in revisions if r.revision == revision), None)
        if found is None:
            return None
        live = found.definition.fetch_mode == "live"
        job = self._datasets.latest_job(dataset_id, "read_structure") if live else None
        return DatasetState(
            confirmed=found.state == "confirmed",
            synced_type=found.definition.fetch_mode == "synced",
            definition=found.definition,
            sync=(
                (TargetSync(0, live=True) if job is not None and job.state == "completed" else None)
                if live
                else target_sync(self._sync, dataset_id)
            ),
            live=live,
        )

    def data_as_of(self, dataset_ids: Iterable[UUID], live: Iterable[UUID] = ()) -> datetime | None:
        """The earliest latest-sync `data_as_of` among the referenced datasets."""
        stamps: list[datetime] = []
        skip = set(live)
        for dataset_id in dataset_ids:
            if dataset_id in skip:
                continue
            run = self._sync.latest_completed_run(dataset_id)
            if run is None or run.get("data_as_of") is None:
                return None
            stamps.append(run["data_as_of"])
        return min(stamps) if stamps else None
