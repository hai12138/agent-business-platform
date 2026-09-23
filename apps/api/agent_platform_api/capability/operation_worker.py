"""Bounded explicit reconcile/compensate intents; no automatic unknown-write recovery."""

import argparse
import os
import time
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--poll", action="store_true")
    args = parser.parse_args(argv)
    try:
        from agent_platform_api.integrations.settings import read_integration_settings

        from .composition import build_capability_services

        settings = read_integration_settings()
        if settings is None:
            raise ValueError("capability_operations_not_enabled")
        operations = build_capability_services(
            os.environ["PLATFORM_DATABASE_URL"], settings
        ).operations
        while True:
            for operation in operations.run_once():
                print(f"{operation.id} {operation.state}", flush=True)
            if not args.poll:
                return 0
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    except Exception:
        print("FAIL: capability operations unavailable; durable intents retained", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
