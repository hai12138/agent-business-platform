"""Synthetic-only refresh safety tests; never inspect real service material."""

import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from tools.local_acceptance import refresh_login_theme as theme
from tools.local_acceptance.launch import validate_effective_compose
from tools.local_acceptance.test_launch import PROFILE, effective, plan


def approval() -> dict[str, str]:
    return {
        "action": "refresh_local_login_theme",
        "project": plan()["project"],
        "approved_by": "synthetic",
        "approval_reference": "synthetic approval",
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    }


def current(mounted: bool = False) -> dict[str, Any]:
    p = plan()
    result = {}
    for name in p["services"]:
        is_identity = name == "keycloak"
        port, target = {
            "platform-db": (55434, 5432),
            "keycloak-db": (55435, 5432),
            "keycloak": (19445, 8443),
        }[name]
        mounts = (
            [
                {"Type": "bind", "Source": source, "Destination": target, "RW": False}
                for source, target in (
                    ("/synthetic/cert", "/run/local-tls/certificate.pem"),
                    ("/synthetic/key", "/run/local-tls/private-key.pem"),
                )
            ]
            if is_identity
            else [
                {
                    "Type": "volume",
                    "Name": p["resources"][
                        "platform_volume"
                        if name == "platform-db"
                        else "identity_volume"
                    ],
                    "Destination": "/var/lib/postgresql/data",
                }
            ]
        )
        if is_identity and mounted:
            mounts.append(
                {
                    "Type": "bind",
                    "Source": str(theme.THEME),
                    "Destination": theme.TARGET,
                    "RW": False,
                }
            )
        result[name] = {
            "id": name + "-id",
            "name": "/" + p["project"] + "-" + name + "-1",
            "image": p["images"]["keycloak" if is_identity else "postgres"],
            "labels": {
                "com.docker.compose.project": p["project"],
                "com.docker.compose.service": name,
            },
            "mounts": mounts,
            "ports": {
                str(target) + "/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(port)}]
            },
            "running": True,
            "started_at": "synthetic-start",
        }
    return result


