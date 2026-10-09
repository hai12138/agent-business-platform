"""Synthetic service material only; no real filesystem state, HTTP or child server."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from tools.local_acceptance import api, initialize, introspection, local_state, migrate
from tools.local_acceptance.identity_admin import REALM
from tools.local_acceptance.launch import ROOT
from tools.local_acceptance.test_initialization import approval
from tools.local_acceptance.test_security import profile


class ClientDouble:
    def __init__(self) -> None:
        self.identity = str(uuid4())
        self.client: dict[str, Any] = {
            "id": self.identity,
            "clientId": introspection.CLIENT,
            "protocol": "openid-connect",
            "enabled": True,
            "publicClient": False,
            "clientAuthenticatorType": "client-secret",
            "standardFlowEnabled": False,
            "implicitFlowEnabled": False,
            "directAccessGrantsEnabled": False,
            "serviceAccountsEnabled": False,
        }
        self.rows: Any = [{"id": self.identity, "clientId": introspection.CLIENT}]
        self.secret: Any = {
            "type": "secret",
            "value": "synthetic-service-material-only",
        }
        self.calls: list[str] = []

    def request(
        self, method: str, path: str, body: Any = None, *, expected: int = 200
    ) -> Any:
        assert method == "GET" and body is None and expected == 200
        self.calls.append(path)
        if path.endswith("/client-secret"):
            return self.secret
        if "?clientId=" in path:
            return self.rows
        if path.endswith(self.identity):
            return self.client
        assert path == f"/admin/realms/{REALM}"
        return {"realm": REALM, "enabled": True}


@pytest.fixture
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path.resolve()
    monkeypatch.setattr(introspection, "ROOT", root)
    monkeypatch.setattr(initialize, "ROOT", root)
    path = introspection.configuration_path(profile())
    path.parent.mkdir(parents=True, mode=0o700)
    return path


def test_exact_client_configuration_is_private_and_never_rotated(state: Path) -> None:
    client = ClientDouble()
    introspection.configure(client, profile(), approval(introspection.ACTION))
    assert state.stat().st_mode & 0o777 == 0o600
    result = introspection.load(profile())
    assert result["client_uuid"] == client.identity
    assert result["client_secret"] == client.secret["value"]
    assert len(client.calls) == 4
    with pytest.raises(ValueError, match="fresh_local_state_required"):
        introspection.configure(client, profile(), approval(introspection.ACTION))
    assert len(client.calls) == 4  # no lookup on uncertain/previous output


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "clientId",
        "protocol",
        "enabled",
        "publicClient",
        "clientAuthenticatorType",
        "standardFlowEnabled",
        "implicitFlowEnabled",
        "directAccessGrantsEnabled",
        "serviceAccountsEnabled",
    ],
)
def test_client_mismatch_blocks_secret_lookup(state: Path, field: str) -> None:
    client = ClientDouble()
    client.client[field] = "untrusted"
    with pytest.raises(ValueError, match="exact_confidential_client_required"):
        introspection.configure(client, profile(), approval(introspection.ACTION))
    assert not state.exists() and all(
        not p.endswith("/client-secret") for p in client.calls
    )


@pytest.mark.parametrize(
    "fault",
    ["duplicate", "missing", "wrong-id", "secret", "long-secret", "type", "expired"],
)
def test_bad_lookup_or_approval_never_creates_state(state: Path, fault: str) -> None:
    client = ClientDouble()
    record = approval(introspection.ACTION)
    if fault == "duplicate":
        client.rows *= 2
    elif fault == "missing":
        client.rows = []
    elif fault == "wrong-id":
        client.rows[0]["id"] = "not-a-uuid"
    elif fault == "secret":
        client.secret["value"] = "unsafe\nmaterial"
    elif fault == "long-secret":
        client.secret["value"] = "x" * 1025
    elif fault == "type":
        client.secret["type"] = "password"
    else:
        record["expires_at"] = "2000-01-01T00:00:00+00:00"
    with pytest.raises(ValueError):
        introspection.configure(client, profile(), record)
    assert not state.exists()
    if fault == "expired":
        assert client.calls == []


@pytest.mark.parametrize(
    "fault",
    [
        "public",
        "parent",
        "symlink",
        "ancestor",
        "hardlink",
        "large",
        "duplicate",
        "project",
    ],
)
def test_private_state_guards(state: Path, fault: str) -> None:
    introspection.configure(ClientDouble(), profile(), approval(introspection.ACTION))
    if fault == "public":
        state.chmod(0o640)
    elif fault == "parent":
        state.parent.chmod(0o755)
    elif fault == "symlink":
        moved = state.with_suffix(".saved")
        state.rename(moved)
        state.symlink_to(moved)
    elif fault == "ancestor":
        moved = state.parent.with_name("moved")
        state.parent.rename(moved)
        state.parent.symlink_to(moved)
    elif fault == "hardlink":
        state.with_suffix(".linked").hardlink_to(state)
    elif fault == "large":
        state.write_text("x" * 16385)
    elif fault == "duplicate":
        state.write_text(state.read_text()[:-1] + ',"project":"duplicate"}')
    else:
        value = json.loads(state.read_text())
        value["project"] = "another_project"
        state.write_text(json.dumps(value))
    with pytest.raises((ValueError, OSError)):
        introspection.load(profile())


def test_exclusive_write_retains_existing_bytes(state: Path) -> None:
    local_state.write_new_private(state, b"synthetic-original")
    with pytest.raises(FileExistsError):
        local_state.write_new_private(state, b"replacement")
    assert local_state.read_private(state) == b"synthetic-original"


def api_args(tmp_path: Path) -> list[str]:
    record = tmp_path / "api-approval.json"
    record.write_text(json.dumps(approval("start_local_api")))
    return [
        "--profile",
        str(ROOT / "infra/local-acceptance/profile.example.json"),
        "--certificate",
        str(tmp_path / "certificate"),
        "--private-key",
        str(tmp_path / "key"),
        "--local-state",
        "--operator-record",
        str(record),
    ]


def test_api_parent_never_reads_or_sends_service_material(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        os,
        "environ",
        {
            "PATH": "/synthetic",
            "SSL_CERT_FILE": "public-ca",
            "__CF_USER_TEXT_ENCODING": "synthetic",
        },
    )
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    monkeypatch.setattr(
        api, "local_state_environment", lambda *a: pytest.fail("parent secret read")
    )
    calls = []

    def child(arguments: list[str], **kwargs: Any) -> Any:
        calls.append((arguments, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", child)
    assert api.main(api_args(tmp_path)) == 0
    assert len(calls) == 1 and "-I" in calls[0][0] and "--local-state" in calls[0][0]
    assert calls[0][1]["env"] == {"PATH": "/synthetic", "SSL_CERT_FILE": "public-ca"}
    assert os.environ["__CF_USER_TEXT_ENCODING"] == "synthetic"


@pytest.mark.parametrize(
    "fault", ["isolation", "keylog", "pg", "ambiguous", "expired", "action", "missing"]
)
def test_api_denies_before_private_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    environment: dict[str, str] = {}
    monkeypatch.setattr(os, "environ", environment)
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    monkeypatch.setattr(
        api, "local_state_environment", lambda *a: pytest.fail("denied secret read")
    )
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("denied child"))
    args = api_args(tmp_path)
    if fault == "isolation":
        monkeypatch.setattr(sys, "flags", SimpleNamespace(isolated=0))
        args.append("--serve")
    elif fault == "keylog":
        environment["SSLKEYLOGFILE"] = ""
    elif fault == "pg":
        environment["PGSERVICE"] = "synthetic"
    elif fault == "ambiguous":
        environment["KEYCLOAK_INTROSPECTION_CLIENT_SECRET"] = "synthetic-only"
    elif fault == "missing":
        args = args[:-2]
    else:
        path = Path(args[-1])
        record = json.loads(path.read_text())
        record["expires_at" if fault == "expired" else "action"] = (
            "2000-01-01T00:00:00+00:00" if fault == "expired" else "different"
        )
        path.write_text(json.dumps(record))
    assert api.main(args) == 2


@pytest.mark.parametrize(
    "platform,isolated,extra,allowed",
    [
        ("darwin", 1, None, True),
        ("linux", 1, None, False),
        ("darwin", 0, None, False),
        ("darwin", 1, "UNEXPECTED_OPTION", False),
        ("darwin", 1, "SSLKEYLOGFILE", False),
        ("darwin", 1, "PGHOSTADDR", False),
        ("darwin", 1, "PLATFORM_DATABASE_URL", False),
        ("darwin", 1, "PLATFORM_CAPABILITY_RUNTIME", False),
    ],
)
def test_mac_injected_encoding_does_not_expand_child_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    isolated: int,
    extra: str | None,
    allowed: bool,
) -> None:
    from agent_platform_api import local_credential_server

    environment = {"__CF_USER_TEXT_ENCODING": "synthetic-only"}
    if extra is not None:
        environment[extra] = ""
    monkeypatch.setattr(os, "environ", environment)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "flags", SimpleNamespace(isolated=isolated))
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    calls = []

    def state(*args: Any) -> dict[str, str]:
        assert allowed, "denied child must not read private state"
        assert "__CF_USER_TEXT_ENCODING" not in os.environ
        calls.append("state")
        return {}

    def server(*args: Any) -> Any:
        assert allowed
        calls.append("server")
        return SimpleNamespace(started=True, run=lambda: None)

    monkeypatch.setattr(api, "local_state_environment", state)
    monkeypatch.setattr(local_credential_server, "configured_server", server)
    assert api.main(api_args(tmp_path) + ["--serve"]) == (0 if allowed else 2)
    assert calls == (["state", "server"] if allowed else [])
    assert "__CF_USER_TEXT_ENCODING" not in api.BASE_KEYS | api.API_KEYS


@pytest.mark.parametrize("unexpected", [False, True])
def test_fresh_isolated_child_preserves_native_environment_gate(
    tmp_path: Path, unexpected: bool
) -> None:
    # Do not clear/replace the child's os.environ: Darwin adds its own key after
    # exec even when the parent supplies the exact closed environment.
    script = """
