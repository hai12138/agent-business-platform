"""Schedules and executes dataset syncs outside any request."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from agent_platform_api.analytics.config import writer_dsn
from agent_platform_api.capability.contracts import ProviderReference
from agent_platform_api.integrations.postgres_rows import PostgresRowReader

from .domain import Dataset
from .repository import PostgresDatasetRepository
from .storage import ExternalStorage
from .sync import RECONCILE_DAYS, SyncEngine
from .sync_repository import PostgresSyncRepository

logger = logging.getLogger(__name__)


class SyncWorker:
    def __init__(
        self,
        repository: PostgresDatasetRepository,
        sync: PostgresSyncRepository,
        storage: ExternalStorage,
        reader: Callable[[Dataset], PostgresRowReader],
        heartbeat_seconds: float = 10.0,
    ) -> None:
        self._sync, self._heartbeat, self._storage = sync, heartbeat_seconds, storage
        self._engine = SyncEngine(repository, sync, storage, reader)

    def schedule(self) -> int:
        """Queue due scheduled runs (or a weekly reconcile first); one open run per dataset."""
        queued = 0
        now = datetime.now(UTC)
        for config in self._sync.due():
            weekly = config["weekly_reconcile"] and (
                config["last_reconcile_at"] is None
                or config["last_reconcile_at"] < now - timedelta(days=RECONCILE_DAYS)
            )
            kind = (
                "reconcile"
                if weekly and self._storage.table(config["dataset_id"]) is not None
                else "scheduled"
            )
            try:
                self._sync.enqueue(config["dataset_id"], config["source_id"], kind, None)
                queued += 1
            except Exception:  # noqa: BLE001 - an open run already exists
                continue
        return queued

    def retain(self) -> None:
        for row in self._sync.retention_due():
            try:
                self._engine.retain(row["dataset_id"])
            except Exception:  # noqa: BLE001 - retried on the next daily pass
                logger.exception("dataset retention failed")

    def run_once(self, limit: int = 1) -> int:
        self._sync.recover_interrupted()
        self.schedule()
        self.retain()
        handled = 0
        for _ in range(max(1, limit)):
            run = self._sync.claim()
            if run is None:
                break
            self._execute(run)
            handled += 1
        return handled

    def _execute(self, run: dict[str, object]) -> None:
        stop = threading.Event()

        def beat() -> None:
            while not stop.wait(self._heartbeat):
                try:
                    self._sync.beat(run["id"])  # type: ignore[arg-type]
                except Exception:  # noqa: BLE001 - retried on the next beat
                    continue

        threading.Thread(target=beat, daemon=True).start()
        try:
            self._engine.run(run)
        finally:
            stop.set()


def build_sync_worker(app: Any, dsn: str, environ: Any = None) -> SyncWorker | None:
    """The sync worker for an application with integrations and the analytics writer DSN."""
    services = getattr(getattr(app, "state", None), "capability_services", None)
    writer = writer_dsn(environ)
    if services is None or not writer:
        return None

    def reader(dataset: Dataset) -> PostgresRowReader:
        reference = ProviderReference(
            source_id=dataset.source_id,
            binding_id=dataset.binding_id,
            revision=dataset.binding_revision,
        )
        if dataset.kind == "rest_endpoint":
            return services.providers.rest_row_reader(reference)  # type: ignore[no-any-return]
        return services.providers.row_reader(reference)  # type: ignore[no-any-return]

    return SyncWorker(
        PostgresDatasetRepository(dsn), PostgresSyncRepository(dsn), ExternalStorage(writer), reader
    )
