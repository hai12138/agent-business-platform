"""Worker step of the analytics model: queued AI drafts and queued accuracy-test runs.

Requests only write durable rows; this step executes them outside any request (provider dispatch
cannot run inside a request's platform transaction). Heartbeats and the interrupt rule keep a
dead worker from leaving a run or draft looking alive."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from .isolation import run_outside_transaction
from .model_evaluation import AnalyticsModelPort, ModelCallContext, ModelEvaluator, proposal_from
from .model_service import HEARTBEAT_SECONDS, AnalyticsModelService

logger = logging.getLogger(__name__)

DRAFT_NOTE = (
    "起草只使用字段名称、类型、选项、来源节点和分级，不含任何流程数据；每一项需你确认后才写入草稿。"
)


class AnalyticsModelWorker:
    def __init__(
        self,
        service: AnalyticsModelService,
        evaluator: Callable[[], ModelEvaluator | None],
        port: Callable[[], AnalyticsModelPort | None],
        dictionary: Callable[[UUID], list[dict[str, Any]]],
        heartbeat_seconds: float = HEARTBEAT_SECONDS,
    ) -> None:
        self._service, self._evaluator, self._port = service, evaluator, port
        self._dictionary, self._heartbeat_seconds = dictionary, heartbeat_seconds

    def run_once(self, limit: int = 1) -> int:
        """Execute at most `limit` queued items (drafts first); returns how many were handled."""
        repository = self._service.repository
        repository.interrupt_stale_runs()
        handled = 0
        for identity, business_id, actor in repository.queued_draft_requests(limit):
            if handled >= limit:
                break
            self._draft(identity, business_id, actor)
            handled += 1
        evaluator = self._evaluator()
        if evaluator is None:
            return handled
        for run_id, actor, restricted in repository.queued_runs(limit):
            if handled >= limit:
                break
            evaluator.run(run_id, restricted, actor)
            handled += 1
        return handled

    def _draft(self, identity: UUID, business_id: UUID, actor: UUID) -> None:
        repository = self._service.repository
        port = self._port()
        if not repository.start_draft_request(identity):
            return
        stop = threading.Event()

        def beat() -> None:
            while not stop.wait(self._heartbeat_seconds):
                try:
                    repository.beat_draft_request(identity)
                except Exception:  # noqa: BLE001 - retried on the next tick
                    continue

        threading.Thread(target=beat, daemon=True).start()
        try:
            if port is None:
                raise ModelUnavailable()
            proposal = run_outside_transaction(
                port.draft,
                self._dictionary(business_id),
                ModelCallContext(actor, business_id),
            )
            try:
                checked = proposal_from(proposal)
            except ValidationError as invalid:
                repository.fail_draft_request(
                    identity,
                    "proposal_invalid",
                    proposal,
                    [
                        ".".join(str(part) for part in item["loc"]) + ": " + item["type"]
                        for item in invalid.errors()[:30]
                    ],
                )
                return
            repository.finish_draft_request(identity, checked.model_dump(mode="json"))
        except Exception as error:  # noqa: BLE001 - recorded as a failed request
            logger.exception("analytics draft request failed")
            code = getattr(error, "code", None) or (error.args[0] if error.args else None)
            repository.fail_draft_request(
                identity, str(code) if isinstance(code, str) and code else type(error).__name__
            )
        finally:
            stop.set()


class ModelUnavailable(Exception):
    code = "analytics_model_unavailable"


def build_model_worker(application: Any) -> AnalyticsModelWorker | None:
    """The worker step for an application with analytics enabled; the model port is read lazily
    because the launcher attaches it after start."""
    state = application.state
    service = getattr(state, "analytics_model_service", None)
    analytics = getattr(state, "process_analytics", None)
    dictionary = getattr(state, "analytics_dictionary", None)
    if service is None or analytics is None or dictionary is None:
        return None

    def port() -> AnalyticsModelPort | None:
        found: AnalyticsModelPort | None = getattr(state, "analytics_model_port", None)
        return found

    def evaluator() -> ModelEvaluator | None:
        current = port()
        if current is None:
            return None
        service._registry = current.registry
        return ModelEvaluator(service, analytics, current, analytics._scopes)

    return AnalyticsModelWorker(service, evaluator, port, dictionary)
