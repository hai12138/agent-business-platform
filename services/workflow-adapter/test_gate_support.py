from __future__ import annotations

import os
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest
from gate_support import (
    arm64_compose,
    arm64_images,
    redact_output,
    require_fresh_project,
    require_lifecycle_cases,
    run_runtime_gate,
)


@pytest.mark.parametrize("collision", range(6))
def test_fresh_gate_rejects_label_and_exact_unlabelled_resource_collisions(
    collision: int,
) -> None:
    queries: list[list[str]] = []

    def command(query: list[str]) -> str:
        queries.append(query)
        return "preexisting-resource" if len(queries) - 1 == collision else ""

    with pytest.raises(ValueError, match="fresh_workflow_gate_project_required"):
        require_fresh_project(
            "wf-gate-012345abcdef",
            ("volume-one", "volume-two", "volume-three"),
            command,
        )
    assert len(queries) == collision + 1
    if collision >= 3:
        assert (
            queries[-1][-1]
            == "name=^volume\\-" + ("one", "two", "three")[collision - 3] + "$"
        )


def test_fresh_gate_checks_every_exact_volume_and_network_and_propagates_tool_failure() -> (
    None
):
    queries: list[list[str]] = []

    def command(query: list[str]) -> str:
        queries.append(query)
        return ""

    require_fresh_project("wf-gate-012345abcdef", ("volume",), command)
    assert len(queries) == 4
    assert queries[2][-1] == r"name=^wf\-gate\-012345abcdef_default$"

    def failed(query: list[str]) -> str:
        raise RuntimeError("unavailable")

    with pytest.raises(RuntimeError, match="unavailable"):
        require_fresh_project("wf-gate-012345abcdef", ("volume",), failed)


@pytest.mark.parametrize(
    "mutation", ["complete", "selected_one", "duplicate", "unknown"]
)
def test_lifecycle_junit_requires_the_four_exact_scenarios(mutation: str) -> None:
    modes = ["success", "lost_start", "lost_complete", "revoke"]
    if mutation == "selected_one":
        modes = modes[:1]
    elif mutation == "duplicate":
        modes[3] = "success"
    elif mutation == "unknown":
        modes[3] = "unverified"
    suites = ElementTree.Element("testsuites")
    suite = ElementTree.SubElement(suites, "testsuite")
    for mode in modes:
        ElementTree.SubElement(
            suite,
            "testcase",
            name=(
                "test_real_production_lifespan_task_history_and_unknown_recovery["
                + mode
                + "]"
            ),
        )
    if mutation == "complete":
        require_lifecycle_cases(suites)
    else:
        with pytest.raises(ValueError, match="production_lifecycle_incomplete_matrix"):
            require_lifecycle_cases(suites)


def test_redaction_retains_failure_evidence_without_credentials() -> None:
    value = (
        "FAILED test_recovery token=generated-fixture-secret "
        "postgresql://test:synthetic-password@127.0.0.1/db "
        "Authorization: Bearer synthetic-bearer"
    )
    safe = redact_output(value, ("generated-fixture-secret",))
    assert "FAILED test_recovery" in safe
    for secret in (
        "generated-fixture-secret",
        "synthetic-password",
        "synthetic-bearer",
    ):
        assert secret not in safe


def test_timeout_retains_partial_redacted_progress(tmp_path: Path) -> None:
    log = tmp_path / "gate.log"
    result = run_runtime_gate(
        [
            sys.executable,
            "-u",
            "-c",
            "import time; print('test_wait fixture-secret'); time.sleep(20)",
        ],
        root=tmp_path,
        environment=dict(os.environ),
        output_path=log,
        secrets=("fixture-secret",),
        timeout=0.5,
    )
    assert result.timed_out and result.returncode != 0
    assert result.seconds < 5
    assert "test_wait [REDACTED]" in result.output_tail
    assert "fixture-secret" not in log.read_text()


