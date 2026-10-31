"""Synthetic launcher inputs only; no TLS generation, sockets, services or credentials."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tools.local_acceptance import api, launch, tls_paths, web


def profile() -> dict[str, Any]:
    return json.loads(
        (launch.ROOT / "infra/local-acceptance/profile.example.json").read_text()
    )


def environment() -> dict[str, str]:
    return {
        "PLATFORM_DATABASE_URL": "postgresql://local_platform:synthetic@127.0.0.1:55434/local_acceptance_platform",
        "KEYCLOAK_ISSUER": launch.ISSUER,
        "KEYCLOAK_AUDIENCE": "local-acceptance-api",
        "KEYCLOAK_INTROSPECTION_CLIENT_ID": "local-acceptance-api",
        "KEYCLOAK_INTROSPECTION_CLIENT_SECRET": "synthetic-only",
        "PLATFORM_AUTHORIZATION_ENVIRONMENT": "TEST",
    }


@pytest.mark.parametrize(
    "key", ["SSLKEYLOGFILE", "PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGPASSFILE"]
)
def test_api_ambient_tls_or_libpq_override_denied(key: str) -> None:
    with pytest.raises(ValueError):
        api.validate_api_environment(profile(), environment() | {key: ""})


def test_api_child_receives_only_approved_settings() -> None:
    source = environment() | {
        "PLATFORM_CAPABILITY_RUNTIME": "enabled",
        "PLATFORM_INTEGRATION_SETTINGS": "synthetic",
        "PYTHONPATH": "/synthetic",
        "PYTHONINSPECT": "1",
        "HTTPS_PROXY": "synthetic",
    }
    assert api.api_environment(profile(), source) == environment()


@pytest.mark.parametrize("fault", ["none", "symlink", "direct_serve"])
def test_outer_api_entry_preserves_path_and_process_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    for env_name in list(os.environ):
        monkeypatch.delenv(env_name)
    for env_name, value in (environment() | {"PLATFORM_CAPABILITY_RUNTIME": "enabled"}).items():
        monkeypatch.setenv(env_name, value)
    cert, key = tmp_path / "cert", tmp_path / "key"
    cert.write_text("synthetic metadata only")
    key.write_text("synthetic metadata only")
    key.chmod(0o600)
    if fault == "symlink":
        alias = tmp_path / "alias"
        alias.symlink_to(key)
        key = alias
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def run(arguments: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append((arguments, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(api.subprocess, "run", run)
    arguments = [
        "--profile", str(launch.ROOT / "infra/local-acceptance/profile.example.json"),
        "--certificate", str(cert), "--private-key", str(key),
    ]
    if fault == "direct_serve":
        monkeypatch.delenv("PLATFORM_CAPABILITY_RUNTIME")
        monkeypatch.setattr(api.sys, "flags", SimpleNamespace(isolated=0))
        arguments.append("--serve")
    assert api.main(arguments) == (0 if fault == "none" else 2)
    if fault != "none":
        assert calls == []
        return
    assert len(calls) == 1
    command, options = calls[0]
    assert command[1:3] == ["-I", "-B"]
    assert command[-1] == str(key.resolve())
    assert options["env"] == environment()


@pytest.mark.parametrize("value", ["", "synthetic-no-file"])
def test_compose_keylog_guard_precedes_all_operations(
    value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSLKEYLOGFILE", value)
    monkeypatch.setattr(
        launch, "require_fresh_resources", lambda *a: pytest.fail("Docker inspected")
    )
    monkeypatch.setattr(
        launch, "validate_tls_paths", lambda *a: pytest.fail("TLS paths accessed")
    )
    with pytest.raises(ValueError, match="tls_key_logging_denied"):
        launch.start({}, Path("unused"), Path("unused"))


@pytest.mark.parametrize("uid", [0, -1, "501", True])
def test_nonroot_uid_is_not_an_environment_value(
    uid: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCAL_KEYCLOAK_UID", "1000")
    monkeypatch.setattr(launch.os, "getuid", lambda: uid)
    with pytest.raises(ValueError):
        launch.keycloak_user()


def test_web_environment_drops_debug_loader_and_proxy_settings(tmp_path: Path) -> None:
    cert, key, ca = (tmp_path / name for name in ("cert", "key", "ca"))
    for path in (cert, key, ca):
        path.write_text("not TLS material")
        path.chmod(0o600)
    cleaned = web.web_environment(
        cert,
        key,
        ca,
        {
            "PATH": "/synthetic",
            "DEBUG": "*",
            "NODE_OPTIONS": "--inspect",
            "SSLKEYLOGFILE": "unused",
            "HTTPS_PROXY": "unused",
            "NODE_TLS_REJECT_UNAUTHORIZED": "0",
            "VITE_FAKE": "unused",
        },
    )
    assert set(cleaned) == {
        "PATH",
        "LOCAL_ACCEPTANCE_LAUNCH_MODE",
        "LOCAL_ACCEPTANCE_CERTIFICATE",
        "LOCAL_ACCEPTANCE_PRIVATE_KEY",
        "NODE_EXTRA_CA_CERTS",
    }


@pytest.mark.parametrize(
    "fault", ["symlink", "world", "group", "directory", "web", "same"]
)
def test_tls_files_cannot_be_public_or_ambiguous(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    cert, key = tmp_path / "cert", tmp_path / "key"
    cert.write_text("not TLS")
    key.write_text("not TLS")
    key.chmod(0o600)
    if fault == "symlink":
        alternate = tmp_path / "linked"
        alternate.symlink_to(key)
        key = alternate
    elif fault in ("world", "group"):
        key.chmod(0o604 if fault == "world" else 0o640)
    elif fault == "directory":
        key = tmp_path
    elif fault == "same":
        cert = key
    else:
        monkeypatch.setattr(tls_paths, "ROOT", tmp_path)
        folder = tmp_path / "apps/web/public"
        folder.mkdir(parents=True)
        key = folder / "key"
        key.write_text("not TLS")
        key.chmod(0o600)
    with pytest.raises(ValueError):
        tls_paths.validate_tls_paths(cert, key)
