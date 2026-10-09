"""Pure/fake-process preparation checks; no service, TLS material or identity mutation."""

import json
import platform
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from psycopg import ProgrammingError

from tools.local_acceptance import launch
from tools.local_acceptance.api import validate_api_environment
from tools.local_acceptance.identity_admin import HUMANS, identity_plan

PROFILE = launch.ROOT / "infra/local-acceptance/profile.example.json"


def profile() -> dict[str, Any]:
    value: dict[str, Any] = json.loads(PROFILE.read_text())
    return value


def plan() -> dict[str, Any]:
    return launch.compose_plan(
        profile(),
        json.loads((launch.ROOT / "infra/images.arm64-dev.lock.json").read_text()),
    )


@pytest.mark.parametrize(
    "fault", ["host", "port", "issuer", "ipv6", "real", "extra", "duplicate"]
)
def test_fixed_profile_rejects_ambiguous_inputs(fault: str) -> None:
    value = profile()
    if fault == "host":
        value["origins"]["web"] = "https://localhost.evil:19443"
    elif fault == "port":
        value["ports"]["web"] = 19446
    elif fault == "issuer":
        value["issuer"] = launch.ISSUER + "?"
    elif fault == "ipv6":
        value["bind_address"] = "::1"
    elif fault == "real":
        value["provider_transport"] = "real"
    elif fault == "extra":
        value["secret"] = "synthetic-never-echo"
    text = json.dumps(value)
    if fault == "duplicate":
        text = '{"schema_version":1,' + text[1:]
    with pytest.raises(ValueError):
        launch.parse_local_launch_profile(text)


