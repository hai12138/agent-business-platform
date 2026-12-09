"""Load the explicitly enabled, private, dedicated identity administrator."""

import os
from pathlib import Path

from agent_platform_api.provider_execution.probe_policy_file import read_private_json

from .keycloak_admin import KeycloakUserAdmin


def _account_label_client_id() -> str | None:
    configured = os.getenv("PLATFORM_ACCOUNT_LABEL_READER_FILE")
    if not configured:
        return None
    path = Path(configured)
    if not path.is_absolute() or ".." in path.parts:
        return None
    try:
        raw = read_private_json(path)
    except (ValueError, OSError, RecursionError):
        return None
    if not isinstance(raw, dict):
        return None
    client_id = raw.get("client_id")
    return client_id if isinstance(client_id, str) else None


def build_identity_admin(trusted_issuer: str | None) -> KeycloakUserAdmin | None:
    configured = os.getenv("PLATFORM_IDENTITY_ADMIN_FILE")
    if not configured or not trusted_issuer or "SSLKEYLOGFILE" in os.environ:
        return None
    path = Path(configured)
    if not path.is_absolute() or ".." in path.parts:
        return None
    try:
        raw = read_private_json(path)
    except (ValueError, OSError, RecursionError):
        return None
    if (
        not isinstance(raw, dict)
        or set(raw) != {"enabled", "issuer", "client_id", "client_secret"}
        or raw["enabled"] is not True
        or any(not isinstance(raw[key], str) for key in ("issuer", "client_id", "client_secret"))
        or raw["issuer"] != trusted_issuer
        or raw["client_id"] == os.getenv("KEYCLOAK_INTROSPECTION_CLIENT_ID")
        or (
            _account_label_client_id() is not None
            and raw["client_id"] == _account_label_client_id()
        )
    ):
        return None
    try:
        return KeycloakUserAdmin(
            raw["issuer"],
            raw["client_id"],
            raw["client_secret"],
            internal_base_url=os.getenv("KEYCLOAK_INTERNAL_BASE_URL") or None,
        )
    except (ValueError, OSError):
        return None
