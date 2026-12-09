"""Load an explicitly enabled, private, dedicated account reader at app startup."""

import os
from pathlib import Path

from agent_platform_api.provider_execution.probe_policy_file import read_private_json

from .keycloak import KeycloakAccountReader


def _internal() -> dict[str, str]:
    value = os.getenv("KEYCLOAK_INTERNAL_BASE_URL")
    return {"internal_base_url": value} if value else {}


def build_account_reader(trusted_issuer: str | None) -> KeycloakAccountReader | None:
    configured = os.getenv("PLATFORM_ACCOUNT_LABEL_READER_FILE")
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
    ):
        return None
    try:
        return KeycloakAccountReader(
            raw["issuer"], raw["client_id"], raw["client_secret"], **_internal()
        )
    except (ValueError, OSError):
        return None