def test_plan_cannot_read_tls_or_start(
    monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("default plan has side effects")

    monkeypatch.setattr(launch, "start", forbidden)
    monkeypatch.setattr(launch, "command", forbidden)
    assert launch.main(["--profile", str(PROFILE)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "PLAN_ONLY" and not result["real_calls_allowed"]
    assert result["ports"] == launch.PORTS


def test_missing_start_approval_never_reaches_side_effects(
    monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setattr(
        launch, "start", lambda *args: pytest.fail("unapproved startup")
    )
    assert launch.main(["--profile", str(PROFILE), "--action", "up"]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "LOCAL_START_NOT_CONFIRMED"


@pytest.mark.parametrize("fault", ["action", "project", "reference", "expiry", "extra"])
def test_operator_record_is_exact_and_unexpired(fault: str) -> None:
    value = {
        "action": "start_isolated_local_services",
        "project": plan()["project"],
        "approved_by": "synthetic operator",
        "approval_reference": "synthetic approval",
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    }
    if fault == "reference":
        value["approval_reference"] = ""
    elif fault == "expiry":
        value["expires_at"] = "2000-01-01T00:00:00+00:00"
    else:
        value[fault] = "wrong"
    with pytest.raises(ValueError):
        launch.approval_for_start(value, plan()["project"])


def effective() -> dict[str, Any]:
    p = plan()
    value: dict[str, Any] = {
        "name": p["project"],
        "networks": {"default": {"name": p["project"] + "_default"}},
        "volumes": {
            "platform-data": {"name": p["resources"]["platform_volume"]},
            "identity-data": {"name": p["resources"]["identity_volume"]},
        },
        "services": {},
    }
    for name, published, target, image, volume in (
        ("platform-db", 55434, 5432, "postgres", "platform-data"),
        ("keycloak-db", 55435, 5432, "postgres", "identity-data"),
        ("keycloak", 19445, 8443, "keycloak", None),
    ):
        value["services"][name] = {
            "image": p["images"][image],
            "platform": "linux/arm64",
            "ports": [
                {"host_ip": "127.0.0.1", "published": str(published), "target": target}
            ],
            "volumes": [
                {
                    "type": "volume",
                    "source": volume,
                    "target": "/var/lib/postgresql/data",
                }
            ],
        }
    value["services"]["keycloak"].update(
        user=launch.keycloak_user(),
        command=["start"],
        environment={
            "KC_HTTP_ENABLED": "false",
            "KC_HOSTNAME": launch.ORIGINS["identity"],
            "KC_HOSTNAME_STRICT": "true",
        },
        volumes=[
            {
                "type": "bind",
                "source": source,
                "target": "/run/local-tls/" + target,
                "read_only": True,
            }
            for source, target in (
                ("/synthetic/cert", "certificate.pem"),
                ("/synthetic/key", "private-key.pem"),
            )
        ],
    )
    value["services"]["keycloak"]["volumes"].append(
        {
            "type": "bind",
            "read_only": True,
            "source": str(
                launch.ROOT / "infra/keycloak/themes/agent-business-platform"
            ),
            "target": "/opt/keycloak/themes/agent-business-platform",
        }
    )
    return value


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "image",
        "port",
        "host",
        "volume",
        "mount",
        "writable",
        "http",
        "privileged",
        "extra_service",
        "user",
        "network",
    ],
)
def test_effective_compose_cannot_adopt_other_resources(fault: str | None) -> None:
    config = effective()
    if fault == "image":
        config["services"]["platform-db"]["image"] = "unqualified:latest"
    elif fault == "port":
        config["services"]["platform-db"]["ports"][0]["published"] = "55433"
    elif fault == "host":
        config["services"]["keycloak"]["ports"][0]["host_ip"] = "0.0.0.0"
    elif fault == "volume":
        config["volumes"]["platform-data"]["external"] = True
    elif fault == "mount":
        config["services"]["platform-db"]["volumes"][0]["type"] = "bind"
    elif fault == "writable":
        config["services"]["keycloak"]["volumes"][0]["read_only"] = False
    elif fault == "http":
        config["services"]["keycloak"]["environment"]["KC_HTTP_ENABLED"] = "true"
    elif fault == "privileged":
        config["services"]["keycloak"]["privileged"] = True
    elif fault == "extra_service":
        config["services"]["other"] = {}
    elif fault == "user":
        config["services"]["keycloak"]["user"] = "0:0"
    elif fault == "network":
        config["networks"]["default"]["external"] = True
    if fault is None:
        launch.validate_effective_compose(
            plan(), config, "/synthetic/cert", "/synthetic/key"
        )
    else:
        with pytest.raises(ValueError):
            launch.validate_effective_compose(
                plan(), config, "/synthetic/cert", "/synthetic/key"
            )


@pytest.mark.parametrize(
    "options,allowed",
    [
        ({}, True),
        ({"ipam": {}}, True),  # Actual Compose 5.5.1 default-network encoding.
        ({"ipam": None}, False),
        ({"ipam": []}, False),
        ({"ipam": ""}, False),
        ({"ipam": {"driver": "default"}}, False),
        ({"ipam": {"config": []}}, False),
        ({"ipam": {"config": [{"subnet": "192.0.2.0/24"}]}}, False),
        ({"ipam": {}, "external": True}, False),
        ({"ipam": {}, "external": False}, False),
        ({"ipam": {}, "driver": "bridge"}, False),
        ({"ipam": {}, "name": "historical_network"}, False),
    ],
)
def test_only_empty_default_ipam_normalization_is_compatible(
    options: dict[str, Any], allowed: bool
) -> None:
    config = effective()
    config["networks"]["default"].update(options)
    if allowed:
        launch.validate_effective_compose(
            plan(), config, "/synthetic/cert", "/synthetic/key"
        )
    else:
        with pytest.raises(ValueError, match="fresh_default_network_required"):
            launch.validate_effective_compose(
                plan(), config, "/synthetic/cert", "/synthetic/key"
            )


@pytest.mark.parametrize("fault", ["remote", "stopped_container", "existing_volume"])
def test_existing_or_remote_resources_fail_before_port_probe(
    fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def command(args: list[str], environment: Any) -> str:
        if "context" in args:
            return json.dumps(
                "tcp://remote:2376" if fault == "remote" else "unix:///local.sock"
            )
        if "ps" in args:
            return "existing" if fault == "stopped_container" else ""
        return "existing" if fault == "existing_volume" else ""

    monkeypatch.setattr(launch, "command", command)
    monkeypatch.setattr(
        socket,
        "socket",
        lambda *args: pytest.fail("port checked before resource rejection"),
    )
    with pytest.raises(ValueError):
        launch.require_fresh_resources(plan(), {})


@pytest.mark.parametrize(
    "field",
    [
        "KEYCLOAK_ISSUER",
        "KEYCLOAK_AUDIENCE",
        "KEYCLOAK_INTROSPECTION_CLIENT_ID",
        "PLATFORM_AUTHORIZATION_ENVIRONMENT",
        "PLATFORM_DATABASE_URL",
    ],
)
def test_api_refuses_wrong_identity_or_historical_database(field: str) -> None:
    env = {
        "PLATFORM_DATABASE_URL": "postgresql://local_platform:synthetic@127.0.0.1:55434/local_acceptance_platform",
        "KEYCLOAK_ISSUER": launch.ISSUER,
        "KEYCLOAK_AUDIENCE": "local-acceptance-api",
        "KEYCLOAK_INTROSPECTION_CLIENT_ID": "local-acceptance-api",
        "KEYCLOAK_INTROSPECTION_CLIENT_SECRET": "synthetic-only",
        "PLATFORM_AUTHORIZATION_ENVIRONMENT": "TEST",
    }
    validate_api_environment(profile(), env)
    env[field] = "wrong"
    with pytest.raises((ValueError, ProgrammingError)):
        validate_api_environment(profile(), env)


def test_nomination_and_realm_do_not_infer_identity_or_model_grants() -> None:
    from uuid import uuid4

    result = identity_plan(
        {name: str(uuid4()) for name in HUMANS}, "synthetic reference"
    )
    assert (
        not result["automatic_model_or_business_grants"]
        and result["issuer"] == launch.ISSUER
    )
    with pytest.raises(ValueError):
        identity_plan(
            {name: "someone@example.invalid" for name in HUMANS}, "synthetic reference"
        )
    realm = json.loads(
        (launch.ROOT / "infra/local-acceptance/realm.example.json").read_text()
    )
    assert "users" not in realm and realm["sslRequired"] == "all"
    assert realm["displayName"] == "Agent业务产出平台"
    assert realm["internationalizationEnabled"] is True
    assert realm["defaultLocale"] == "zh-CN"
    assert realm["supportedLocales"] == ["zh-CN", "en"]
    assert realm["realm"] == "local-acceptance-manual"
    assert "displayNameHtml" not in realm
    web, api = realm["clients"]
    assert (
        web["publicClient"]
        and web["attributes"]["pkce.code.challenge.method"] == "S256"
    )
    assert web["attributes"]["login_theme"] == "agent-business-platform"
    assert web["redirectUris"] == [launch.ORIGINS["web"] + "/login"]
    assert not api["publicClient"] and "secret" not in api
    assert all(
        not c["directAccessGrantsEnabled"] and not c["serviceAccountsEnabled"]
        for c in realm["clients"]
    )


def test_start_writes_private_configuration_before_fake_compose(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent_platform_api import local_credential_server

    from tools.local_acceptance import operator_password

    prepared = plan()
    config = effective()
    cert, key = tmp_path / "certificate", tmp_path / "private-key"
    cert.write_text("synthetic metadata")
    key.write_text("synthetic metadata")
    key.chmod(0o600)
    for mount, path in zip(
        config["services"]["keycloak"]["volumes"][:2], (cert, key), strict=True
    ):
        mount["source"] = str(path.resolve())
    config["services"]["keycloak"]["volumes"][2]["source"] = str(
        tmp_path.resolve() / "infra/keycloak/themes/agent-business-platform"
    )
    monkeypatch.setattr(launch, "ROOT", tmp_path.resolve())
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    monkeypatch.setattr(launch, "require_fresh_resources", lambda *a: None)
    monkeypatch.setattr(local_credential_server, "verify_server_tls", lambda *a: 19445)
    monkeypatch.setattr(
        operator_password, "bootstrap_password", lambda *a: "synthetic-password-only"
    )
    calls = []

    def command(arguments: list[str], environment: dict[str, str]) -> str:
        calls.append(arguments)
        return json.dumps(config) if "config" in arguments else ""

    monkeypatch.setattr(launch, "command", command)
    launch.start(prepared, cert, key)
    path = tmp_path / ".local/local-acceptance" / prepared["project"] / "services.env"
    assert path.is_file() and path.stat().st_mode & 0o077 == 0
    assert path.parent.stat().st_mode & 0o077 == 0
    assert len(calls) == 2 and "up" in calls[1]
