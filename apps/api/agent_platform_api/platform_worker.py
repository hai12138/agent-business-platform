"""Standard platform worker. Conversation and Analyst loops only; no Gateway or provider."""

import argparse
import os
import time
from collections.abc import Sequence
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
from agent_platform_api.batch_isolation import IsolatedBatch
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


class PlatformWorker:
    """One round of the accepted loops. An infrastructure error stops the round."""

    def __init__(
        self, conversation: ConversationRuntimeWorker, analyst: AnalystGenerationWorker
    ) -> None:
        self.conversation, self.analyst = conversation, analyst

    def run_once(self, limit: int = 100) -> tuple[IsolatedBatch[object], IsolatedBatch[object]]:
        conversation = self.conversation.run_once(limit)
        return conversation, self.analyst.run_once(limit)


def create_worker_app() -> FastAPI:
    """Production graph with the accepted runtime loops. Policy and engines stay off."""
    return create_production_app(
        agent_runtime_management_enabled=True,
        business_policy_management_enabled=False,
        business_policy_runtime_enabled=False,
        model_credentials_enabled=False,
        model_credential_reveal_enabled=False,
    )


def build_worker(application: FastAPI) -> PlatformWorker:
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
    )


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
    try:
        application = create_worker_app()
        worker = build_worker(application)
        while True:
            conversation, analyst = worker.run_once(args.limit)
            _report("conversation", conversation)
            _report("analyst", analyst)
            if not args.poll:
                return 0
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    except Exception:
        print("FAIL: platform worker unavailable; durable work retained", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
