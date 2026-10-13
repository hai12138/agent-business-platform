"""Bounded explicit PostgreSQL metadata discovery; no arbitrary SQL or row sampling."""

import argparse
import os
import time
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--poll", action="store_true")
    parser.add_argument("--development-platform-access", action="store_true")
    args = parser.parse_args(argv)
    try:
        from agent_platform_api.authorization.configuration import (
            build_development_worker_authorization,
        )
        from agent_platform_api.capability.composition import build_capability_services

        from .settings import read_integration_settings

        settings = read_integration_settings()
        if settings is None:
            raise ValueError("discovery_worker_not_enabled")
        jobs = build_capability_services(
            os.environ["PLATFORM_DATABASE_URL"],
            settings,
            authorization=(
                build_development_worker_authorization()
                if args.development_platform_access
                else None
            ),
        ).discovery_jobs
        while True:
            for job in jobs.run_once():
                print(f"{job.id} {job.state}", flush=True)
            if not args.poll:
                return 0
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    except Exception:
        print("FAIL: discovery unavailable; durable jobs retained", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
