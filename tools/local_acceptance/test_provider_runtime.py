"""Explicit real transport CLI wiring with synthetic state and socketless server doubles."""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from agent_platform_api import local_credential_server
from agent_platform_api.provider_execution.transport import AdmittedHTTPStransport
from test_provider_dispatch_snapshot import write_real_selection, write_selection

from tools.local_acceptance import api
from tools.local_acceptance.test_introspection import api_args


def flags(isolated: int) -> SimpleNamespace:
    # Keep import/runtime flags intact when this file runs without earlier imports.
    values = {
        name: getattr(sys.flags, name)
        for name in dir(sys.flags)
        if not name.startswith("_") and isinstance(getattr(sys.flags, name), int)
    }
    return SimpleNamespace(**(values | {"isolated": isolated}))


def real_args(tmp_path: Path) -> list[str]:
    path = tmp_path.resolve() / "dispatch.json"
    identity = uuid4()
    write_real_selection(
        path,
        {uuid4(): identity},
        {},
        {identity: "a" * 64},
        project="local_acceptance_manual",
    )
    return api_args(tmp_path) + [
        "--provider-transport",
        "real_provider",
        "--provider-snapshot",
        str(path),
    ]


def test_real_cli_parent_passes_only_explicit_nonsecret_selection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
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
    args = real_args(tmp_path)
    assert api.main(args) == 0
    assert calls[0][1]["env"] == {"PATH": "/synthetic"}
    assert "--provider-transport" in calls[0][0] and "real_provider" in calls[0][0]
    assert calls[0][0][-1] == args[-1] and "-I" in calls[0][0]


@pytest.mark.parametrize(
    "fault",
    [
        "no-optin",
        "no-snapshot",
        "no-local-state",
        "missing",
        "synthetic",
        "mode",
        "isolation",
    ],
)
def test_real_cli_denies_incomplete_or_wrong_snapshot_before_secret(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(sys, "flags", flags(1))
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    monkeypatch.setattr(
        api, "local_state_environment", lambda *a: pytest.fail("denied secret read")
    )
    monkeypatch.setattr(
        local_credential_server,
        "configured_server",
        lambda *a, **k: pytest.fail("denied server"),
    )
    args = real_args(tmp_path)
    path = Path(args[-1])
    if fault == "no-optin":
        del args[-4:-2]
    elif fault == "no-snapshot":
        del args[-2:]
    elif fault == "no-local-state":
        args.remove("--local-state")
    elif fault == "missing":
        path.unlink()
    elif fault == "synthetic":
        write_selection(path, {uuid4(): uuid4()}, {})
    elif fault == "mode":
        path.chmod(0o644)
    else:
        monkeypatch.setattr(sys, "flags", flags(0))
    assert api.main(args + ["--serve"]) == 2


def test_real_cli_assembles_only_existing_admitted_https_transport(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(sys, "flags", flags(1))
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    monkeypatch.setattr(
        api,
        "local_state_environment",
        lambda *a: {"PLATFORM_DATABASE_URL": "synthetic-dsn"},
    )
    calls = []

    def server(*args: Any, **kwargs: Any) -> Any:
        config = kwargs["provider_runtime"]
        assert type(config.transport) is AdmittedHTTPStransport
        assert config.transport_mode == config.snapshot.transport == "real_provider"
        assert config.snapshot.read() is not None and config.dsn == "synthetic-dsn"
        assert config.worker_processes == 1 and not config.reload_enabled
        calls.append(config)
        return SimpleNamespace(started=True, run=lambda: None)

    monkeypatch.setattr(local_credential_server, "configured_server", server)
    assert api.main(real_args(tmp_path) + ["--serve"]) == 0
    assert len(calls) == 1
