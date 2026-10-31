"""Development image qualification and bounded, redacted gate diagnostics."""

from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree


def workflow_gate_endpoint() -> str:
    """Reach only the fresh gate's IPv4 binding through an unambiguous localhost URL."""
    port = 18090
    addresses = {(family, address[0]) for family, _, _, _, address in socket.getaddrinfo(
        "localhost", port, type=socket.SOCK_STREAM,
    )}
    if (socket.AF_INET, "127.0.0.1") not in addresses or not addresses <= {
        (socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1"),
    }:
        raise ValueError("workflow_gate_localhost_resolution_unproven")
    if (socket.AF_INET6, "::1") in addresses:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.1)
            if probe.connect_ex(("::1", port)) == 0:
                raise ValueError("workflow_gate_unowned_ipv6_listener")
    return f"http://localhost:{port}/flowable-rest/service"


def require_fresh_project(
    project: str, volume_names: tuple[str, ...], command: Callable[[list[str]], str]
) -> None:
    """Reject even unlabelled same-name resources before an isolated qualification up."""
    queries = [
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            "label=com.docker.compose.project=" + project,
        ],
        [
            "docker",
            "volume",
            "ls",
            "-q",
            "--filter",
            "label=com.docker.compose.project=" + project,
        ],
        [
            "docker",
            "network",
            "ls",
            "-q",
            "--filter",
            "name=^" + re.escape(project + "_default") + "$",
        ],
    ]
    queries.extend(
        ["docker", "volume", "ls", "-q", "--filter", "name=^" + re.escape(name) + "$"]
        for name in volume_names
    )
    for query in queries:
        if command(query).strip():
            raise ValueError("fresh_workflow_gate_project_required")


def require_lifecycle_cases(suites: ElementTree.Element) -> None:
    expected = {
        "test_real_production_lifespan_task_history_and_unknown_recovery[" + mode + "]"
        for mode in ("success", "lost_start", "lost_complete", "revoke")
    }
    cases = list(suites.iter("testcase"))
    if len(cases) != 4 or {case.get("name") for case in cases} != expected:
        raise ValueError("production_lifecycle_incomplete_matrix")


def arm64_images(root: Path) -> dict[str, str]:
    profile = json.loads((root / "infra/images.arm64-dev.lock.json").read_text())
    if (
        profile.get("platform") != "linux/arm64"
        or profile.get("qualification_only") is not True
    ):
        raise ValueError("invalid_arm64_development_profile")
    expected = {
        "postgres": ("16.15-alpine3.24", "docker.io/library/postgres:16.15-alpine3.24"),
        "flowable-rest": ("8.0.0", "docker.io/flowable/flowable-rest:8.0.0"),
        "keycloak": ("26.7.4", "quay.io/keycloak/keycloak:26.7.4"),
        "node": ("24.13.0", "docker.io/library/node:24.13.0-bookworm-slim"),
    }
    images: dict[str, str] = {}
    for name, (version, prefix) in expected.items():
        item = profile["images"][name]
        reference = item["reference"]
        if item["version"] != version or not re.fullmatch(
            re.escape(prefix) + r"@sha256:[0-9a-f]{64}", reference
        ):
            raise ValueError("invalid_arm64_development_image")
        images[name] = reference
    return images


def arm64_compose(
    root: Path, project: str, env_file: Path, environment: dict[str, str]
) -> list[str]:
    """The supported composition seam; reject original projects before any Docker call."""
    if not re.fullmatch(
        r"(?:armdev-[a-z0-9][a-z0-9-]{1,54}|wf-gate-[a-f0-9]{12})", project
    ):
        raise ValueError("isolated_arm64_project_required")
    owned = (root / ".local").resolve()
    if not env_file.resolve().is_relative_to(owned) or not env_file.is_file():
        raise ValueError("owned_arm64_fixture_env_required")
    for name in tuple(environment):
        if name.startswith(("COMPOSE_", "ARM64_DEV_")):
            del environment[name]
    environment["ARM64_DEV_PROJECT"] = project
    return [
        "docker",
        "compose",
        "--env-file",
        str(env_file),
        "-p",
        project,
        "-f",
        str(root / "infra/compose.yaml"),
        "-f",
        str(root / "infra/compose.arm64-dev.yaml"),
    ]


def redact_output(value: str, secrets: tuple[str, ...] = ()) -> str:
    for secret in sorted((s for s in secrets if s), key=len, reverse=True):
        value = value.replace(secret, "[REDACTED]")
    value = re.sub(r"(://[^\s:/]+:)[^\s@]+(@)", r"\1[REDACTED]\2", value)
    value = re.sub(
        r"(?i)(authorization\s*[:=]\s*(?:bearer|basic)\s+)\S+", r"\1[REDACTED]", value
    )
    return value


@dataclass(frozen=True)
class GateResult:
    returncode: int
    seconds: float
    timed_out: bool
    output_tail: str


def run_runtime_gate(
    arguments: list[str],
    *,
    root: Path,
    environment: dict[str, str],
    output_path: Path,
    secrets: tuple[str, ...],
    timeout: float = 180,
) -> GateResult:
    """Stream progress without credentials; timeout kills only this owned process group."""
    started = time.monotonic()
    tail: deque[str] = deque(maxlen=256)
    with output_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            arguments,
            cwd=root,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=os.name == "posix",
        )
        assert process.stdout is not None

        def consume() -> None:
            assert process.stdout is not None
            for line in process.stdout:
                safe = redact_output(line, secrets)[:4096]
                tail.append(safe)
                log.write(safe)
                log.flush()
                print(safe, end="", flush=True)

        reader = threading.Thread(target=consume, daemon=True)
        reader.start()
        timed_out = False
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            process.wait()
        reader.join(timeout=5)
        if reader.is_alive():
            raise RuntimeError("runtime_gate_output_did_not_close")
        process.stdout.close()
    return GateResult(
        process.returncode,
        time.monotonic() - started,
        timed_out,
        "".join(tail)[-65536:],
    )