def test_completed_failure_is_not_a_timeout_or_success(tmp_path: Path) -> None:
    result = run_runtime_gate(
        [
            sys.executable,
            "-u",
            "-c",
            "print('FAILED test_restore'); raise SystemExit(3)",
        ],
        root=tmp_path,
        environment=dict(os.environ),
        output_path=tmp_path / "gate.log",
        secrets=(),
    )
    assert result.returncode == 3 and not result.timed_out
    assert "FAILED test_restore" in result.output_tail


def test_overlay_images_match_the_independent_qualification_lock() -> None:
    root = Path(__file__).resolve().parents[2]
    images = arm64_images(root)
    overlay = (root / "infra/compose.arm64-dev.yaml").read_text()
    for component in ("postgres", "flowable-rest", "keycloak"):
        assert images[component] in overlay
    assert (
        images["postgres"]
        in (root / "infra/compose.s1-test.arm64-dev.yaml").read_text()
    )


@pytest.mark.parametrize(
    "project",
    [
        "agent-business-platform",
        "macresume-20261008-s1",
        "default",
        "",
        "../armdev-test",
    ],
)
def test_original_or_unsafe_project_is_rejected_before_docker(
    tmp_path: Path, project: str
) -> None:
    with pytest.raises(ValueError, match="isolated_arm64_project_required"):
        arm64_compose(tmp_path, project, tmp_path / "missing.env", {})


def test_supported_composition_clears_ambient_project_overrides(tmp_path: Path) -> None:
    fixture = tmp_path / ".local" / "compose.env"
    fixture.parent.mkdir()
    fixture.write_text("SYNTHETIC_FIXTURE=1\n")
    environment = {
        "COMPOSE_PROJECT_NAME": "agent-business-platform",
        "ARM64_DEV_PROJECT": "original",
        "PATH": "fixture",
    }
    args = arm64_compose(tmp_path, "armdev-test-isolation", fixture, environment)
    assert args[args.index("-p") + 1] == "armdev-test-isolation"
    assert environment == {
        "ARM64_DEV_PROJECT": "armdev-test-isolation",
        "PATH": "fixture",
    }
    with pytest.raises(ValueError, match="owned_arm64_fixture_env_required"):
        arm64_compose(tmp_path, "armdev-test-isolation", tmp_path / "external.env", {})


@pytest.mark.parametrize("address", ["192.0.2.1", "127.0.0.2", "::1"])
def test_gate_endpoint_rejects_unowned_resolution(monkeypatch, address):
    import socket

    import gate_support

    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    monkeypatch.setattr(gate_support.socket, "getaddrinfo", lambda *args, **kwargs: [
        (family, socket.SOCK_STREAM, 6, "", (address, 18090)),
    ])
    with pytest.raises(ValueError, match="resolution_unproven"):
        gate_support.workflow_gate_endpoint()


@pytest.mark.parametrize("ipv6_result", [None, 0, 61])
def test_gate_endpoint_only_uses_verified_ipv4_binding(monkeypatch, ipv6_result):
    import socket
    from unittest.mock import MagicMock

    import gate_support

    addresses = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 18090))]
    if ipv6_result is not None:
        addresses.append((socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 18090)))
    monkeypatch.setattr(gate_support.socket, "getaddrinfo", lambda *args, **kwargs: addresses)
    probe = MagicMock()
    probe.__enter__.return_value.connect_ex.return_value = ipv6_result
    monkeypatch.setattr(gate_support.socket, "socket", lambda *args: probe)
    if ipv6_result == 0:
        with pytest.raises(ValueError, match="unowned_ipv6_listener"):
            gate_support.workflow_gate_endpoint()
    else:
        assert gate_support.workflow_gate_endpoint() == "http://localhost:18090/flowable-rest/service"
    if ipv6_result is not None:
        probe.__enter__.return_value.connect_ex.assert_called_once_with(("::1", 18090))
    else:
        probe.__enter__.assert_not_called()
