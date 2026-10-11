"""Connection-only launcher gates; no live services or service secrets."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from agent_platform_api import local_credential_server
from test_probe_confirmation import fixture

from tools.local_acceptance import api
from tools.local_acceptance.test_introspection import api_args
from tools.local_acceptance.test_provider_runtime import flags


@pytest.mark.parametrize("fault", ["missing", "mode", "legacy", "no-local-state", None])
def test_probe_cli_validates_before_service_state_and_only_forwards_explicit_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str | None
) -> None:
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(sys, "flags", flags(1))
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    path = tmp_path / "probe.json"
    path.write_text(fixture()[0].model_dump_json())
    path.chmod(0o600)
    tmp_path.chmod(0o700)
    args = api_args(tmp_path) + ["--connection-probe-policy", str(path), "--serve"]
    if fault == "missing":
        path.unlink()
    elif fault == "mode":
        path.chmod(0o644)
    elif fault == "legacy":
        args += [
            "--provider-transport",
            "real_provider",
            "--provider-snapshot",
            str(path),
        ]
    elif fault == "no-local-state":
        args.remove("--local-state")
    calls = []

    def state(*args):
        assert fault is None, "invalid policy read service secrets"
        calls.append("state")
        return {"PLATFORM_DATABASE_URL": "synthetic-unused"}

    def server(*args, **kwargs):
        assert fault is None and kwargs == {"connection_probe_policy": path}
        calls.append("server")
        return SimpleNamespace(started=True, run=lambda: None)

    monkeypatch.setattr(api, "local_state_environment", state)
    monkeypatch.setattr(local_credential_server, "configured_server", server)
    assert api.main(args) == (0 if fault is None else 2)
    assert calls == (["state", "server"] if fault is None else [])
