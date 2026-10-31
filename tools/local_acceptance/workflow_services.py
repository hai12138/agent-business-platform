"""Closed, explicit Flowable REST project beside the local acceptance services; plan by default."""

from __future__ import annotations

import json
import os
import platform
import secrets
import socket
import stat
from pathlib import Path
from typing import Any

from .launch import (
    ROOT,
    SafeParser,
    approval_for_action,
    command,
    parse_local_launch_profile,
)
from .preflight import MAX_PROFILE_BYTES, _unique_object
from .workflow_engine import SCHEMA_VERSION, read_workflow_engine_file

ACTION = "start_local_workflow_engine"
PORT = 19446
BASE_URL = f"http://127.0.0.1:{PORT}/flowable-rest/service"
ADMIN = "local-workflow-admin"
COMPOSE = ROOT / "infra/local-acceptance/workflow-compose.yaml"
_DENIED = ("privileged", "network_mode", "build", "devices", "cap_add", "pid", "ipc")


def workflow_plan(profile: dict[str, Any], lock: dict[str, Any]) -> dict[str, Any]:
    profile = parse_local_launch_profile(json.dumps(profile))
    if lock["platform"] != "linux/arm64" or lock["production_consumption"] is not False:
        raise ValueError("arm_development_lock_required")
    images = {name: lock["images"][name]["reference"] for name in ("postgres", "flowable-rest")}
    if any(
        "@sha256:" not in ref or len(ref.rsplit("@sha256:", 1)[1]) != 64 for ref in images.values()
    ):
        raise ValueError("locked_images_required")
    project = profile["resources"]["project"]
    return {
        "project": project + "_workflow",
        "owner_project": project,
        "volume": project + "_workflow_engine_data",
        "port": PORT,
        "base_url": BASE_URL,
        "images": images,
        "services": ["flowable-db", "flowable"],
        "qualification_only": lock.get("qualification_only") is True,
        "real_calls_allowed": False,
        "automatic_migrations_or_grants": False,
    }


def validate_engine_destination(path: Path) -> None:
    """The engine file is written once, outside the repository, in a 0700 owner directory."""
    if not path.is_absolute() or ".." in path.parts or path.is_relative_to(ROOT.resolve()):
        raise ValueError("workflow_engine_destination_invalid")
    parent = os.lstat(path.parent)
    if (
        not stat.S_ISDIR(parent.st_mode)
        or parent.st_uid != os.getuid()
        or stat.S_IMODE(parent.st_mode) != 0o700
        or os.path.lexists(path)
    ):
        raise ValueError("workflow_engine_destination_invalid")


def require_fresh_workflow_resources(plan: dict[str, Any], environment: dict[str, str]) -> None:
    endpoint = json.loads(
        command(
            ["docker", "context", "inspect", "--format", "{{json .Endpoints.docker.Host}}"],
            environment,
        )
    )
    if not isinstance(endpoint, str) or not endpoint.startswith("unix:///"):
        raise ValueError("local_docker_endpoint_required")
    label = "label=com.docker.compose.project=" + plan["project"]
    for args in (
        ["docker", "ps", "-aq", "--filter", label],
        ["docker", "volume", "ls", "-q", "--filter", label],
        ["docker", "network", "ls", "-q", "--filter", label],
        ["docker", "network", "ls", "-q", "--filter", "name=^" + plan["project"] + "_default$"],
        ["docker", "volume", "ls", "-q", "--filter", "name=^" + plan["volume"] + "$"],
    ):
        if command(args, environment).strip():
            raise ValueError("fresh_workflow_resources_required")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", PORT))


def validate_effective_workflow_compose(
    plan: dict[str, Any], config: dict[str, Any], values: dict[str, str]
) -> None:
    services = config["services"]
    if config["name"] != plan["project"] or set(services) != set(plan["services"]):
        raise ValueError("workflow_compose_mismatch")
    for name, service in services.items():
        image = plan["images"]["flowable-rest" if name == "flowable" else "postgres"]
        if (
            service["platform"] != "linux/arm64"
            or service["image"] != image
            or any(service.get(key) for key in _DENIED)
        ):
            raise ValueError("workflow_compose_mismatch")
    database, engine = services["flowable-db"], services["flowable"]
    mounts = database.get("volumes", [])
    if (
        database.get("ports")
        or len(mounts) != 1
        or mounts[0]["type"] != "volume"
        or mounts[0]["source"] != "engine-data"
        or mounts[0]["target"] != "/var/lib/postgresql/data"
        or engine.get("volumes")
    ):
        raise ValueError("workflow_database_mount_mismatch")
    ports = engine.get("ports", [])
    if (
        len(ports) != 1
        or ports[0]["host_ip"] != "127.0.0.1"
        or str(ports[0]["published"]) != str(PORT)
        or ports[0]["target"] != 8080
    ):
        raise ValueError("workflow_engine_port_mismatch")
    settings = engine["environment"]
    if (
        settings["SPRING_DATASOURCE_URL"]
        != "jdbc:postgresql://flowable-db:5432/local_workflow_engine"
        or settings["SPRING_DATASOURCE_PASSWORD"] != values["LOCAL_WORKFLOW_DB_PASSWORD"]
        or settings["FLOWABLE_REST_APP_ADMIN_USER_ID"] != ADMIN
        or settings["FLOWABLE_REST_APP_ADMIN_PASSWORD"] != values["LOCAL_WORKFLOW_ADMIN_PASSWORD"]
        or settings["FLOWABLE_REST_APP_CREATE_DEMO_DEFINITIONS"] != "false"
    ):
        raise ValueError("workflow_engine_settings_mismatch")
    volumes = config.get("volumes", {})
    if (
        set(volumes) != {"engine-data"}
        or volumes["engine-data"]["name"] != plan["volume"]
        or volumes["engine-data"].get("external")
    ):
        raise ValueError("workflow_volume_mismatch")
    default_network = {"name": plan["project"] + "_default"}
    if config.get("networks") not in (
        {"default": default_network},
        {"default": default_network | {"ipam": {}}},
    ):
        raise ValueError("fresh_default_network_required")


