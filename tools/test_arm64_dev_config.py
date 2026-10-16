"""Non-destructive effective Compose checks; never starts/stops a service."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from gate_support import arm64_compose

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    shutil.which("docker") is None, reason="Docker Compose CLI unavailable"
)


@pytest.fixture(scope="module", autouse=True)
def local_fixture_directory() -> None:
    """The launcher accepts fixture files only beneath this worktree's .local."""
    (ROOT / ".local").mkdir(mode=0o700, exist_ok=True)


def fixture_environment(path: Path) -> dict[str, str]:
    values = {
        f"{prefix}_DB_{field}": "synthetic-test-only"
        for prefix in ("PLATFORM", "KEYCLOAK", "FLOWABLE")
        for field in ("NAME", "USER", "PASSWORD")
    }
    values.update(
        {
            name: "synthetic-test-only"
            for name in (
                "KEYCLOAK_ADMIN_USERNAME",
                "KEYCLOAK_ADMIN_PASSWORD",
                "FLOWABLE_ADMIN_USER",
                "FLOWABLE_ADMIN_PASSWORD",
            )
        }
    )
    path.write_text("".join(key + "=" + value + "\n" for key, value in values.items()))
    path.chmod(0o600)
    return {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(
            ("COMPOSE_", "ARM64_DEV_", "PLATFORM_", "KEYCLOAK_", "FLOWABLE_")
        )
    }


@pytest.mark.parametrize("override", [[], ["-p", "agent-business-platform"]])
def test_unmarked_direct_overlay_fails_before_original_project_is_usable(
    override: list[str],
) -> None:
    with TemporaryDirectory(dir=ROOT / ".local") as folder:
        path = Path(folder) / "compose.env"
        environment = fixture_environment(path)
        result = subprocess.run(
            [
                "docker",
                "compose",
                "--env-file",
                str(path),
                *override,
                "-f",
                str(ROOT / "infra/compose.yaml"),
                "-f",
                str(ROOT / "infra/compose.arm64-dev.yaml"),
                "config",
                "--format",
                "json",
            ],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode != 0 and "ARM64_DEV_PROJECT" in result.stderr


def test_validated_launcher_config_has_only_explicit_new_volume_names() -> None:
    with TemporaryDirectory(dir=ROOT / ".local") as folder:
        path = Path(folder) / "compose.env"
        environment = fixture_environment(path)
        environment["COMPOSE_PROJECT_NAME"] = "agent-business-platform"
        arguments = arm64_compose(ROOT, "armdev-config-proof", path, environment)
        result = subprocess.run(
            arguments + ["config", "--format", "json"],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0
        config = json.loads(result.stdout)
        assert config["name"] == "armdev-config-proof"
        for key in ("platform-db-data", "keycloak-db-data", "flowable-db-data"):
            assert (
                config["volumes"][key]["name"] == "arm64-dev-armdev-config-proof-" + key
            )
        assert all(
            service["platform"] == "linux/arm64"
            for service in config["services"].values()
        )
        safe = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/arm64_dev.py"),
                "--project",
                "armdev-config-proof",
                "--env-file",
                str(path),
                "--service",
                "keycloak",
                "--action",
                "config",
            ],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert safe.returncode == 0 and "synthetic-test-only" not in safe.stdout
        assert json.loads(safe.stdout)["project"] == "armdev-config-proof"
        refused = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/arm64_dev.py"),
                "--project",
                "agent-business-platform",
                "--env-file",
                str(path),
                "--service",
                "keycloak",
                "--action",
                "config",
            ],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert (
            refused.returncode == 2
            and "isolated_arm64_project_required" in refused.stderr
        )
