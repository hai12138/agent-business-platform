"""Refresh only the existing dedicated Keycloak service; never initialize or grant."""

from __future__ import annotations

import json
import os
import platform
import stat
from pathlib import Path
from typing import Any

from .launch import (
    ROOT,
    SafeParser,
    approval_for_action,
    command,
    compose_plan,
    parse_local_launch_profile,
    validate_effective_compose,
)

THEME = ROOT / "infra/keycloak/themes/agent-business-platform"
TARGET = "/opt/keycloak/themes/agent-business-platform"
# Public deployment metadata only: never request Config.Env or process output.
INSPECT = '{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Config.Image}},"labels":{{json .Config.Labels}},"mounts":{{json .Mounts}},"ports":{{json .HostConfig.PortBindings}},"running":{{json .State.Running}},"started_at":{{json .State.StartedAt}}}'


def environment() -> dict[str, str]:
    if "SSLKEYLOGFILE" in os.environ:
        raise ValueError("tls_key_logging_denied")
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise ValueError("local_arm_mac_required")
    result = {
        key: os.environ[key]
        for key in ("PATH", "HOME", "LANG", "TMPDIR")
        if key in os.environ
    }
    endpoint = json.loads(
        command(
            [
                "docker",
                "context",
                "inspect",
                "--format",
                "{{json .Endpoints.docker.Host}}",
            ],
            result,
        )
    )
    if not isinstance(endpoint, str) or not endpoint.startswith("unix:///"):
        raise ValueError("local_docker_endpoint_required")
    return result


def private_envfile(plan: dict[str, Any]) -> Path:
    """Check metadata only; Docker Compose consumes the original service file privately."""
    path = ROOT / ".local/local-acceptance" / str(plan["project"]) / "services.env"
    info = path.lstat()
    if (
        path.resolve() != path
        or not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o600
        or info.st_nlink != 1
        or info.st_size > 16384
    ):
        raise ValueError("private_service_environment_required")
    parent = path.parent.stat()
    if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) != 0o700:
        raise ValueError("private_service_environment_required")
    return path


def snapshot(plan: dict[str, Any], env: dict[str, str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for service in plan["services"]:
        name = plan["project"] + "-" + service + "-1"
        value = json.loads(
            command(["docker", "inspect", "--format", INSPECT, name], env)
        )
        if (
            value["name"] != "/" + name
            or value["labels"].get("com.docker.compose.project") != plan["project"]
            or value["labels"].get("com.docker.compose.service") != service
            or value["running"] is not True
        ):
            raise ValueError("exact_running_dedicated_service_required")
        image = "keycloak" if service == "keycloak" else "postgres"
        if value["image"] != plan["images"][image]:
            raise ValueError("locked_existing_image_required")
        port, target = {
            "platform-db": (55434, 5432),
            "keycloak-db": (55435, 5432),
            "keycloak": (19445, 8443),
        }[service]
        if value["ports"] != {
            str(target) + "/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(port)}]
        }:
            raise ValueError("bounded_existing_ports_required")
        if service != "keycloak":
            volume = plan["resources"][
                "platform_volume" if service == "platform-db" else "identity_volume"
            ]
            mounts = value["mounts"]
            if (
                len(mounts) != 1
                or mounts[0]["Type"] != "volume"
                or mounts[0]["Name"] != volume
                or mounts[0]["Destination"] != "/var/lib/postgresql/data"
            ):
                raise ValueError("original_database_volume_required")
        result[service] = value
    return result


def validate_current_theme_mounts(
    current: dict[str, Any], config: dict[str, Any]
) -> None:
    expected = {
        (m["source"], m["target"]) for m in config["services"]["keycloak"]["volumes"]
    }
    mounts = current["keycloak"]["mounts"]
    actual = {(m["Source"], m["Destination"]) for m in mounts}
    if (
        actual not in (expected, expected - {(str(THEME), TARGET)})
        or len(mounts) != len(actual)
        or any(m["Type"] != "bind" or m["RW"] is not False for m in mounts)
    ):
        raise ValueError("existing_readonly_mounts_required")


def refresh(plan: dict[str, Any], approval: dict[str, Any]) -> dict[str, object]:
    approval_for_action(approval, plan["project"], "refresh_local_login_theme")
    env = environment()
    if (
        THEME.resolve() != THEME
        or not (THEME / "login/theme.properties").is_file()
        or any(path.is_symlink() for path in THEME.rglob("*"))
    ):
        raise ValueError("reviewed_local_theme_required")
    compose = [
        "docker",
        "compose",
        "--project-name",
        plan["project"],
        "--env-file",
        str(private_envfile(plan)),
        "--file",
        str(ROOT / "infra/local-acceptance/compose.yaml"),
    ]
    # The private normalized configuration is validated in memory, never printed/saved.
    config = json.loads(command(compose + ["config", "--format", "json"], env))
    mounts = {
        m["target"]: m["source"] for m in config["services"]["keycloak"]["volumes"]
    }
    validate_effective_compose(
        plan,
        config,
        mounts["/run/local-tls/certificate.pem"],
        mounts["/run/local-tls/private-key.pem"],
    )
    before = snapshot(plan, env)
    validate_current_theme_mounts(before, config)
    command(
        compose
        + [
            "up",
            "--detach",
            "--no-deps",
            "--force-recreate",
            "--pull",
            "never",
            "--wait",
            "--wait-timeout",
            "90",
            "keycloak",
        ],
        env,
    )
    after = snapshot(plan, env)
    validate_current_theme_mounts(after, config)
    if any(before[name] != after[name] for name in ("platform-db", "keycloak-db")):
        raise ValueError("database_service_changed")
    if not any(
        m["Source"] == str(THEME) and m["Destination"] == TARGET and not m["RW"]
        for m in after["keycloak"]["mounts"]
    ):
        raise ValueError("theme_mount_not_confirmed")
    return {
        "status": "THEME_MOUNTED_NOT_ACCEPTED",
        "project": plan["project"],
        "database_containers_unchanged": True,
        "client_selection": "HUMAN_ADMIN_REQUIRED",
        "grants_changed": False,
        "real_calls_allowed": False,
    }


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--profile", type=Path, required=True)
        parser.add_argument("--action", choices=("plan", "refresh"), default="plan")
        parser.add_argument("--operator-record", type=Path)
        args = parser.parse_args(argv)
        plan = compose_plan(
            parse_local_launch_profile(args.profile.read_text()),
            json.loads((ROOT / "infra/images.arm64-dev.lock.json").read_text()),
        )
        result: dict[str, object] = {
            "status": "PLAN_ONLY",
            "project": plan["project"],
            "operation": "refresh_only_keycloak",
            "client_selection": "HUMAN_ADMIN_REQUIRED",
            "grants_changed": False,
            "real_calls_allowed": False,
        }
        if args.action == "refresh":
            if args.operator_record is None:
                raise ValueError("explicit_operator_record_required")
            result = refresh(plan, json.loads(args.operator_record.read_text()))
        print(json.dumps(result))
        return 0
    except Exception:  # noqa: BLE001 -- no private config, paths or process output
        print(
            json.dumps(
                {"status": "THEME_REFRESH_NOT_CONFIRMED", "real_calls_allowed": False}
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
