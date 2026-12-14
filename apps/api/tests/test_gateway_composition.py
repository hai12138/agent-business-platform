"""Explicit DSH composition only; no server, TLS files, database, process or provider I/O."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from tools.local_acceptance import api

from agent_platform_api import local_credential_server, main
from agent_platform_api.provider_execution import configured_model, manual_probe
from agent_platform_api.provider_execution.configured_model_file import ModelExecutionPolicyReader
from agent_platform_api.provider_execution.gateway_transport import GatewayTransport
from agent_platform_api.provider_execution.probe_policy_file import ConnectionProbePolicyReader


@pytest.mark.parametrize("policy_kind", ["model", "probe"])
def test_server_selects_the_gateway_transport_and_shares_existing_services(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    policy_kind: str,
) -> None:
    application = FastAPI()
    repository, authority, store, access = object(), object(), object(), object()
    application.state.model_credentials = SimpleNamespace(
        repository=repository, authority=authority, store=store
    )
    application.state.access_application = access
    monkeypatch.setenv("PLATFORM_DATABASE_URL", "dbname=composition_fixture")
    monkeypatch.setattr(local_credential_server, "verify_server_tls", lambda *_: 18443)
    monkeypatch.setattr(main, "create_production_app", lambda **_: application)
    monkeypatch.setattr(ModelExecutionPolicyReader, "read", lambda _: object())
    monkeypatch.setattr(ConnectionProbePolicyReader, "read", lambda _: object())
    server = local_credential_server.configured_server(
        "https://fixture.invalid:18443",
        "fixture-cert",
        "fixture-key",
        model_execution_policy=tmp_path / "model.json" if policy_kind == "model" else None,
        connection_probe_policy=tmp_path / "probe.json" if policy_kind == "probe" else None,
    )
    assert not server.started
    probe = application.state.manual_connection_probe
    assert type(probe) is (
        configured_model.ConfiguredModelRuntime
        if policy_kind == "model"
        else manual_probe.ManualConnectionProbe
    )
    assert probe.credentials is application.state.model_credentials
    assert probe.access is access
    credentials, execution = probe._execution()
    assert credentials.repository is repository
    assert credentials.authority is authority and credentials.store is store
    assert execution.credentials is credentials and execution.access is access
    assert execution.transport is probe.transport
    assert type(probe.transport) is GatewayTransport


def cli_fixture(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    monkeypatch.setattr(Path, "read_text", lambda *_args, **_kwargs: "{}")
    monkeypatch.setattr(
        api, "parse_local_launch_profile", lambda _: {"resources": {"project": "fixture"}}
    )
    monkeypatch.setattr(api, "approval_for_action", lambda *_: None)
    monkeypatch.setattr(
        api, "validate_tls_paths", lambda *_: (Path("fixture-cert"), Path("fixture-key"))
    )
    return ["--profile", "fixture", "--certificate", "fixture", "--private-key", "fixture"]


def test_cli_forwards_an_explicit_manifest_path_once(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    args = cli_fixture(monkeypatch) + [
        "--local-state",
        "--operator-record",
        "fixture",
        "--model-execution-policy",
        "fixture",
    ]
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def capture(command: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", capture)
    monkeypatch.setenv("DSH_ARTIFACT_MANIFEST", "untrusted-environment-fixture")
    assert api.main(args) == 0
    assert "--dsh-artifact-manifest" not in calls[-1][0]
    manifest = tmp_path / "manifest.json"
    assert api.main(args + ["--dsh-artifact-manifest", str(manifest)]) == 0
    forwarded, settings = calls[-1]
    assert forwarded.count("--dsh-artifact-manifest") == 1
    assert forwarded[forwarded.index("--dsh-artifact-manifest") + 1] == str(manifest)
    assert not any("DSH" in name for name in settings["env"])
