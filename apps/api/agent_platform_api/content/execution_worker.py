"""One normal engine runner. Restart discovers committed work; reads never launch it."""

import re
from contextvars import Context
from threading import Event, Lock, Thread
from uuid import UUID

from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .execution_domain import ExecutionError
from .execution_processor import NormalKnowledgeProcessor
from .execution_retrieval import NormalKnowledgeRetrieval


class NormalKnowledgeWorker:
    def __init__(
        self, process: NormalKnowledgeProcessor, retrieval: NormalKnowledgeRetrieval, engine: UUID
    ) -> None:
        if retrieval.execution is not process:
            raise ValueError("knowledge_worker_graph_mismatch")
        self.process, self.retrieval, self.engine = process, retrieval, engine
        self.repository = process.repository
        self._wake, self._stop = Event(), Event()
        self._lock = Lock()
        self._requested: set[UUID] = set()
        self._thread: Thread | None = None

    def launch(self, identity: UUID) -> None:
        # May be called before HTTP commit; worker starts in an empty transaction context.
        with self._lock:
            self._requested.add(identity)
        self._wake.set()

    def tick(self) -> bool:
        require_standalone_dispatch()
        repo = self.repository
        with repo.transaction():
            command = repo.active(self.engine) or repo.next_queued(self.engine)
            if command is None:
                return False
            state = repo.state(command.id)
            with self._lock:
                requested = command.id in self._requested
                self._requested.discard(command.id)
            if state.status == "unknown" and not requested:
                return False
        with event_context(
            actor_id=command.actor_id, actor_kind="human", trace_id=command.trace_id
        ):
            try:
                runner = self.process if command.kind == "process" else self.retrieval
                runner.advance(command.id)
            except Exception as error:
                code = getattr(error, "code", "knowledge_execution_unverified")
                if not isinstance(code, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,99}", code):
                    code = "knowledge_execution_unverified"
                with repo.transaction():
                    current = repo.state(command.id)
                    if current.status == "queued":
                        # A busy engine is temporary, not a failed command or a new dispatch.
                        if code != "knowledge_engine_busy":
                            repo.transition(
                                command.id, current.revision, "failed", diagnostic_code=code
                            )
                    elif current.status in ("running", "waiting_engine"):
                        # Engine work may still run. Keep ownership until explicit reconciliation.
                        repo.transition(
                            command.id, current.revision, "unknown", diagnostic_code=code
                        )
        return True

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                self.tick()
            except Exception:
                # DB/process interruption retains journal facts; never log raw source/credentials.
                pass
            self._wake.wait(3)

    def start(self) -> None:
        if self._thread is not None:
            raise ExecutionError("knowledge_worker_already_started")
        self._thread = Thread(
            target=lambda: Context().run(self._run), name="normal-knowledge", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(5)
