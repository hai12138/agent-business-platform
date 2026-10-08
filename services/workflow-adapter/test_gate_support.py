from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from gate_support import arm64_compose, arm64_images, redact_output, run_runtime_gate


def test_redaction_retains_failure_evidence_without_credentials() -> None:
    value = (
        "FAILED test_recovery token=generated-fixture-secret "
        "postgresql://test:synthetic-password@127.0.0.1/db "
        "Authorization: Bearer synthetic-bearer"
    )
    safe = redact_output(value, ("generated-fixture-secret",))
    assert "FAILED test_recovery" in safe
    for secret in ("generated-fixture-secret", "synthetic-password", "synthetic-bearer"):
        assert secret not in safe


def test_timeout_retains_partial_redacted_progress(tmp_path: Path) -> None:
    log = tmp_path / "gate.log"
    result = run_runtime_gate(
        [sys.executable, "-u", "-c", "import time; print('test_wait fixture-secret'); time.sleep(20)"],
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
        [sys.executable, "-u", "-c", "print('FAILED test_restore'); raise SystemExit(3)"],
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
    assert images["postgres"] in (root / "infra/compose.s1-test.arm64-dev.yaml").read_text()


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
