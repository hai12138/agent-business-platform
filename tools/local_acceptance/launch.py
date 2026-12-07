"""Closed, explicit new-resource launcher. Default plan never reads TLS or starts services."""

from __future__ import annotations

import argparse
import json
import os
import platform
import secrets
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NoReturn

from .preflight import MAX_PROFILE_BYTES, _unique_object, validate_profile
from .tls_paths import validate_tls_paths

ROOT = Path(__file__).resolve().parents[2]
PORTS = {
    "web": 19443,
    "api": 19444,
    "identity": 19445,
    "platform_database": 55434,
    "identity_database": 55435,
}
ORIGINS = {
    name: f"https://localhost:{PORTS[name]}" for name in ("web", "api", "identity")
}
ISSUER = ORIGINS["identity"] + "/realms/local-acceptance-manual"


def override_ports(*, api: int | None = None, platform_database: int | None = None) -> None:
    """Rehearsal only: moves the API listener and the platform database to other loopback ports.

    The shared constants are changed in place, so the profile validation, the closed API
    environment check and the database connection all follow. The launch profile file handed to the
    API must carry the same ports and origins."""
    if api is not None:
        PORTS["api"] = api
        ORIGINS["api"] = f"https://localhost:{api}"
    if platform_database is not None:
        PORTS["platform_database"] = platform_database


def keycloak_user() -> str:
    uid = os.getuid()
    if type(uid) is not int or uid <= 0:
        raise ValueError("nonroot_local_uid_required")
    return str(uid) + ":0"


def parse_local_launch_profile(text: str) -> dict[str, Any]:
    if validate_profile(text)["status"] != "PREPARED_WITH_GATES":
        raise ValueError("invalid_local_profile")
    value: dict[str, Any] = json.loads(text, object_pairs_hook=_unique_object)
    if (
        value["ports"] != PORTS
        or value["origins"] != ORIGINS
        or value["issuer"] != ISSUER
        or value["bind_address"] != "127.0.0.1"
    ):
        raise ValueError("fixed_local_profile_required")
    return value


def compose_plan(profile: dict[str, Any], lock: dict[str, Any]) -> dict[str, Any]:
    profile = parse_local_launch_profile(json.dumps(profile))
    if lock["platform"] != "linux/arm64" or lock["production_consumption"] is not False:
        raise ValueError("arm_development_lock_required")
    images = {
        name: lock["images"][name]["reference"] for name in ("postgres", "keycloak")
    }
    if any(
        "@sha256:" not in ref or len(ref.rsplit("@sha256:", 1)[1]) != 64
        for ref in images.values()
    ):
        raise ValueError("locked_images_required")
    return {
        "project": profile["resources"]["project"],
        "resources": profile["resources"],
        "ports": PORTS,
        "origins": ORIGINS,
        "issuer": ISSUER,
        "images": images,
        "services": ["platform-db", "keycloak-db", "keycloak"],
        "real_calls_allowed": False,
        "automatic_migrations_or_grants": False,
    }


def approval_for_start(value: dict[str, Any], project: str) -> None:
    approval_for_action(value, project, "start_isolated_local_services")


def approval_for_action(value: dict[str, Any], project: str, action: str) -> None:
    required = {"action", "project", "approved_by", "approval_reference", "expires_at"}
    if (
        set(value) != required
        or value["action"] != action
        or value["project"] != project
        or not isinstance(value["approved_by"], str)
        or not value["approved_by"].strip()
        or not isinstance(value["approval_reference"], str)
        or not value["approval_reference"].strip()
    ):
        raise ValueError("explicit_operator_start_record_required")
    expires = datetime.fromisoformat(value["expires_at"])
    if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
        raise ValueError("operator_start_record_expired")


def command(arguments: list[str], environment: dict[str, str]) -> str:
    result = subprocess.run(
        arguments,
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    if result.returncode:
        raise ValueError("local_command_failed")
    return result.stdout


def require_fresh_resources(plan: dict[str, Any], environment: dict[str, str]) -> None:
    endpoint = json.loads(
        command(
            [
                "docker",
                "context",
                "inspect",
                "--format",
                "{{json .Endpoints.docker.Host}}",
            ],
            environment,
        )
    )
    if not isinstance(endpoint, str) or not endpoint.startswith("unix:///"):
        raise ValueError("local_docker_endpoint_required")
    for args in (
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            "label=com.docker.compose.project=" + plan["project"],
        ],
        [
            "docker",
            "volume",
            "ls",
            "-q",
            "--filter",
            "label=com.docker.compose.project=" + plan["project"],
        ],
        [
            "docker",
            "network",
            "ls",
            "-q",
            "--filter",
            "label=com.docker.compose.project=" + plan["project"],
        ],
        [
            "docker",
            "network",
            "ls",
            "-q",
            "--filter",
            "name=^" + plan["project"] + "_default$",
        ],
        *(
            [
                "docker",
                "volume",
                "ls",
                "-q",
                "--filter",
                "name=^" + plan["resources"][key] + "$",
            ]
            for key in ("platform_volume", "identity_volume")
        ),
    ):
        if command(args, environment).strip():
            raise ValueError("fresh_local_resources_required")
    for port in PORTS.values():
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", port))


