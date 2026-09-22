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
from agent_platform_api.authorization.service import AuthorizationService  # noqa: E402
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory  # noqa: E402
from agent_platform_api.persistence.access_repository import PostgresAccessRepository  # noqa: E402
from agent_platform_api.persistence.runtime_repository import (  # noqa: E402
    PostgresRuntimeRepository,
)
from agent_platform_api.runtime.authorization import RuntimeAuthorization  # noqa: E402
from agent_platform_api.runtime.dispatch import RuntimeDispatcher  # noqa: E402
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
        dispatcher = RuntimeDispatcher(
            PostgresRuntimeRepository(dsn),
            engine,
            RuntimeAuthorization(
                PostgresAccessRepository(dsn),
                PostgresPrincipalDirectory(dsn),
                AuthorizationService(CasbinAuthorizationEngine()),
            ),
        )
        while True:
            for receipt in dispatcher.run_once():
                print(f"{receipt.id} {receipt.kind} {receipt.state}", flush=True)
            if not args.poll:
                return 0
            time.sleep(1)  # Queue observation only; workflow Timers are executed by the engine.
    except KeyboardInterrupt:
        return 0
    except Exception:
        # No connection strings, credentials, provider bodies or business payloads in logs.
        print("FAIL: runtime worker stopped; durable receipts retained", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
