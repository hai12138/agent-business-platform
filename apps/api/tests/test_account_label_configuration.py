"""Opt-in configuration uses synthetic private files and never connects to an IdP."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from agent_platform_api.account_labels import configuration

ISSUER = "https://trusted.invalid/realms/test"
ENV = "PLATFORM_ACCOUNT_LABEL_READER_FILE"


@pytest.fixture
def private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    parent = tmp_path.resolve() / "private"
    parent.mkdir(mode=0o700)
    path = parent / "reader.json"
    raw = {"enabled": True, "issuer": ISSUER, "client_id": "account-reader",
           "client_secret": "synthetic-private-secret"}
    state = SimpleNamespace(path=path, raw=raw, calls=[], reader=object())

    def save() -> None:
        path.write_text(json.dumps(raw))
        path.chmod(0o600)

    def build(*args: object) -> object:
        state.calls.append(args)
        return state.reader

    state.save = save
    save()
    monkeypatch.setenv(ENV, str(path))
    monkeypatch.delenv("SSLKEYLOGFILE", raising=False)
    monkeypatch.setenv("KEYCLOAK_INTROSPECTION_CLIENT_ID", "introspection-only")
    monkeypatch.setattr(configuration, "KeycloakAccountReader", build)
    return state


def test_private_matching_configuration_creates_dedicated_reader(private: Any) -> None:
    assert configuration.build_account_reader(ISSUER) is private.reader
    assert private.calls == [(ISSUER, "account-reader", "synthetic-private-secret")]


@pytest.mark.parametrize("reason", ["unset", "issuer", "keylog"])
def test_disabled_before_any_file_read(private: Any, monkeypatch: pytest.MonkeyPatch,
                                      reason: str) -> None:
    if reason == "unset":
        monkeypatch.delenv(ENV)
    if reason == "keylog":
        monkeypatch.setenv("SSLKEYLOGFILE", "")

    def forbidden(*args: object) -> None:
        pytest.fail("disabled reader must not read private configuration")

    monkeypatch.setattr(configuration, "read_private_json", forbidden)
    assert configuration.build_account_reader(None if reason == "issuer" else ISSUER) is None
    assert private.calls == []


@pytest.mark.parametrize("changes", [
    {"enabled": False}, {"enabled": 1}, {"enabled": "true"},
    {"issuer": ISSUER + "/"}, {"issuer": None}, {"client_id": 7},
    {"client_secret": None}, {"client_id": "introspection-only"},
    {"endpoint": "https://other.invalid"}, {"verify_tls": False},
])
def test_closed_schema_and_trusted_issuer(private: Any, changes: Any) -> None:
    private.raw.update(changes)
    private.save()
    assert configuration.build_account_reader(ISSUER) is None
    assert private.calls == []


@pytest.mark.parametrize("body", ["[]", "null", "{}", "not json", "NaN",
                                   '{"enabled":true,"enabled":false}', "[" * 10000 + "]" * 10000,
                                   '{"enabled":true,"client_secret":"' + "x" * 65536 + '"}'])
def test_malformed_or_oversized_configuration(private: Any, body: str) -> None:
    private.path.write_text(body)
    assert configuration.build_account_reader(ISSUER) is None
    assert private.calls == []


@pytest.mark.parametrize("kind", ["relative", "parent", "missing", "file_mode", "dir_mode",
                                   "symlink", "parent_symlink", "hardlink"])
def test_insecure_paths_never_create_reader(private: Any, monkeypatch: pytest.MonkeyPatch,
                                           kind: str) -> None:
    path = private.path
    if kind == "relative":
        path = Path("private/reader.json")
    elif kind == "parent":
        path = path.parent / ".." / path.parent.name / path.name
    elif kind == "missing":
        path = path.with_name("missing")
    elif kind == "file_mode":
        path.chmod(0o644)
    elif kind == "dir_mode":
        path.parent.chmod(0o755)
    elif kind == "symlink":
        link = path.with_name("link")
        link.symlink_to(path)
        path = link
    elif kind == "parent_symlink":
        link = path.parent.with_name("link")
        link.symlink_to(path.parent, target_is_directory=True)
        path = link / path.name
    elif kind == "hardlink":
        os.link(path, path.with_name("linked"))
    monkeypatch.setenv(ENV, str(path))
    assert configuration.build_account_reader(ISSUER) is None
    assert private.calls == []


@pytest.mark.parametrize("error", [ValueError, OSError, RecursionError])
def test_file_reader_failures_stay_disabled(private: Any, monkeypatch: pytest.MonkeyPatch,
                                          capsys: Any, error: Any) -> None:
    def failed(*args: object) -> None:
        raise error("synthetic-private-secret")

    monkeypatch.setattr(configuration, "read_private_json", failed)
    assert configuration.build_account_reader(ISSUER) is None
    assert private.calls == [] and capsys.readouterr() == ("", "")


@pytest.mark.parametrize("error", [ValueError, OSError])
def test_constructor_failures_do_not_expose_configuration(private: Any,
                                                        monkeypatch: pytest.MonkeyPatch,
                                                        capsys: Any, error: Any) -> None:
    def failed(*args: object) -> None:
        raise error("synthetic-private-secret")

    monkeypatch.setattr(configuration, "KeycloakAccountReader", failed)
    assert configuration.build_account_reader(ISSUER) is None
    assert capsys.readouterr() == ("", "")
