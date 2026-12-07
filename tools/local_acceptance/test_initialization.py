"""Synthetic Admin API and verified migration preparation; never opens a service."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
import pytest

from tools.local_acceptance import identity_admin, initialize, migrate
from tools.local_acceptance.grants import tester_policies as make_tester_policies
from tools.local_acceptance.launch import ROOT
from tools.local_acceptance.test_security import profile


def approval(action: str) -> dict[str, str]:
    return {
        "action": action,
        "project": profile()["resources"]["project"],
        "approved_by": "synthetic",
        "approval_reference": "synthetic test only",
        "expires_at": (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
    }


class AdminDouble:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any, int]] = []
        self.users = {
            name: {"username": name, "id": str(uuid4()), "enabled": True}
            for name in identity_admin.HUMANS
        }
        self.existing = False
        self.duplicate = False

    def request(
        self, method: str, path: str, body: Any = None, *, expected: int = 200
    ) -> Any:
        self.calls.append((method, path, body, expected))
        if method == "POST":
            return None
        if path == "/admin/realms":
            return [{"realm": identity_admin.REALM}] if self.existing else []
        if "/users?" in path:
            rows = [
                value
                for name, value in self.users.items()
                if "username=" + name + "&" in path
            ]
            return rows * (2 if self.duplicate else 1)
        return {"realm": identity_admin.REALM, "enabled": True}


def test_named_humans_are_resolved_after_creation_without_passwords() -> None:
    admin = AdminDouble()
    result = identity_admin.create_realm_and_humans(
        admin, profile(), approval("create_local_realm_and_named_humans")
    )
    assert result == {name: row["id"] for name, row in admin.users.items()}
    writes = [body for method, _path, body, _status in admin.calls if method == "POST"]
    assert len(writes) == 3 and "users" not in writes[0]
    assert all(set(user) == {"username", "enabled"} for user in writes[1:])
    assert all(
        "password" not in json.dumps(body) and "credentials" not in json.dumps(body)
        for body in writes
    )


@pytest.mark.parametrize(
    "fault",
    ["existing", "duplicate", "disabled", "service", "same-subject", "username"],
)
def test_identity_mismatch_or_uncertain_old_realm_is_not_adopted(fault: str) -> None:
    admin = AdminDouble()
    first, second = identity_admin.HUMANS
    if fault == "existing":
        admin.existing = True
    elif fault == "duplicate":
        admin.duplicate = True
    elif fault == "disabled":
        admin.users[first]["enabled"] = False
    elif fault == "service":
        admin.users[first]["serviceAccountClientId"] = "unexpected"
    elif fault == "same-subject":
        admin.users[first]["id"] = admin.users[second]["id"]
    else:
        admin.users[first]["username"] = "different"
    with pytest.raises(ValueError):
        identity_admin.create_realm_and_humans(
            admin, profile(), approval("create_local_realm_and_named_humans")
        )
    if fault == "existing":
        assert all(method == "GET" for method, *_ in admin.calls)


def test_default_initialization_plan_cannot_read_service_passwords(
    monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setattr(
        initialize,
        "new_service_configuration",
        lambda *args: pytest.fail("secret read"),
    )
    assert (
        initialize.main(
            [
                "--profile",
                str(ROOT / "infra/local-acceptance/profile.example.json"),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "PLAN_ONLY"


def test_manifest_names_and_bytes_are_all_verified() -> None:
    plan = migrate.migration_plan()
    manifest = json.loads(migrate.MANIFEST.read_text())
    assert len(plan) == len(manifest["chain"])
    for entry, (name, text) in zip(manifest["chain"], plan, strict=True):
        if "path" in entry:
            assert name == entry["path"] and text == (ROOT / name).read_text()
            assert hashlib.sha256(text.encode()).hexdigest() == entry["sha256"]
    # the original 75-migration baseline keeps its pins and relative order inside the full chain
    baseline = [row["path"] for row in manifest["migrations"][:75]]
    assert [name for name, _ in plan if name in baseline] == baseline


@pytest.mark.parametrize(
    "omitted",
    [
        ("0073",),
        ("0074",),
        ("0073", "0074"),
        ("0075",),
        ("0076",),
        ("0075", "0076"),
        ("0077",),
        ("0078",),
    ],
)
def test_approved_followup_migrations_cannot_be_omitted(
    omitted: tuple[str, ...], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    value = json.loads(migrate.MANIFEST.read_text())
    value["chain"] = [
        row for row in value["chain"] if Path(row.get("path", "")).name[:4] not in omitted
    ]
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(value))
    monkeypatch.setattr(
        psycopg, "connect", lambda *args: pytest.fail("unverified connection")
    )
    with pytest.raises(ValueError, match="migration_chain_incomplete"):
        migrate.migration_plan(manifest=path)


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("missing", "migration_chain_incomplete"),
        ("extra", "migration_duplicate"),
        ("0060", "migration_chain_incomplete|No such file"),
        ("0068", "migration_excluded_file_in_chain"),
        ("hash", "migration_checksum_mismatch"),
        ("policy-hash", "migration_checksum_mismatch"),
        ("order", "migration_chain_out_of_order"),
    ],
)
def test_invalid_migration_snapshot_fails_before_connect(
    fault: str, message: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    value = json.loads(migrate.MANIFEST.read_text())
    chain = value["chain"]
    rows = [row for row in chain if "path" in row]
    if fault == "missing":
        chain.remove(rows[-1])
    elif fault == "extra":
        chain.append(rows[-1])
    elif fault == "0060":
        rows[-2]["path"] = "migrations/platform/0060_unqualified.up.sql"
    elif fault == "0068":
        rows[-4]["path"] = "migrations/platform/0068_agent_delivery.up.sql"
    elif fault == "order":
        first = next(
            i
            for i, row in enumerate(chain)
            if row.get("path", "").endswith("0003_role_catalog.up.sql")
        )
        chain[first], chain[first + 1] = chain[first + 1], chain[first]
    elif fault == "policy-hash":
        rows[-1]["sha256"] = "0" * 64
    else:
        rows[0]["sha256"] = "0" * 64
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(value))
    monkeypatch.setattr(
        psycopg, "connect", lambda *a: pytest.fail("unverified connection")
    )
    with pytest.raises((ValueError, FileNotFoundError), match=message):
        migrate.migration_plan(manifest=path)


def test_tester_grants_are_exact_and_never_administrative() -> None:
    role, registry, policy = uuid4(), uuid4(), uuid4()
    values = make_tester_policies(role, registry, policy)
    assert len(values) == 11
    assert all(
        v.domain.value == "platform" and v.environment == "TEST" and v.role_id == role
        for v in values
    )
    for value in values:
        if value.resource_type in (
            "model_registry",
            "model_credential",
            "model_policy",
        ):
            assert value.scope.value == "explicit_resources"
            assert value.resource_ids == (
                (policy,) if value.resource_type == "model_policy" else (registry,)
            )
        else:
            assert value.resource_type == "business_definition"
            assert value.scope.value == (
                "all" if value.action == "create" else "self_owned"
            )
            assert value.action in ("create", "read", "propose")