def arrange(
    monkeypatch: pytest.MonkeyPatch,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> list[list[str]]:
    calls = []
    states = iter([before or current(), after or current(True)])
    monkeypatch.setattr(theme, "environment", dict)
    monkeypatch.setattr(
        theme, "private_envfile", lambda p: Path("/synthetic/private.env")
    )
    monkeypatch.setattr(theme, "snapshot", lambda p, e: next(states))

    def command(args: list[str], env: dict[str, str]) -> str:
        calls.append(args)
        if "config" in args:
            config = effective()
            config["services"]["keycloak"]["environment"]["KC_DB_PASSWORD"] = (
                "synthetic-never-output"
            )
            return json.dumps(config)
        return ""

    monkeypatch.setattr(theme, "command", command)
    return calls


def test_default_plan_does_not_read_service_files_or_touch_docker(
    monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def forbidden(*args: Any) -> Any:
        pytest.fail("plan had side effects")

    monkeypatch.setattr(theme, "refresh", forbidden)
    monkeypatch.setattr(theme, "command", forbidden)
    assert theme.main(["--profile", str(PROFILE)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "PLAN_ONLY"


def test_refresh_only_keycloak_never_reinitializes_or_changes_databases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = arrange(monkeypatch)
    result = theme.refresh(plan(), approval())
    assert result["database_containers_unchanged"] is True
    assert result["client_selection"] == "HUMAN_ADMIN_REQUIRED"
    assert len(calls) == 2
    assert calls[1][calls[1].index("up") :] == [
        "up",
        "--detach",
        "--no-deps",
        "--force-recreate",
        "--pull",
        "never",
        "--wait",
        "--wait-timeout",
        "90",
        "keycloak",
    ]
    assert not any(
        arg in {"down", "rm", "volume", "restart"} for call in calls for arg in call
    )


@pytest.mark.parametrize("fault", ["action", "project", "expired"])
def test_wrong_authority_cannot_reach_docker(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    calls = arrange(monkeypatch)
    record = approval()
    record["expires_at" if fault == "expired" else fault] = (
        "2000-01-01T00:00:00+00:00" if fault == "expired" else "wrong"
    )
    with pytest.raises(ValueError):
        theme.refresh(plan(), record)
    assert not calls


@pytest.mark.parametrize("fault", ["rw", "extra", "key_path", "theme_path"])
def test_mount_drift_stops_before_refresh(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    before = current(True)
    mounts = before["keycloak"]["mounts"]
    if fault == "rw":
        mounts[-1]["RW"] = True
    elif fault == "extra":
        mounts.append(
            {
                "Type": "bind",
                "Source": "/synthetic/unrelated",
                "Destination": "/other",
                "RW": False,
            }
        )
    else:
        mounts[1 if fault == "key_path" else -1]["Source"] = "/synthetic/unapproved"
    calls = arrange(monkeypatch, before=before)
    with pytest.raises(ValueError):
        theme.refresh(plan(), approval())
    assert len(calls) == 1 and "config" in calls[0]


@pytest.mark.parametrize("fault", ["replaced_db", "restarted_db", "missing_mount"])
def test_postconditions_do_not_claim_success_on_partial_operation(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    after = current(True)
    if fault == "replaced_db":
        after["platform-db"]["id"] = "different"
    elif fault == "restarted_db":
        after["platform-db"]["started_at"] = "later"
    else:
        after["keycloak"]["mounts"].pop()
    arrange(monkeypatch, after=after)
    with pytest.raises(ValueError):
        theme.refresh(plan(), approval())


@pytest.mark.parametrize(
    "fault", [None, "project", "service", "image", "port", "database", "stopped"]
)
def test_public_inspection_rejects_foreign_or_modified_resources(
    monkeypatch: pytest.MonkeyPatch, fault: str | None
) -> None:
    values = current()
    value = values["platform-db"]
    if fault in ("project", "service"):
        value["labels"]["com.docker.compose." + fault] = "other"
    elif fault == "image":
        value["image"] = "latest"
    elif fault == "port":
        value["ports"]["5432/tcp"][0]["HostIp"] = "0.0.0.0"
    elif fault == "database":
        value["mounts"][0]["Name"] = "historical-volume"
    elif fault == "stopped":
        value["running"] = False
    calls = []

    def command(args: list[str], env: dict[str, str]) -> str:
        calls.append(args)
        return json.dumps(
            next(value for value in values.values() if value["name"] == "/" + args[-1])
        )

    monkeypatch.setattr(theme, "command", command)
    if fault:
        with pytest.raises(ValueError):
            theme.snapshot(plan(), {})
    else:
        assert theme.snapshot(plan(), {}) == values
    assert calls and all("Config.Env" not in str(call) for call in calls)


def test_errors_never_echo_private_config_or_raw_process_diagnostics(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: Any
) -> None:
    def fail(*args: Any) -> Any:
        raise ValueError("synthetic-private-password-path-and-config")

    record = tmp_path / "approval.json"
    record.write_text(json.dumps(approval()))
    monkeypatch.setattr(theme, "refresh", fail)
    assert (
        theme.main(
            [
                "--profile",
                str(PROFILE),
                "--action",
                "refresh",
                "--operator-record",
                str(record),
            ]
        )
        == 2
    )
    output = capsys.readouterr().out
    assert "synthetic-private" not in output
    assert json.loads(output)["status"] == "THEME_REFRESH_NOT_CONFIRMED"


def test_exact_theme_mount_required_in_effective_config() -> None:
    config = effective()
    for modification in ("remove", "write", "other"):
        changed = copy.deepcopy(config)
        mounts = changed["services"]["keycloak"]["volumes"]
        if modification == "remove":
            mounts.pop()
        elif modification == "write":
            mounts[-1]["read_only"] = False
        else:
            mounts[-1]["source"] = "/other"
        with pytest.raises(ValueError):
            validate_effective_compose(
                plan(), changed, "/synthetic/cert", "/synthetic/key"
            )
