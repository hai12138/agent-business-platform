"""Explicit Flowable REST launcher wiring with synthetic files and socketless server doubles."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from agent_platform_api import local_credential_server
from agent_platform_api.runtime.local_runtime import WorkflowRuntimeConfiguration

from tools.local_acceptance import api, workflow_engine
from tools.local_acceptance.test_introspection import api_args
from tools.local_acceptance.test_provider_runtime import flags

SECRET = "synthetic-engine-secret"


def write_engine(tmp_path: Path, **overrides: object) -> Path:
    tmp_path.chmod(0o700)
    path = tmp_path.resolve() / "workflow-engine.json"
    value: dict[str, object] = {
        "schema_version": "local-workflow-engine/1",
        "base_url": "http://127.0.0.1:18080/flowable-rest/service",
        "username": "synthetic-admin",
        "password": SECRET,
    }
    value.update(overrides)
    path.write_text(json.dumps(value))
    path.chmod(0o600)
    return path


def test_valid_file_is_read_without_exposing_secret(tmp_path: Path) -> None:
    settings = workflow_engine.read_workflow_engine_file(write_engine(tmp_path))
    assert settings.base_url == "http://127.0.0.1:18080/flowable-rest/service"
    assert settings.username == "synthetic-admin" and settings.password == SECRET
    assert SECRET not in repr(settings) and SECRET not in str(settings)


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
        "duplicate-field",
        "schema",
        "localhost",
        "remote-host",
        "userinfo",
        "no-port",
        "query",
        "parent-path",
        "empty-password",
        "control-character",
        "oversize",
    ],
)
def test_unsafe_or_ambiguous_files_fail_closed_without_detail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    path = write_engine(tmp_path)
    url = "http://127.0.0.1:18080/flowable-rest/service"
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
        path = Path("workflow-engine.json")
    elif fault == "inside-repository":
        monkeypatch.setattr(workflow_engine, "ROOT", tmp_path.resolve())
    elif fault == "extra-field":
        path = write_engine(tmp_path, timeout=5)
    elif fault == "duplicate-field":
        path.write_text(path.read_text()[:-1] + ', "username": "other"}')
    elif fault == "schema":
        path = write_engine(tmp_path, schema_version="local-workflow-engine/2")
    elif fault == "localhost":
        path = write_engine(tmp_path, base_url=url.replace("127.0.0.1", "localhost"))
    elif fault == "remote-host":
        path = write_engine(tmp_path, base_url=url.replace("127.0.0.1", "10.0.0.8"))
    elif fault == "userinfo":
        path = write_engine(tmp_path, base_url=url.replace("127.0.0.1", "admin@127.0.0.1"))
    elif fault == "no-port":
        path = write_engine(tmp_path, base_url=url.replace(":18080", ""))
    elif fault == "query":
        path = write_engine(tmp_path, base_url=url + "?debug=1")
    elif fault == "parent-path":
        path = write_engine(tmp_path, base_url=url + "/../admin")
    elif fault == "empty-password":
        path = write_engine(tmp_path, password="")
    elif fault == "control-character":
        path = write_engine(tmp_path, username="synthetic\nadmin")
    else:
        path = write_engine(tmp_path, password="x" * 5000)
    with pytest.raises(ValueError) as error:
        workflow_engine.read_workflow_engine_file(path)
    assert str(error.value) == "workflow_engine_configuration"
    assert error.value.__cause__ is None and SECRET not in repr(error.value)


def test_runtime_uses_one_adapter_for_every_engine_port(tmp_path: Path) -> None:
    settings = workflow_engine.read_workflow_engine_file(write_engine(tmp_path))
    config = workflow_engine.workflow_runtime("synthetic-dsn", settings)
    assert isinstance(config, WorkflowRuntimeConfiguration)
    assert config.dsn == "synthetic-dsn" and type(config.workflow).__name__ == (
        "WorkflowEngineAdapter"
    )
    assert all(
        port is config.workflow
        for port in (config.task_actions, config.tasks, config.history, config.health)
    )
    assert config.worker_processes == 1 and config.reload_enabled is False
    assert SECRET not in repr(config)


def test_parent_forwards_only_the_explicit_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "environ", {"PATH": "/synthetic"})
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    monkeypatch.setattr(
        api, "local_state_environment", lambda *a: pytest.fail("parent secret read")
    )
    calls = []

    def child(arguments: list[str], **kwargs: Any) -> Any:
        calls.append((arguments, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", child)
    path = write_engine(tmp_path)
    assert api.main(api_args(tmp_path) + ["--workflow-engine-file", str(path)]) == 0
    arguments, options = calls[0]
    index = arguments.index("--workflow-engine-file")
    assert arguments[index + 1] == str(path)
    assert options["env"] == {"PATH": "/synthetic"}
    assert SECRET not in " ".join(arguments)


@pytest.mark.parametrize("fault", ["no-local-state", "invalid-file", None])
def test_child_validates_before_service_state_and_forwards_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str | None
) -> None:
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(sys, "flags", flags(1))
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    path = write_engine(tmp_path)
    args = api_args(tmp_path) + ["--workflow-engine-file", str(path), "--serve"]
    if fault == "no-local-state":
        args.remove("--local-state")
    elif fault == "invalid-file":
        path.chmod(0o644)
    calls: list[object] = []

    # Record before checking: the launcher redacts exceptions, so a failing assertion inside a
    # double would be indistinguishable from the guard rejecting the request.
    def state(*_args: object) -> dict[str, str]:
        calls.append("state")
        return {"PLATFORM_DATABASE_URL": "synthetic-dsn"}

    def server(*_args: object, **kwargs: Any) -> Any:
        calls.append("server")
        assert set(kwargs) == {"workflow_runtime"}
        config = kwargs["workflow_runtime"]
        assert isinstance(config, WorkflowRuntimeConfiguration)
        assert config.dsn == "synthetic-dsn"
        calls.append("server-checked")
        return SimpleNamespace(started=True, run=lambda: None)

    monkeypatch.setattr(api, "local_state_environment", state)
    monkeypatch.setattr(local_credential_server, "configured_server", server)
    assert api.main(args) == (0 if fault is None else 2)
    assert calls == (["state", "server", "server-checked"] if fault is None else [])


def test_default_launch_never_constructs_workflow_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(sys, "flags", flags(1))
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    monkeypatch.setattr(
        api, "local_state_environment", lambda *a: {"PLATFORM_DATABASE_URL": "synthetic-dsn"}
    )
    monkeypatch.setattr(
        workflow_engine,
        "workflow_runtime",
        lambda *a: pytest.fail("implicit workflow runtime"),
    )
    calls: list[dict[str, Any]] = []

    def server(*_args: object, **kwargs: Any) -> Any:
        calls.append(kwargs)
        return SimpleNamespace(started=True, run=lambda: None)

    monkeypatch.setattr(local_credential_server, "configured_server", server)
    assert api.main(api_args(tmp_path) + ["--serve"]) == 0
    assert calls == [{}]
