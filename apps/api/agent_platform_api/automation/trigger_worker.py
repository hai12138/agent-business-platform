"""Retained event consumption, absolute timers and original Runtime command enqueue."""

from threading import Event, Thread
from time import monotonic
from uuid import UUID

from agent_platform_api.events.delivery import EventDispatcher
from agent_platform_api.events.worker import EventDeliveryWorker
from agent_platform_api.persistence.connection import platform_database_deadline

from .timers import TimerEngine
from .trigger_service import TriggerConsumer, TriggerRuntimeService


class TriggerWorker:
    def __init__(self, service: TriggerRuntimeService, engine: TimerEngine) -> None:
        from .timers import TimerDispatcher

        self.service = service
        self.dispatcher = TimerDispatcher(service.repository, engine, service.guard)
        self.stopping = Event()
        self.thread: Thread | None = None
        self.cursor: UUID | None = None
        self.last_code = "trigger_worker_idle"
        self.workers: dict[tuple[tuple[UUID, UUID, UUID], ...], EventDeliveryWorker] = {}

    def run_once(self) -> int:
        count = 0
        with platform_database_deadline(monotonic() + 5):
            rows = self.service.repository.subscriptions()
            next_workers = {}
            for offset in range(0, len(rows), 32):
                group = rows[offset : offset + 32]
                worker = self.workers.get(group) or EventDeliveryWorker(
                    EventDispatcher(
                        self.service.delivery,
                        tuple(
                            TriggerConsumer(self.service, activation, principal)
                            for activation, principal, _ in group
                        ),
                    ),
                    tuple(row[2] for row in group),
                )
                next_workers[group] = worker
                count += len(worker.run_once())
            self.workers = next_workers
            pending = self.service.repository.pending(self.cursor)
        failed = False
        for identity in pending:
            if self.stopping.is_set():
                break
            self.cursor = identity
            try:
                with platform_database_deadline(monotonic() + 5):
                    occurrence = self.service.repository.occurrence(identity)
                    if occurrence.kind == "schedule":
                        self.dispatcher.run(identity)
                    self.service.enqueue(identity)
                count += 1
            except Exception:
                failed = True
        if len(pending) < 50:
            self.cursor = None
        self.last_code = "trigger_occurrence_pending" if failed else "trigger_worker_ready"
        return count

    def start(self) -> None:
        if self.thread is not None:
            raise ValueError("trigger_worker_already_started")
        self.stopping.clear()

        def loop() -> None:
            while not self.stopping.wait(1):
                try:
                    self.run_once()
                except Exception:
                    self.last_code = "trigger_worker_unavailable"

        self.thread = Thread(target=loop, name="local-trigger", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=20)
            if self.thread.is_alive():
                raise RuntimeError("trigger_worker_stop_incomplete")
            self.thread = None
