from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from tools.deploy import init_identity, prepare_container


def test_client_representations_follow_the_public_url_and_the_documented_service_clients() -> (
    None
):
    clients = {
        c["clientId"]: c
        for c in init_identity.client_representations(
            "https://h.example", "abp-web", "abp-api"
        )
    }
    assert clients["abp-web"]["redirectUris"] == ["https://h.example/login"]
    assert clients["abp-web"]["webOrigins"] == ["https://h.example"]
    assert (
        clients["abp-web"]["publicClient"] is True
        and clients["abp-web"]["attributes"]["pkce.code.challenge.method"] == "S256"
    )
    assert (
        clients["abp-api"]["publicClient"] is False
        and clients["abp-api"]["serviceAccountsEnabled"] is False
    )
    for name in (
        init_identity.IDENTITY_ADMIN_CLIENT,
        init_identity.ACCOUNT_READER_CLIENT,
    ):
        assert (
            clients[name]["serviceAccountsEnabled"] is True
            and clients[name]["standardFlowEnabled"] is False
        )
    assert init_identity.IDENTITY_ADMIN_ROLES == (
        "manage-users",
        "view-users",
        "query-users",
    )
    assert "manage-users" not in init_identity.ACCOUNT_READER_ROLES


def test_prepare_writes_private_files_once(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(Path, "mkdir", Path.mkdir)
    env = {
        "ABP_SECRETS_DIR": str(tmp_path / "secrets"),
        "ABP_TLS_DIR": str(tmp_path / "tls"),
        "ABP_STATE_DIR": str(tmp_path / "state"),
        "FLOWABLE_BASE_URL": "http://flowable:8080/flowable-rest/service",
        "FLOWABLE_USER": "u",
        "FLOWABLE_PASSWORD": "p",
    }
    original = Path
    # /var/lib/abp/install is created by the image; redirect it for the test
    monkeypatch.setattr(
        prepare_container,
        "Path",
        lambda value: original(
            str(value).replace("/var/lib/abp", str(tmp_path / "var"))
        ),
    )
    prepare_container.prepare(env)
    first = {p.name: p.read_bytes() for p in (tmp_path / "secrets").iterdir()}
    prepare_container.prepare(env)
    assert first == {p.name: p.read_bytes() for p in (tmp_path / "secrets").iterdir()}
    assert stat.S_IMODE(os.stat(tmp_path / "secrets").st_mode) == 0o700
    profile = json.loads((tmp_path / "secrets" / "runtime-profile.json").read_text())
    assert (
        profile["workers"] is False
        and "content" not in profile
        and profile["agent"] == {}
    )
    assert (
        stat.S_IMODE(
            os.stat(tmp_path / "secrets" / "model-credentials.key.json").st_mode
        )
        == 0o600
    )