def _write_private(path: Path, text: str) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(text)


def start(plan: dict[str, Any], engine_file: Path) -> None:
    if "SSLKEYLOGFILE" in os.environ:
        raise ValueError("tls_key_logging_denied")
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise ValueError("local_arm_mac_required")
    validate_engine_destination(engine_file)
    # Ignore COMPOSE/DOCKER/proxy/loader overrides. Inspect the remaining default context.
    environment = {
        key: os.environ[key] for key in ("PATH", "HOME", "LANG", "TMPDIR") if key in os.environ
    }
    require_fresh_workflow_resources(plan, environment)
    state = ROOT / ".local/local-acceptance" / plan["owner_project"] / "workflow"
    if not state.resolve().is_relative_to((ROOT / ".local").resolve()):
        raise ValueError("owned_state_directory_required")
    state.mkdir(parents=True, exist_ok=False, mode=0o700)
    values = {
        "LOCAL_POSTGRES_IMAGE": plan["images"]["postgres"],
        "LOCAL_FLOWABLE_IMAGE": plan["images"]["flowable-rest"],
        "LOCAL_WORKFLOW_VOLUME": plan["volume"],
        "LOCAL_WORKFLOW_DB_PASSWORD": secrets.token_urlsafe(32),
        "LOCAL_WORKFLOW_ADMIN_PASSWORD": secrets.token_urlsafe(32),
    }
    envfile = state / "workflow.env"
    _write_private(
        envfile, "\n".join(key + "='" + value + "'" for key, value in values.items()) + "\n"
    )
    compose = [
        "docker",
        "compose",
        "--project-name",
        plan["project"],
        "--env-file",
        str(envfile),
        "--file",
        str(COMPOSE),
    ]
    effective = json.loads(command(compose + ["config", "--format", "json"], environment))
    validate_effective_workflow_compose(plan, effective, values)
    _write_private(
        engine_file,
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "base_url": BASE_URL,
                "username": ADMIN,
                "password": values["LOCAL_WORKFLOW_ADMIN_PASSWORD"],
            }
        ),
    )
    read_workflow_engine_file(engine_file)
    command(
        compose + ["up", "--detach", "--pull", "never", "--wait", "--wait-timeout", "180"],
        environment,
    )
    # No automatic cleanup on failure/success, deployment, grant or platform migration.


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--profile", type=Path, required=True)
        parser.add_argument("--action", choices=("plan", "up"), default="plan")
        parser.add_argument("--operator-record", type=Path)
        parser.add_argument("--engine-file", type=Path)
        args = parser.parse_args(argv)
        with args.profile.open("rb") as stream:
            text = stream.read(MAX_PROFILE_BYTES + 1).decode("utf-8")
        plan = workflow_plan(
            parse_local_launch_profile(text),
            json.loads((ROOT / "infra/images.arm64-dev.lock.json").read_text()),
        )
        if args.action == "up":
            if args.operator_record is None or args.engine_file is None:
                raise ValueError("explicit_operator_record_and_engine_file_required")
            approval_for_action(
                json.loads(args.operator_record.read_text(), object_pairs_hook=_unique_object),
                plan["owner_project"],
                ACTION,
            )
            start(plan, args.engine_file.absolute())
        status = "PLAN_ONLY" if args.action == "plan" else "STARTED_NOT_ACCEPTED"
        print(json.dumps({"status": status, **plan}))
        return 0
    except Exception:  # noqa: BLE001 -- redact private process/configuration diagnostics
        print(json.dumps({"status": "LOCAL_WORKFLOW_NOT_CONFIRMED", "real_calls_allowed": False}))
        return 2
