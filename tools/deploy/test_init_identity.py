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
    monkeypatch.setattr(
        prepare_container,
        "LOCK",
        Path(__file__).resolve().parents[2] / "infra/deploy/artifacts.lock.json",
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


def test_prepare_derives_the_dsh_manifests_and_the_calendar_section_from_the_lock(
    tmp_path: Path, monkeypatch
) -> None:
    lock = Path(__file__).resolve().parents[2] / "infra/deploy/artifacts.lock.json"
    monkeypatch.setattr(prepare_container, "LOCK", lock)
    prepare_container.dsh_manifests(tmp_path)
    agent = json.loads((tmp_path / "agent-session-manifest.json").read_text())
    model = json.loads((tmp_path / "dsh-artifact-manifest.json").read_text())
    entries = {e["name"]: e for e in json.loads(lock.read_text())["artifacts"]}
    assert agent["bundle_sha256"] == entries["agent-host"]["sha256"] and agent[
        "dsh_commit"
    ].startswith("ddefc45f")
    assert model["bundle_sha256"] == entries["model-host"]["sha256"] and model[
        "runner"
    ].endswith("host-runner.mjs")
    section = prepare_container.profile(tmp_path, tmp_path, tmp_path, True)["calendar"]
    assert section["pytz_wheel"].endswith("pytz-2026.5-py2.py3-none-any.whl")


def test_mark_container_adds_the_flag_to_an_older_profile(tmp_path: Path) -> None:
    import json

    path = tmp_path / "runtime-profile.json"
    path.write_text(json.dumps({"schema": "runtime-profile/1", "pins": {}}))
    prepare_container.mark_container(path)
    assert json.loads(path.read_text())["installation"] == "container"
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    before = path.read_text()
    prepare_container.mark_container(path)
    assert path.read_text() == before
