"""Fixed local Keycloak Admin API preparation; no user password collection or retry."""

from __future__ import annotations

import http.client
import json
import os
import socket
import ssl
from typing import Any, Protocol
from urllib.parse import urlencode
from uuid import UUID

from .launch import ISSUER, ROOT, approval_for_action

REALM = "local-acceptance-manual"
HUMANS = ("local-access-admin", "local-model-tester")


class AdminPort(Protocol):
    def request(
        self, method: str, path: str, body: Any = None, *, expected: int = 200
    ) -> Any: ...


class _LocalTLS(http.client.HTTPSConnection):
    def __init__(self, context: ssl.SSLContext) -> None:
        super().__init__("localhost", 19445, timeout=10, context=context)
        self.local_context = context

    def connect(self) -> None:
        connection = socket.create_connection(
            ("127.0.0.1", 19445), timeout=self.timeout
        )
        try:
            self.sock = self.local_context.wrap_socket(
                connection, server_hostname="localhost"
            )
        except Exception:
            connection.close()
            raise


class KeycloakAdmin:
    """New-environment service material supplied explicitly; never read historical files."""

    def __init__(self, bootstrap_password: str) -> None:
        if "SSLKEYLOGFILE" in os.environ or not bootstrap_password:
            raise ValueError("explicit_safe_identity_session_required")
        self._context = ssl.create_default_context()
        self._context.minimum_version = ssl.TLSVersion.TLSv1_2
        payload = urlencode(
            {
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": "local-bootstrap",
                "password": bootstrap_password,
            }
        ).encode()
        result = self._exchange(
            "POST",
            "/realms/master/protocol/openid-connect/token",
            payload,
            {"Content-Type": "application/x-www-form-urlencoded"},
            200,
        )
        token = result.get("access_token") if isinstance(result, dict) else None
        if (
            not isinstance(token, str)
            or not token
            or len(token) > 16384
            or not token.isascii()
            or any(c.isspace() for c in token)
        ):
            raise ValueError("local_admin_session_unavailable")
        self._token = token

    def _exchange(
        self,
        method: str,
        path: str,
        body: bytes | None,
        headers: dict[str, str],
        expected: int,
    ) -> Any:
        connection = _LocalTLS(self._context)
        try:
            connection.request(
                method,
                path,
                body=body,
                headers=headers | {"Accept": "application/json"},
            )
            response = connection.getresponse()
            raw = response.read(262145)
            if response.status != expected or len(raw) > 262144:
                raise ValueError("local_identity_operation_not_confirmed")
            if not raw:
                return None
            if (
                response.getheader("Content-Type", "").split(";")[0]
                != "application/json"
            ):
                raise ValueError("local_identity_response_invalid")
            return json.loads(raw)
        except Exception:  # noqa: BLE001 -- no tokens, passwords or response text in errors
            raise ValueError("local_identity_operation_not_confirmed") from None
        finally:
            connection.close()

    def request(
        self, method: str, path: str, body: Any = None, *, expected: int = 200
    ) -> Any:
        if not path.startswith("/admin/realms") or "\r" in path or "\n" in path:
            raise ValueError("local_admin_path_invalid")
        return self._exchange(
            method,
            path,
            None if body is None else json.dumps(body).encode(),
            {
                "Authorization": "Bearer " + self._token,
                "Content-Type": "application/json",
            },
            expected,
        )


def resolve_humans(admin: AdminPort) -> dict[str, str]:
    realm = admin.request("GET", f"/admin/realms/{REALM}")
    if (
        not isinstance(realm, dict)
        or realm.get("realm") != REALM
        or realm.get("enabled") is not True
    ):
        raise ValueError("exact_enabled_realm_required")
    result = {}
    for name in HUMANS:
        rows = admin.request(
            "GET",
            f"/admin/realms/{REALM}/users?"
            + urlencode({"username": name, "exact": "true", "max": 2}),
        )
        if (
            not isinstance(rows, list)
            or len(rows) != 1
            or rows[0].get("username") != name
            or rows[0].get("enabled") is not True
            or rows[0].get("serviceAccountClientId") is not None
            or not isinstance(rows[0].get("id"), str)
        ):
            raise ValueError("exact_enabled_human_required")
        subject = rows[0]["id"]
        if str(UUID(subject)) != subject:
            raise ValueError("canonical_subject_required")
        result[name] = subject
    if len(set(result.values())) != len(HUMANS):
        raise ValueError("distinct_humans_required")
    return result


def create_realm_and_humans(
    admin: AdminPort, profile: dict[str, Any], approval: dict[str, Any]
) -> dict[str, str]:
    approval_for_action(
        approval, profile["resources"]["project"], "create_local_realm_and_named_humans"
    )
    # Existing realm means stop, including an earlier uncertain attempt; never adopt.
    realms = admin.request("GET", "/admin/realms")
    if not isinstance(realms, list) or any(row.get("realm") == REALM for row in realms):
        raise ValueError("fresh_realm_required")
    realm = json.loads((ROOT / "infra/local-acceptance/realm.example.json").read_text())
    if realm.get("realm") != REALM or "users" in realm:
        raise ValueError("reviewed_realm_required")
    admin.request("POST", "/admin/realms", realm, expected=201)
    for name in HUMANS:
        admin.request(
            "POST",
            f"/admin/realms/{REALM}/users",
            {"username": name, "enabled": True},
            expected=201,
        )
    # Password setup is a Human operation in Keycloak; no password reset API is used.
    return resolve_humans(admin)


def identity_plan(
    subjects: dict[str, str], approval_reference: str
) -> dict[str, object]:
    if (
        set(subjects) != set(HUMANS)
        or not approval_reference.strip()
        or any(str(UUID(subjects[name])) != subjects[name] for name in HUMANS)
        or len(set(subjects.values())) != len(HUMANS)
    ):
        raise ValueError("explicit_verified_humans_required")
    return {
        "issuer": ISSUER,
        "humans": subjects,
        "kind": "human",
        "approval_reference": approval_reference,
        "bootstrap_username": HUMANS[0],
        "automatic_model_or_business_grants": False,
    }
