"""Explicit local confidential-client configuration; no rotation or public secret output."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import UUID

from .identity_admin import REALM, AdminPort
from .launch import ISSUER, ROOT, approval_for_action
from .local_state import read_private, require_absent, write_new_private
from .preflight import _unique_object

CLIENT = "local-acceptance-api"
ACTION = "configure_local_api_introspection"


def configuration_path(profile: dict[str, Any]) -> Path:
    return (
        ROOT
        / ".local/local-acceptance"
        / str(profile["resources"]["project"])
        / "api-runtime.json"
    )


def validate_configuration(value: Any, project: str) -> dict[str, str]:
    if (
        not isinstance(value, dict)
        or set(value)
        != {"project", "issuer", "client_id", "client_uuid", "client_secret"}
        or value["project"] != project
        or value["issuer"] != ISSUER
        or value["client_id"] != CLIENT
        or not all(isinstance(item, str) for item in value.values())
        or str(UUID(value["client_uuid"])) != value["client_uuid"]
        or not 16 <= len(value["client_secret"]) <= 1024
        or not value["client_secret"].isascii()
        or any(ord(char) < 33 or ord(char) > 126 for char in value["client_secret"])
    ):
        raise ValueError("exact_local_introspection_configuration_required")
    return value


def configure(
    admin: AdminPort, profile: dict[str, Any], approval: dict[str, Any]
) -> None:
    project = profile["resources"]["project"]
    approval_for_action(approval, project, ACTION)
    path = configuration_path(profile)
    require_absent(
        path
    )  # before authenticated client/secret lookup; never adopt old state
    realm = admin.request("GET", f"/admin/realms/{REALM}")
    if (
        not isinstance(realm, dict)
        or realm.get("realm") != REALM
        or realm.get("enabled") is not True
    ):
        raise ValueError("exact_enabled_realm_required")
    rows = admin.request("GET", f"/admin/realms/{REALM}/clients?clientId={CLIENT}")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("exact_confidential_client_required")
    identity = rows[0].get("id")
    if (
        not isinstance(identity, str)
        or str(UUID(identity)) != identity
        or rows[0].get("clientId") != CLIENT
    ):
        raise ValueError("exact_confidential_client_required")
    client_path = f"/admin/realms/{REALM}/clients/{identity}"
    client = admin.request("GET", client_path)
    expected = {
        "id": identity,
        "clientId": CLIENT,
        "protocol": "openid-connect",
        "enabled": True,
        "publicClient": False,
        "clientAuthenticatorType": "client-secret",
        "standardFlowEnabled": False,
        "implicitFlowEnabled": False,
        "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": False,
    }
    if not isinstance(client, dict) or any(
        type(client.get(key)) is not type(value) or client.get(key) != value
        for key, value in expected.items()
    ):
        raise ValueError("exact_confidential_client_required")
    # Supported read-only endpoint. POST generates/rotates material and is never called.
    credential = admin.request("GET", client_path + "/client-secret")
    if not isinstance(credential, dict) or credential.get("type") != "secret":
        raise ValueError("local_client_secret_unavailable")
    value = validate_configuration(
        {
            "project": project,
            "issuer": ISSUER,
            "client_id": CLIENT,
            "client_uuid": identity,
            "client_secret": credential.get("value"),
        },
        project,
    )
    write_new_private(path, json.dumps(value).encode())


def load(profile: dict[str, Any]) -> dict[str, str]:
    return validate_configuration(
        json.loads(
            read_private(configuration_path(profile)), object_pairs_hook=_unique_object
        ),
        profile["resources"]["project"],
    )
