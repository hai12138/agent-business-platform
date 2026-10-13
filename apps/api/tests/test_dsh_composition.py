"""Explicit DSH composition only; no server, TLS files, database, process or provider I/O."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi import FastAPI
from tools.local_acceptance import api

from agent_platform_api import local_credential_server, main
from agent_platform_api.provider_execution import configured_model, manual_probe
from agent_platform_api.provider_execution.configured_model_file import ModelExecutionPolicyReader
from agent_platform_api.provider_execution.probe_policy_file import ConnectionProbePolicyReader
from agent_platform_api.provider_execution.transport import AdmittedHTTPStransport


def artifact(tmp_path: Path) -> Any:
    from agent_platform_api.provider_execution.dsh_transport import DshArtifactConfiguration

    return DshArtifactConfiguration(
        node=tmp_path / "node",
        runner=tmp_path / "host-runner.mjs",
        bundle=tmp_path / "bundle.mjs",
        bundle_sha256="a" * 64,
        python=tmp_path / "python",
        index_root=tmp_path / "index",
    )


@pytest.mark.parametrize("policy_kind", ["model", "probe"])
@pytest.mark.parametrize("dsh_enabled", [False, True])
def test_server_selects_exact_explicit_transport_and_shares_existing_services(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    policy_kind: str,
    dsh_enabled: bool,
) -> None:
    from agent_platform_api.provider_execution import dsh_transport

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
    selected = artifact(tmp_path) if dsh_enabled else None
    calls: list[object] = []
    transport = SimpleNamespace(evidence_kind="real_provider")

    def capture_transport(configuration: object) -> Any:
        calls.append(configuration)
        return transport

    monkeypatch.setattr(dsh_transport, "DshExecutionTransport", capture_transport)
    server = local_credential_server.configured_server(
        "https://fixture.invalid:18443",
        "fixture-cert",
        "fixture-key",
        model_execution_policy=tmp_path / "model.json" if policy_kind == "model" else None,
        connection_probe_policy=tmp_path / "probe.json" if policy_kind == "probe" else None,
        dsh_artifact=selected,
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
    if dsh_enabled:
        assert calls == [selected] and probe.transport is transport
    else:
        assert calls == [] and type(probe.transport) is AdmittedHTTPStransport


@pytest.mark.parametrize("case", ["absent-policy", "both-policies", "snapshot"])
def test_server_rejects_ambiguous_dsh_before_tls_or_application(
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("invalid composition reached TLS/application assembly")

    monkeypatch.setattr(local_credential_server, "verify_server_tls", forbidden)
    monkeypatch.setattr(main, "create_production_app", forbidden)
    with pytest.raises(ValueError, match="^dsh_explicit_policy_composition_required$"):
        local_credential_server.configured_server(
            "unused",
            "unused",
            "unused",
            dsh_artifact=cast(Any, object()),
            model_execution_policy=Path("fixture") if case != "absent-policy" else None,
            connection_probe_policy=Path("fixture") if case == "both-policies" else None,
            provider_runtime=cast(Any, object()) if case == "snapshot" else None,
        )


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


@pytest.mark.parametrize(
    "extra",
    [
        [],
        ["--model-execution-policy", "fixture"],
        ["--local-state"],
        ["--local-state", "--connection-probe-policy", "fixture"],
        [
            "--local-state",
            "--model-execution-policy",
            "fixture",
            "--provider-transport",
            "real_provider",
            "--provider-snapshot",
            "fixture",
        ],
    ],
)
def test_cli_dsh_requires_local_state_and_only_model_policy_before_any_reads(
    monkeypatch: pytest.MonkeyPatch,
    extra: list[str],
) -> None:
    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("invalid DSH command read private state or launched a process")

    monkeypatch.setattr(Path, "read_text", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    assert (
        api.main(
            [
                "--profile",
                "unused",
                "--certificate",
                "unused",
                "--private-key",
                "unused",
                "--dsh-artifact-manifest",
                "unused",
                *extra,
            ]
        )
        == 2
    )


def test_cli_forwards_manifest_once_without_loading_it_in_parent(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from agent_platform_api.provider_execution.dsh_transport import DshArtifactConfiguration

    args = cli_fixture(monkeypatch) + [
        "--local-state",
        "--operator-record",
        "fixture",
        "--model-execution-policy",
        "fixture",
    ]
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def forbidden(_path: Path) -> Any:
        pytest.fail("parent must only forward explicit manifest path")

    def capture(command: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(DshArtifactConfiguration, "from_manifest", forbidden)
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


@pytest.mark.parametrize("valid_manifest", [False, True])
def test_isolated_cli_validates_manifest_before_private_state_then_injects_exact_artifact(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    valid_manifest: bool,
) -> None:
    from agent_platform_api.provider_execution.dsh_transport import DshArtifactConfiguration

    args = cli_fixture(monkeypatch) + [
        "--serve",
        "--local-state",
        "--operator-record",
        "fixture",
        "--model-execution-policy",
        "fixture",
        "--dsh-artifact-manifest",
        str(tmp_path / "manifest"),
    ]
    selected = artifact(tmp_path)
    events: list[str] = []
    captured: list[dict[str, Any]] = []
    monkeypatch.setattr(sys, "flags", SimpleNamespace(isolated=1))
    for key in tuple(os.environ):
        monkeypatch.delenv(key)

    def parse_manifest(path: Path) -> Any:
        assert path == tmp_path / "manifest"
        events.append("manifest")
        if not valid_manifest:
            raise ValueError("fixture-invalid-artifact")
        return selected

    def policy(_self: ModelExecutionPolicyReader) -> object:
        events.append("policy")
        return object()

    def state(_profile: dict[str, Any], _environment: dict[str, str]) -> dict[str, str]:
        events.append("state")
        return {}

    def capture(*_args: Any, **kwargs: Any) -> SimpleNamespace:
        events.append("composition")
        captured.append(kwargs)
        return SimpleNamespace(started=True, run=lambda: events.append("synthetic-run"))

    monkeypatch.setattr(DshArtifactConfiguration, "from_manifest", parse_manifest)
    monkeypatch.setattr(ModelExecutionPolicyReader, "read", policy)
    monkeypatch.setattr(api, "local_state_environment", state)
    monkeypatch.setattr(local_credential_server, "configured_server", capture)
    assert api.main(args) == (0 if valid_manifest else 2)
    if valid_manifest:
        assert events == ["manifest", "policy", "state", "composition", "synthetic-run"]
        assert captured[0]["dsh_artifact"] is selected
        assert captured[0]["model_execution_policy"] == Path("fixture").absolute()
    else:
        assert events == ["manifest"] and captured == []
