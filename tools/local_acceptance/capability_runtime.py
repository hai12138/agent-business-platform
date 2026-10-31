"""Explicit owner-private S4 capability runtime settings for the local TEST API; not discovered."""

from __future__ import annotations

import json
from pathlib import Path

from .preflight import _unique_object
from .workflow_engine import read_owner_private

SCHEMA_VERSION = "local-capability-runtime/1"
_MAX_BYTES = 65_536


def read_capability_runtime_file(path: Path) -> str:
    """Return canonical integration settings JSON after validating every byte.

    The closed launcher environment carries no credential values, so credential references
    are refused rather than composed into adapters that could never authenticate.
    """
    try:
        from agent_platform_api.integrations.settings import IntegrationSettings

        value = json.loads(read_owner_private(path, _MAX_BYTES), object_pairs_hook=_unique_object)
        if (
            not isinstance(value, dict)
            or set(value) != {"schema_version", "integration_settings"}
            or value["schema_version"] != SCHEMA_VERSION
            or not isinstance(value["integration_settings"], dict)
        ):
            raise ValueError()
        settings = IntegrationSettings.model_validate(value["integration_settings"])
        if settings.credentials:
            raise ValueError()
        return settings.model_dump_json()
    except Exception:  # noqa: BLE001 - owner-private parsing failures must stay redacted
        raise ValueError("capability_runtime_configuration") from None


def capability_runtime_environment(settings: str) -> dict[str, str]:
    return {"PLATFORM_CAPABILITY_RUNTIME": "enabled", "PLATFORM_INTEGRATION_SETTINGS": settings}
