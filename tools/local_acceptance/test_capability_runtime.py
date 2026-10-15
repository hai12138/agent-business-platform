"""Explicit capability runtime launcher wiring with synthetic files and socketless doubles."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from agent_platform_api import local_credential_server
from agent_platform_api.integrations.settings import read_integration_settings

from tools.local_acceptance import api, capability_runtime, workflow_engine
from tools.local_acceptance.test_introspection import api_args
from tools.local_acceptance.test_provider_runtime import flags

SOURCE = str(uuid4())


def permit(**overrides: object) -> dict[str, object]:
    value: dict[str, object] = {
        "source_id": SOURCE,
        "environment": "TEST",
        "host": "erp.synthetic.invalid",
        "port": 8443,
        "addresses": ["192.0.2.10"],
    }
    value.update(overrides)
    return value


def write_runtime(tmp_path: Path, **overrides: object) -> Path:
    tmp_path.chmod(0o700)
    path = tmp_path.resolve() / "capability-runtime.json"
    value: dict[str, object] = {
        "schema_version": "local-capability-runtime/1",
        "integration_settings": {"network_permits": [permit()]},
    }
    value.update(overrides)
    path.write_text(json.dumps(value))
    path.chmod(0o600)
    return path


def test_valid_file_round_trips_through_server_settings_reader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = capability_runtime.read_capability_runtime_file(write_runtime(tmp_path))
    monkeypatch.setattr(os, "environ", capability_runtime.capability_runtime_environment(settings))
    parsed = read_integration_settings()
    assert parsed is not None and parsed.credentials == ()
    assert [str(item.source_id) for item in parsed.network_permits] == [SOURCE]
    assert parsed.network_permits[0].addresses == ("192.0.2.10",)


def test_empty_settings_compose_runtime_with_all_external_access_denied(tmp_path: Path) -> None:
    path = write_runtime(tmp_path, integration_settings={})
    settings = json.loads(capability_runtime.read_capability_runtime_file(path))
    assert settings == {"network_permits": [], "credentials": []}


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "file-mode",
        "parent-mode",
        "symlink",
        "hardlink",
        "relative",
        "inside-repository",
        "extra-field",
        "settings-extra-field",
        "duplicate-field",
        "schema",
        "settings-not-object",
        "credential-reference",
        "unspecified-address",
        "production-permit",
        "oversize",
    ],
)
def test_unsafe_or_ambiguous_files_fail_closed_without_detail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    path = write_runtime(tmp_path)
    if fault == "missing":
        path.unlink()
    elif fault == "file-mode":
        path.chmod(0o644)
    elif fault == "parent-mode":
        tmp_path.chmod(0o755)
    elif fault == "symlink":
        target = tmp_path / "target.json"
        path.rename(target)
        path.symlink_to(target)
    elif fault == "hardlink":
        os.link(path, tmp_path / "second.json")
    elif fault == "relative":
        path = Path("capability-runtime.json")
    elif fault == "inside-repository":
        monkeypatch.setattr(workflow_engine, "ROOT", tmp_path.resolve())
    elif fault == "extra-field":
        path = write_runtime(tmp_path, workers=True)
    elif fault == "settings-extra-field":
        path = write_runtime(tmp_path, integration_settings={"network_permits": [], "debug": 1})
    elif fault == "duplicate-field":
        path.write_text(path.read_text()[:-1] + ', "schema_version": "local-capability-runtime/1"}')
    elif fault == "schema":
        path = write_runtime(tmp_path, schema_version="local-capability-runtime/2")
    elif fault == "settings-not-object":
        path = write_runtime(tmp_path, integration_settings="{}")
    elif fault == "credential-reference":
        credential = {
            "id": str(uuid4()),
            "environment": "TEST",
            "kind": "bearer",
            "variable": "SYNTHETIC_TOKEN",
        }
        path = write_runtime(tmp_path, integration_settings={"credentials": [credential]})
    elif fault == "unspecified-address":
        path = write_runtime(
            tmp_path, integration_settings={"network_permits": [permit(addresses=["0.0.0.0"])]}
        )
    elif fault == "production-permit":
        path = write_runtime(
            tmp_path, integration_settings={"network_permits": [permit(environment="PROD")]}
        )
    else:
        path = write_runtime(
            tmp_path, integration_settings={"network_permits": [permit(host="h" * 70_000)]}
        )
    with pytest.raises(ValueError) as error:
        capability_runtime.read_capability_runtime_file(path)
    assert str(error.value) == "capability_runtime_configuration"
    assert error.value.__cause__ is None


def test_parent_forwards_only_the_explicit_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "environ", {"PATH": "/synthetic"})
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    monkeypatch.setattr(
        api, "local_state_environment", lambda *a: pytest.fail("parent secret read")
    )
    monkeypatch.setattr(
        capability_runtime,
        "read_capability_runtime_file",
        lambda *a: pytest.fail("parent read capability settings"),
    )
    calls = []

    def child(arguments: list[str], **kwargs: Any) -> Any:
        calls.append((arguments, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", child)
    path = write_runtime(tmp_path)
    assert api.main(api_args(tmp_path) + ["--capability-runtime-file", str(path)]) == 0
    arguments, options = calls[0]
    index = arguments.index("--capability-runtime-file")
    assert arguments[index + 1] == str(path)
    assert options["env"] == {"PATH": "/synthetic"}
    assert "erp.synthetic.invalid" not in " ".join(arguments)


@pytest.mark.parametrize("fault", ["no-local-state", "invalid-file", None])
def test_child_validates_before_service_state_and_enables_runtime_at_composition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str | None
) -> None:
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(sys, "flags", flags(1))
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    path = write_runtime(tmp_path)
    args = api_args(tmp_path) + ["--capability-runtime-file", str(path), "--serve"]
    if fault == "no-local-state":
        args.remove("--local-state")
    elif fault == "invalid-file":
        path.chmod(0o644)
    calls: list[object] = []

    # Record before checking: the launcher redacts exceptions, so a failing assertion inside a
    # double would be indistinguishable from the guard rejecting the request.
    def state(*_args: object) -> dict[str, str]:
        calls.append(("state", os.environ.get("PLATFORM_CAPABILITY_RUNTIME")))
        return {"PLATFORM_DATABASE_URL": "synthetic-dsn"}

    def server(*_args: object, **kwargs: Any) -> Any:
        settings = read_integration_settings()
        calls.append(
            (
                "server",
                kwargs,
                os.environ.get("PLATFORM_CAPABILITY_RUNTIME"),
                os.environ.get("PLATFORM_DATABASE_URL"),
                settings is not None and len(settings.network_permits),
            )
        )
        return SimpleNamespace(started=True, run=lambda: None)

    monkeypatch.setattr(api, "local_state_environment", state)
    monkeypatch.setattr(local_credential_server, "configured_server", server)
    assert api.main(args) == (0 if fault is None else 2)
    expected = [("state", None), ("server", {}, "enabled", "synthetic-dsn", 1)]
    assert calls == (expected if fault is None else [])


def test_default_launch_never_enables_capability_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(sys, "flags", flags(1))
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    monkeypatch.setattr(
        api, "local_state_environment", lambda *a: {"PLATFORM_DATABASE_URL": "synthetic-dsn"}
    )
    seen: list[set[str]] = []

    def server(*_args: object, **_kwargs: Any) -> Any:
        seen.append(set(os.environ))
        return SimpleNamespace(started=True, run=lambda: None)

    monkeypatch.setattr(local_credential_server, "configured_server", server)
    assert api.main(api_args(tmp_path) + ["--serve"]) == 0
    assert seen == [{"PLATFORM_DATABASE_URL"}]
    assert read_integration_settings() is None
