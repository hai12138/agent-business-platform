"""Consume explicitly activated local subscriptions; never register at startup."""

from threading import Event, Thread
from time import monotonic
from uuid import UUID

from agent_platform_api.events.delivery import EventDispatcher
from agent_platform_api.events.worker import EventDeliveryWorker
from agent_platform_api.persistence.connection import platform_database_deadline

from .service import NotificationConsumer, NotificationRuntimeService


class NotificationWorker:
    def __init__(self, service: NotificationRuntimeService) -> None:
        self.service = service
        self.stopping = Event()
        self.thread: Thread | None = None
        self.last_code = "notification_worker_idle"
        self.workers: dict[tuple[tuple[UUID, UUID, UUID], ...], EventDeliveryWorker] = {}

    def run_once(self) -> int:
        with platform_database_deadline(monotonic() + 5):
            return self._run_once()

    def _run_once(self) -> int:
        count = 0
        rows = self.service.repository.subscriptions()
        next_workers = {}
        for offset in range(0, len(rows), 32):
            group = rows[offset : offset + 32]
            dispatcher = EventDispatcher(
                self.service.delivery,
                tuple(
                    NotificationConsumer(self.service, activation, principal)
                    for activation, principal, _ in group
                ),
            )
            worker = self.workers.get(group) or EventDeliveryWorker(
                dispatcher, tuple(row[2] for row in group)
            )
            next_workers[group] = worker
            results = worker.run_once()
            count += len(results)
        self.workers = next_workers
        return count

    def start(self) -> None:
        if self.thread is not None:
            raise ValueError("notification_worker_already_started")
        self.stopping.clear()

        def loop() -> None:
            while not self.stopping.wait(1):
                try:
                    self.run_once()
                    self.last_code = "notification_worker_ready"
                except Exception:
                    self.last_code = "notification_worker_unavailable"

        self.thread = Thread(target=loop, name="local-notifications", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=20)
            if self.thread.is_alive():
                raise RuntimeError("notification_worker_stop_incomplete")
            self.thread = None
