"""Bounded candidate-test worker; Event specimens enter through the signed inbound API."""

import argparse
import os
import time
from collections.abc import Sequence
from typing import Protocol

from .testing import ContractTesting, ContractTestRun


class ContractTestQueue(Protocol):
    def pending(self, limit: int = 100) -> tuple[ContractTestRun, ...]: ...


class CapabilityTestWorker:
    def __init__(self, testing: ContractTesting, queue: ContractTestQueue) -> None:
        self.testing, self.queue = testing, queue

    def run_once(self, limit: int = 100) -> tuple[ContractTestRun, ...]:
        # Dispatch owns the durable claim/current-admission boundary. Queue observation alone
        # neither claims work nor retries interrupted external writes.
        return tuple(self.testing.dispatch(run.id) for run in self.queue.pending(limit))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--poll", action="store_true", help="continuously observe queued TEST runs")
    parser.add_argument("--development-platform-access", action="store_true")
    args = parser.parse_args(argv)
    try:
        from agent_platform_api.authorization.configuration import (
            build_development_worker_authorization,
        )
        from agent_platform_api.integrations.settings import read_integration_settings
        from agent_platform_api.persistence.capability_test_repository import (
            PostgresCapabilityTestRepository,
        )

        from .composition import build_capability_services

        settings = read_integration_settings()
        if settings is None:
            raise ValueError("capability_worker_not_enabled")
        dsn = os.environ["PLATFORM_DATABASE_URL"]
        services = build_capability_services(
            dsn,
            settings,
            authorization=(
                build_development_worker_authorization()
                if args.development_platform_access
                else None
            ),
        )
        worker = CapabilityTestWorker(services.testing, PostgresCapabilityTestRepository(dsn))
        while True:
            for run in worker.run_once():
                print(f"{run.id} {run.state}", flush=True)
            if not args.poll:
                return 0
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    except Exception:
        print("FAIL: capability worker unavailable; durable tests retained", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