def validate_effective_compose(
    plan: dict[str, Any], config: dict[str, Any], certificate: str, private_key: str
) -> None:
    services = config["services"]
    if services["keycloak"].get("user") != keycloak_user():
        raise ValueError("nonroot_owned_keycloak_user_required")
    if config["name"] != plan["project"] or set(services) != set(plan["services"]):
        raise ValueError("local_compose_mismatch")
    expected_ports = {
        "platform-db": (55434, 5432),
        "keycloak-db": (55435, 5432),
        "keycloak": (19445, 8443),
    }
    for name, service in services.items():
        ports = service["ports"]
        published, target = expected_ports[name]
        if (
            service["platform"] != "linux/arm64"
            or service["image"]
            != plan["images"]["keycloak" if name == "keycloak" else "postgres"]
            or len(ports) != 1
            or ports[0]["host_ip"] != "127.0.0.1"
            or str(ports[0]["published"]) != str(published)
            or ports[0]["target"] != target
            or service.get("privileged")
            or service.get("network_mode")
            or service.get("build")
            or service.get("devices")
            or service.get("cap_add")
        ):
            raise ValueError("local_compose_mismatch")
        if name != "keycloak":
            expected_volume = (
                "platform-data" if name == "platform-db" else "identity-data"
            )
            mounts = service["volumes"]
            if (
                len(mounts) != 1
                or mounts[0]["type"] != "volume"
                or mounts[0]["source"] != expected_volume
                or mounts[0]["target"] != "/var/lib/postgresql/data"
            ):
                raise ValueError("local_database_mount_mismatch")
    if set(config["volumes"]) != {"platform-data", "identity-data"}:
        raise ValueError("local_volume_mismatch")
    for label, key in (
        ("platform-data", "platform_volume"),
        ("identity-data", "identity_volume"),
    ):
        if config["volumes"][label]["name"] != plan["resources"][key] or config[
            "volumes"
        ][label].get("external"):
            raise ValueError("local_volume_mismatch")
    default_network = {"name": plan["project"] + "_default"}
    # Compose 5.5.1 materializes an empty default IPAM object. Accept only this
    # equivalent encoding, never custom IPAM, external networks or other options.
    if config.get("networks") not in (
        {"default": default_network},
        {"default": default_network | {"ipam": {}}},
    ):
        raise ValueError("fresh_default_network_required")
    expected_mounts = {
        (certificate, "/run/local-tls/certificate.pem"),
        (private_key, "/run/local-tls/private-key.pem"),
        (
            str(ROOT / "infra/keycloak/themes/agent-business-platform"),
            "/opt/keycloak/themes/agent-business-platform",
        ),
    }
    mounts = services["keycloak"]["volumes"]
    if (
        len(mounts) != 3
        or {(m["source"], m["target"]) for m in mounts} != expected_mounts
    ):
        raise ValueError("local_tls_mount_mismatch")
    if any(m["type"] != "bind" or m.get("read_only") is not True for m in mounts):
        raise ValueError("readonly_tls_required")
    identity = services["keycloak"]["environment"]
    if (
        identity["KC_HTTP_ENABLED"] != "false"
        or identity["KC_HOSTNAME"] != ORIGINS["identity"]
        or identity["KC_HOSTNAME_STRICT"] != "true"
        or services["keycloak"]["command"] != ["start"]
    ):
        raise ValueError("identity_https_required")