import json, os, sys
from types import ModuleType, SimpleNamespace
sys.path.insert(0, sys.argv[1])
from tools.local_acceptance import api
assert sys.flags.isolated and sys.dont_write_bytecode
injected = '__CF_USER_TEXT_ENCODING' in os.environ
calls = []
def state(*args):
    assert '__CF_USER_TEXT_ENCODING' not in os.environ
    calls.append('state')
    return {}
def server(*args):
    calls.append('server')
    return SimpleNamespace(started=True, run=lambda: None)
api.validate_tls_paths = lambda a, b: (a, b)
api.local_state_environment = state
stub = ModuleType('agent_platform_api.local_credential_server')
stub.configured_server = server
sys.modules[stub.__name__] = stub
result = api.main(sys.argv[2:])
print(json.dumps({'result': result, 'calls': calls, 'injected': injected}))
"""
    environment = {
        key: value
        for key, value in os.environ.items()
        if key in api.BASE_KEYS - {"SSL_CERT_FILE"}
    }
    if unexpected:
        environment["UNEXPECTED_OPTION"] = "synthetic-only"
    child = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            script,
            str(ROOT),
            *api_args(tmp_path),
            "--serve",
        ],
        env=environment,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert child.returncode == 0, child.stderr
    result = json.loads(child.stdout.splitlines()[-1])
    assert result["result"] == (2 if unexpected else 0)
    assert result["calls"] == ([] if unexpected else ["state", "server"])
    if sys.platform == "darwin":
        assert result["injected"] is True


def test_isolated_api_assembles_validated_state_once(
    state: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent_platform_api import local_credential_server

    introspection.configure(ClientDouble(), profile(), approval(introspection.ACTION))
    local_state.write_new_private(
        state.with_name("services.env"),
        (
            b"LOCAL_PLATFORM_DATABASE='local_acceptance_platform'\n"
            b"LOCAL_PLATFORM_PASSWORD='synthetic-db-only'\n"
        ),
    )
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(sys, "flags", SimpleNamespace(isolated=1))
    monkeypatch.setattr(api, "validate_tls_paths", lambda a, b: (a, b))
    calls = []

    def server(*args: Any) -> Any:
        api.validate_api_environment(profile(), dict(os.environ))
        assert (
            os.environ["KEYCLOAK_INTROSPECTION_CLIENT_SECRET"]
            == "synthetic-service-material-only"
        )
        calls.append(args)
        return SimpleNamespace(started=True, run=lambda: None)

    monkeypatch.setattr(local_credential_server, "configured_server", server)
    assert api.main(api_args(tmp_path) + ["--serve"]) == 0
    assert len(calls) == 1


def test_migration_plan_local_state_never_reads_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        initialize,
        "new_service_configuration",
        lambda *a: pytest.fail("plan secret read"),
    )
    assert (
        migrate.main(
            [
                "--profile",
                str(ROOT / "infra/local-acceptance/profile.example.json"),
                "--local-state",
            ]
        )
        == 0
    )


def test_initialization_cli_saves_only_private_config_and_redacts_output(
    state: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    client = ClientDouble()
    record = tmp_path / "record.json"
    record.write_text(json.dumps(approval(introspection.ACTION)))
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(
        initialize,
        "new_service_configuration",
        lambda _: {
            "LOCAL_BOOTSTRAP_PASSWORD": "synthetic-bootstrap-only",
        },
    )

    def admin(password: str) -> ClientDouble:
        assert password == "synthetic-bootstrap-only"
        return client

    monkeypatch.setattr(initialize, "KeycloakAdmin", admin)
    args = [
        "--profile",
        str(ROOT / "infra/local-acceptance/profile.example.json"),
        "--action",
        "introspection",
        "--operator-record",
        str(record),
    ]
    assert initialize.main(args) == 0
    output = capsys.readouterr().out
    assert json.loads(output) == {
        "status": "INITIALIZED_NOT_ACCEPTED",
        "action": "introspection",
        "identities": {},
    }
    assert (
        client.secret["value"] not in output
        and "synthetic-bootstrap-only" not in output
    )
    assert state.exists()
    monkeypatch.setattr(
        initialize, "new_service_configuration", lambda _: pytest.fail("old state read")
    )
    assert initialize.main(args) == 2
    assert len(client.calls) == 4


def test_migration_cli_builds_dsn_internally_after_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    record = tmp_path / "record.json"
    record.write_text(json.dumps(approval("initialize_local_platform_schema")))
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(
        initialize,
        "new_service_configuration",
        lambda _: {
            "LOCAL_PLATFORM_PASSWORD": "synthetic-db-only",
        },
    )
    calls = []

    def apply(dsn: str, selected: dict[str, Any], record: dict[str, Any]) -> None:
        assert "password=synthetic-db-only" in dsn
        assert selected == profile()
        assert record["action"] == "initialize_local_platform_schema"
        calls.append(dsn)

    monkeypatch.setattr(migrate, "apply", apply)
    assert (
        migrate.main(
            [
                "--profile",
                str(ROOT / "infra/local-acceptance/profile.example.json"),
                "--execute",
                "--local-state",
                "--operator-record",
                str(record),
            ]
        )
        == 0
    )
    assert len(calls) == 1
    assert "synthetic-db-only" not in capsys.readouterr().out
