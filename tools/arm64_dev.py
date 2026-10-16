"""Explicit isolated ARM development entry point; no arbitrary Compose arguments."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "services/workflow-adapter"))
from gate_support import arm64_compose


def main() -> int:
    if sys.argv[1:2] == ["local-acceptance-chrome"]:
        from local_acceptance.chrome import main as chrome_main
        return chrome_main(sys.argv[2:])
    if sys.argv[1:2] == ["local-acceptance-password"]:
        from local_acceptance.operator_password import main as password_main
        return password_main(sys.argv[2:])
    if sys.argv[1:2] == ["local-acceptance"]:
        from local_acceptance.launch import main as local_main
        return local_main(sys.argv[2:])
    if sys.argv[1:2] == ["local-acceptance-api"]:
        from local_acceptance.api import main as api_main
        return api_main(sys.argv[2:])
    if sys.argv[1:2] == ["local-acceptance-workflow"]:
        from local_acceptance.workflow_services import main as workflow_main
        return workflow_main(sys.argv[2:])
    if sys.argv[1:2] == ["local-acceptance-event-worker"]:
        from local_acceptance.event_worker import main as event_worker_main
        return event_worker_main(sys.argv[2:])
    if sys.argv[1:2] == ["local-acceptance-web"]:
        from local_acceptance.web import main as web_main
        return web_main(sys.argv[2:])
    if sys.argv[1:2] == ["local-acceptance-migrate"]:
        from local_acceptance.migrate import main as migrate_main
        return migrate_main(sys.argv[2:])
    if sys.argv[1:2] == ["local-acceptance-initialize"]:
        from local_acceptance.initialize import main as initialize_main
        return initialize_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument(
        "--service",
        action="append",
        choices=("platform-db", "keycloak", "flowable"),
        required=True,
    )
    parser.add_argument("--action", choices=("config", "up"), default="config")
    args = parser.parse_args()
    environment = dict(os.environ)
    try:
        compose = arm64_compose(ROOT, args.project, args.env_file, environment)
    except ValueError as error:
        parser.error(str(error))
    result = subprocess.run(
        compose + ["config", "--format", "json"],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        print("FAIL arm64_compose_configuration", file=sys.stderr)
        return 1
    config = json.loads(result.stdout)
    expected = {
        key: "arm64-dev-" + args.project + "-" + key
        for key in ("platform-db-data", "keycloak-db-data", "flowable-db-data")
    }
    if config["name"] != args.project or any(
        config["volumes"][key]["name"] != value for key, value in expected.items()
    ):
        print("FAIL arm64_project_or_volume_isolation", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {"project": config["name"], "volumes": expected, "action": args.action}
        )
    )
    if args.action == "config":
        return 0
    # New runs cannot adopt another task's existing project or volume, even a stopped one.
    for query in (
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            "label=com.docker.compose.project=" + args.project,
        ],
        [
            "docker",
            "volume",
            "ls",
            "-q",
            "--filter",
            "label=com.docker.compose.project=" + args.project,
        ],
    ):
        found = subprocess.run(
            query, env=environment, capture_output=True, text=True, check=False
        )
        if found.returncode or found.stdout.strip():
            print("FAIL fresh_arm64_project_required", file=sys.stderr)
            return 1
    for name in expected.values():
        found = subprocess.run(
            ["docker", "volume", "ls", "-q", "--filter", "name=^" + name + "$"],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        if found.returncode or found.stdout.strip():
            print("FAIL fresh_arm64_volume_required", file=sys.stderr)
            return 1
    return subprocess.run(
        compose
        + [
            "up",
            "--detach",
            "--pull",
            "never",
            "--wait",
            "--wait-timeout",
            "90",
            *args.service,
        ],
        cwd=ROOT,
        env=environment,
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
