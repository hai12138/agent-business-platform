"""Standard platform worker. Registered local delivery runs only when explicitly enabled."""

import argparse
import os
import time
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from fastapi import FastAPI

from agent_platform_api.agent.runtime_worker import ConversationRuntimeWorker
from agent_platform_api.analyst.domain import (
    AnalystError,
    AnalystGenerationContext,
    AnalystResponse,
    StoredAnalystTurn,
)
from agent_platform_api.analyst.model import AnalystModelPort
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.analytics.config import build_projection_loop
from agent_platform_api.analytics.model_worker import build_model_worker
from agent_platform_api.batch_isolation import IsolatedBatch
from agent_platform_api.dataqa.worker import build_dataqa_worker
from agent_platform_api.datasets.sync_worker import build_sync_worker
from agent_platform_api.datasets.worker import DatasetWorker
from agent_platform_api.events.delivery import Delivery
from agent_platform_api.main import create_production_app
from agent_platform_api.persistence.connection import require_standalone_dispatch


class _ClosedAnalystModel:
    """No supplier is configured for this process. Analysis stays a domain rejection."""

    def analyze(self, context: AnalystGenerationContext) -> AnalystResponse:
        del context
        raise AnalystError("analyst_model_not_configured")


class _UnconfiguredAnalystWorker(AnalystGenerationWorker):
    """Keep pending requests intact while the platform has no admitted Analyst model."""

    def run(self, conversation_id: UUID, turn_id: UUID) -> StoredAnalystTurn:
        require_standalone_dispatch()
        # Missing configuration is an admission rejection, never a claimed model failure.
        raise AnalystError("analyst_model_not_configured")


class DeliveryLoop(Protocol):
    """One explicit local-delivery round. No new consumer is registered here."""

    def run_once(self, limit: int = 100) -> Sequence[Delivery]: ...


class AnalyticsLoop(Protocol):
    """Process-data projection round; absent unless the analytics DSNs are configured."""

    def run_once(self, limit: int = 100) -> int: ...


class PlatformWorker:
    """One round of the accepted loops. An infrastructure error stops the round."""

    def __init__(
        self,
        conversation: ConversationRuntimeWorker,
        analyst: AnalystGenerationWorker,
        delivery: DeliveryLoop | None = None,
        analytics: AnalyticsLoop | None = None,
        analytics_model: AnalyticsLoop | None = None,
        datasets: AnalyticsLoop | None = None,
        dataset_sync: AnalyticsLoop | None = None,
        dataqa: AnalyticsLoop | None = None,
    ) -> None:
        self.conversation, self.analyst, self.delivery = conversation, analyst, delivery
        self.analytics = analytics
        self.analytics_model = analytics_model
        self.datasets = datasets
        self.dataset_sync = dataset_sync
        self.dataqa = dataqa
        self.deliveries: tuple[Delivery, ...] = ()

    def run_once(self, limit: int = 100) -> tuple[IsolatedBatch[object], IsolatedBatch[object]]:
        self.deliveries = ()
        conversation = self.conversation.run_once(limit)
        analyst = self.analyst.run_once(limit)
        if self.delivery is not None:
            self.deliveries = tuple(self.delivery.run_once(limit))
        if self.analytics is not None:
            self.analytics.run_once(limit)
        if self.analytics_model is not None:
            self.analytics_model.run_once(1)
        if self.datasets is not None:
            self.datasets.run_once(1)
        if self.dataset_sync is not None:
            self.dataset_sync.run_once(1)
        if self.dataqa is not None:
            self.dataqa.run_once(1)
        return conversation, analyst


def create_worker_app() -> FastAPI:
    """Production graph with the accepted runtime loops. Policy and engines stay off."""
    return create_production_app(
        agent_runtime_management_enabled=True,
        business_policy_management_enabled=False,
        business_policy_runtime_enabled=False,
        model_credentials_enabled=False,
        model_credential_reveal_enabled=False,
    )


def build_worker(application: FastAPI, delivery: DeliveryLoop | None = None) -> PlatformWorker:
    state = application.state
    access = state.access_application
    if not isinstance(state.agent_runtime_services.worker, ConversationRuntimeWorker):
        raise ValueError("platform_worker_not_enabled")
    model: AnalystModelPort = _ClosedAnalystModel()
    return PlatformWorker(
        state.agent_runtime_services.worker,
        _UnconfiguredAnalystWorker(
            state.analyst_application.service,
            access.repository,
            access.directory,
            access.authorization,
            model,
            environment=access.environment,
        ),
        delivery,
        build_projection_loop(),
        build_model_worker(application),
        build_dataset_worker(application),
        build_sync_worker(application, os.environ.get("PLATFORM_DATABASE_URL", ""))
        if os.environ.get("PLATFORM_DATABASE_URL")
        else None,
        build_dataqa_worker(application),
    )


def build_dataset_worker(application: FastAPI) -> DatasetWorker | None:
    services = getattr(application.state, "capability_services", None)
    repository = getattr(application.state, "dataset_repository", None)
    if services is None or repository is None:
        return None
    return DatasetWorker(
        repository,
        services.providers,
        port=lambda: getattr(application.state, "dataset_analysis_port", None),
    )


def event_subscriptions() -> tuple[UUID, ...]:
    """Explicit subscription ids. Delivery stays off unless the operator enables it."""
    parts = tuple(
        piece.strip()
        for piece in os.environ.get("PLATFORM_EVENT_SUBSCRIPTIONS", "").split(",")
        if piece.strip()
    )
    if not 1 <= len(parts) <= 32:
        raise ValueError("platform_worker_not_enabled")
    try:
        identifiers = tuple(UUID(piece) for piece in parts)
    except ValueError:
        raise ValueError("platform_worker_not_enabled") from None
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("platform_worker_not_enabled")
    return identifiers


def _report(name: str, batch: IsolatedBatch[object]) -> None:
    print(
        f"{name} succeeded={len(batch)} rejected={len(batch.rejected)}",
        flush=True,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--poll", action="store_true")
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(argv)
    if os.environ.get("PLATFORM_WORKER") != "enabled":
        print("FAIL: platform worker not enabled", flush=True)
        return 1
    last_success_at = None
    try:
        application = create_worker_app()
        delivery = None
        if os.environ.get("PLATFORM_EVENT_DELIVERY") == "enabled":
            from agent_platform_api.events.worker import build_installed_delivery

            delivery = build_installed_delivery(
                os.environ["PLATFORM_DATABASE_URL"], event_subscriptions()
            )
        worker = build_worker(application, delivery)
        status = os.environ.get("PLATFORM_WORKER_STATUS", "")
        while True:
            conversation, analyst = worker.run_once(args.limit)
            _report("conversation", conversation)
            _report("analyst", analyst)
            if delivery is not None:
                completed = sum(item.state == "delivered" for item in worker.deliveries)
                print(f"delivery completed={completed}", flush=True)
            if status:
                from agent_platform_api.platform_health import write_worker_status

                last_success_at = time.time()
                write_worker_status(status, pid=os.getpid(), last_success_at=last_success_at)
            if not args.poll:
                return 0
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    except Exception as error:
        try:
            if os.environ.get("PLATFORM_WORKER_STATUS"):
                from agent_platform_api.platform_health import error_class, write_worker_status

                write_worker_status(
                    os.environ["PLATFORM_WORKER_STATUS"],
                    pid=os.getpid(),
                    alive=False,
                    error_class_name=error_class(error),
                    last_success_at=last_success_at,
                )
        except Exception:
            # Reporting failure must not expose the original exception through a traceback.
            pass
        print("FAIL: platform worker unavailable; durable work retained", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