def start(plan: dict[str, Any], certificate: Path, private_key: Path) -> None:
    if "SSLKEYLOGFILE" in os.environ:
        raise ValueError("tls_key_logging_denied")
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise ValueError("local_arm_mac_required")
    # Ignore COMPOSE/DOCKER/proxy/loader overrides. Inspect the remaining default context.
    environment = {
        key: os.environ[key]
        for key in ("PATH", "HOME", "LANG", "TMPDIR")
        if key in os.environ
    }
    require_fresh_resources(plan, environment)
    certificate, private_key = validate_tls_paths(certificate, private_key)
    sys.path.insert(0, str(ROOT / "apps/api"))
    from agent_platform_api.local_credential_server import verify_server_tls

    verify_server_tls(ORIGINS["identity"], str(certificate), str(private_key))
    from .operator_password import bootstrap_password

    # Human chooses this account's password; only new database service credentials
    # are generated. No password is accepted in command-line arguments or output.
    password = bootstrap_password({"resources": plan["resources"]})
    state = ROOT / ".local/local-acceptance" / plan["project"]
    if not state.resolve().is_relative_to((ROOT / ".local").resolve()):
        raise ValueError("owned_state_directory_required")
    state.mkdir(parents=True, exist_ok=False, mode=0o700)
    values = {
        "LOCAL_POSTGRES_IMAGE": plan["images"]["postgres"],
        "LOCAL_KEYCLOAK_IMAGE": plan["images"]["keycloak"],
        "LOCAL_KEYCLOAK_UID": keycloak_user().split(":")[0],
        "LOCAL_PLATFORM_DATABASE": plan["resources"]["platform_database"],
        "LOCAL_IDENTITY_DATABASE": plan["resources"]["identity_database"],
        "LOCAL_PLATFORM_VOLUME": plan["resources"]["platform_volume"],
        "LOCAL_IDENTITY_VOLUME": plan["resources"]["identity_volume"],
        "LOCAL_PLATFORM_PASSWORD": secrets.token_urlsafe(32),
        "LOCAL_IDENTITY_PASSWORD": secrets.token_urlsafe(32),
        "LOCAL_BOOTSTRAP_PASSWORD": password,
        "LOCAL_CERTIFICATE": str(certificate),
        "LOCAL_PRIVATE_KEY": str(private_key),
    }
    if any(any(c in value for c in "\r\n'$") for value in values.values()):
        raise ValueError("local_environment_value_invalid")
    envfile = state / "services.env"
    with open(
        envfile,
        "x",
        encoding="utf-8",
        opener=lambda path, flags: os.open(path, flags, 0o600),
    ) as stream:
        stream.write(
            "\n".join(key + "='" + value + "'" for key, value in values.items()) + "\n"
        )
    compose = [
        "docker",
        "compose",
        "--project-name",
        plan["project"],
        "--env-file",
        str(envfile),
        "--file",
        str(ROOT / "infra/local-acceptance/compose.yaml"),
    ]
    effective = json.loads(
        command(compose + ["config", "--format", "json"], environment)
    )
    validate_effective_compose(plan, effective, str(certificate), str(private_key))
    command(
        compose
        + ["up", "--detach", "--pull", "never", "--wait", "--wait-timeout", "90"],
        environment,
    )
    # No automatic cleanup on failure/success, migration, realm import, binding or grant.


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ValueError("invalid_local_launch_arguments")


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--profile", type=Path, required=True)
        parser.add_argument("--action", choices=("plan", "up"), default="plan")
        parser.add_argument("--operator-record", type=Path)
        parser.add_argument("--certificate", type=Path)
        parser.add_argument("--private-key", type=Path)
        args = parser.parse_args(argv)
        with args.profile.open("rb") as stream:
            text = stream.read(MAX_PROFILE_BYTES + 1).decode("utf-8")
        plan = compose_plan(
            parse_local_launch_profile(text),
            json.loads((ROOT / "infra/images.arm64-dev.lock.json").read_text()),
        )
        if args.action == "up":
            if (
                args.operator_record is None
                or args.certificate is None
                or args.private_key is None
            ):
                raise ValueError("explicit_operator_start_record_and_tls_required")
            approval_for_start(
                json.loads(
                    args.operator_record.read_text(), object_pairs_hook=_unique_object
                ),
                plan["project"],
            )
            start(plan, args.certificate, args.private_key)
        print(
            json.dumps(
                {
                    "status": "PLAN_ONLY"
                    if args.action == "plan"
                    else "STARTED_NOT_ACCEPTED",
                    **plan,
                }
            )
        )
        return 0
    except Exception:  # noqa: BLE001 -- redact private process/configuration diagnostics
        print(
            json.dumps(
                {"status": "LOCAL_START_NOT_CONFIRMED", "real_calls_allowed": False}
            )
        )
        return 2
