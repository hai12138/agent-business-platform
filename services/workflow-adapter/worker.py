"""Run a bounded TEST Runtime worker against explicit operator-provided configuration."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine  # noqa: E402
from agent_platform_api.authorization.errors import AccessDeniedError  # noqa: E402
from agent_platform_api.authorization.service import AuthorizationService  # noqa: E402
from agent_platform_api.capability.composition import build_capability_services  # noqa: E402
from agent_platform_api.capability.errors import CapabilityError  # noqa: E402
from agent_platform_api.capability.workflow import WorkflowCapabilityService  # noqa: E402
from agent_platform_api.integrations.settings import read_integration_settings  # noqa: E402
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory  # noqa: E402
from agent_platform_api.persistence.access_repository import PostgresAccessRepository  # noqa: E402
from agent_platform_api.persistence.business_repository import (  # noqa: E402
    PostgresBusinessRepository,
)
from agent_platform_api.persistence.capability_workflow_repository import (  # noqa: E402
    PostgresCapabilityWorkflowRepository,
)
from agent_platform_api.persistence.runtime_diagnostics import (  # noqa: E402
    PostgresRuntimeDiagnostics,
)
from agent_platform_api.persistence.runtime_observations import (  # noqa: E402
    PostgresRuntimeObservations,
)
from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople  # noqa: E402
from agent_platform_api.persistence.runtime_repository import (  # noqa: E402
    PostgresRuntimeRepository,
)
from agent_platform_api.persistence.task_command_repository import (  # noqa: E402
    PostgresTaskCommandRepository,
)
from agent_platform_api.persistence.task_repository import PostgresTaskRepository  # noqa: E402
from agent_platform_api.runtime.authorization import RuntimeAuthorization  # noqa: E402
from agent_platform_api.runtime.dispatch import RuntimeDispatcher  # noqa: E402
from agent_platform_api.runtime.monitor import RuntimeMonitor  # noqa: E402
from agent_platform_api.runtime.observation import RuntimeObserver  # noqa: E402
from agent_platform_api.runtime.task_action_service import TaskActionService  # noqa: E402
from agent_platform_api.runtime.task_dispatch import TaskDispatcher  # noqa: E402
from agent_platform_api.runtime.task_observer import TaskObserver  # noqa: E402
from agent_platform_api.runtime.task_service import HumanTaskService  # noqa: E402
from workflow_adapter import WorkflowEngineAdapter  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--poll", action="store_true", help="continuously observe the durable queue"
    )
    args = parser.parse_args()
    try:
        dsn = os.environ["PLATFORM_DATABASE_URL"]
        engine = WorkflowEngineAdapter(
            os.environ["FLOWABLE_REST_URL"],
            os.environ["FLOWABLE_ADMIN_USER"],
            os.environ["FLOWABLE_ADMIN_PASSWORD"],
        )
        health = engine.health(str(uuid4()))
        if health.error or health.engine_version not in ("8.0.0", "8.0.0.0"):
            print("FAIL: approved workflow engine unavailable", flush=True)
            return 1
        runtime = PostgresRuntimeRepository(dsn)
        authorization = RuntimeAuthorization(
            PostgresAccessRepository(dsn),
            PostgresPrincipalDirectory(dsn),
            AuthorizationService(CasbinAuthorizationEngine()),
        )
        dispatcher = RuntimeDispatcher(runtime, engine, authorization)
        human = HumanTaskService(
            PostgresTaskRepository(dsn),
            runtime,
            PostgresBusinessRepository(dsn),
            PostgresRuntimePeople(dsn),
            authorization,
        )
        observer = TaskObserver(human, engine)
        settings = read_integration_settings()
        capability_history = PostgresCapabilityWorkflowRepository(dsn) if settings else None
        capabilities = (
            WorkflowCapabilityService(
                runtime,
                human.versions,
                capability_history,
                build_capability_services(dsn, settings).runtime,
                engine,
            )
            if settings is not None and capability_history is not None
            else None
        )
        lifecycle = RuntimeObserver(
            runtime,
            human.versions,
            PostgresRuntimeObservations(dsn),
            engine,
            capability_history=capability_history,
        )
        tasks = TaskDispatcher(TaskActionService(human, PostgresTaskCommandRepository(dsn)), engine)
        monitor = RuntimeMonitor(observer, lifecycle, PostgresRuntimeDiagnostics(dsn))
        instance_cursor = None
        while True:
            for receipt in dispatcher.run_once():
                print(f"{receipt.id} {receipt.kind} {receipt.state}", flush=True)
            for receipt in tasks.run_once():
                print(f"{receipt.id} {receipt.kind} {receipt.state}", flush=True)
            instances = runtime.active_instances(after_id=instance_cursor)
            failed_observation = False
            for instance in instances:
                if capabilities is not None and instance.workflow_state == "running":
                    try:
                        for occurrence in capabilities.synchronize(instance.id):
                            result = capabilities.dispatch(occurrence.id)
                            print(f"{result.id} capability {result.state}", flush=True)
                    except (CapabilityError, AccessDeniedError):
                        failed_observation = True
                        print(
                            f"{instance.id} capability admission_or_correlation_denied", flush=True
                        )
                for diagnostic in monitor.synchronize(instance.id):
                    if diagnostic.failure:
                        failed_observation = True
                        print(
                            f"{instance.id} {diagnostic.scope} {diagnostic.failure.code}",
                            flush=True,
                        )
            instance_cursor = instances[-1].id if len(instances) == 100 else None
            if not args.poll:
                return 1 if failed_observation else 0
            time.sleep(1)  # Queue observation only; workflow Timers are executed by the engine.
    except KeyboardInterrupt:
        return 0
    except Exception:
        # No connection strings, credentials, provider bodies or business payloads in logs.
        print("FAIL: runtime worker stopped; durable receipts retained", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
