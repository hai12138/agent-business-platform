"""Operator-only configuration. HTTP bodies cannot define permits or environment variable names."""

import ipaddress
import json
import os
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.capability.models import ContractModel


class NetworkPermitSetting(ContractModel):
    source_id: UUID
    environment: Literal["TEST"]
    host: str = Field(min_length=1, max_length=253, pattern="^[A-Za-z0-9.:-]+$")
    port: int = Field(ge=1, le=65535)
    addresses: tuple[str, ...] = Field(min_length=1, max_length=20)
    database: str | None = Field(default=None, pattern="^[A-Za-z_][A-Za-z0-9_]{0,62}$")

    @model_validator(mode="after")
    def safe_addresses(self) -> Self:
        for address in self.addresses:
            value = ipaddress.ip_address(address)
            if value.is_unspecified or value.is_multicast or value.is_link_local:
                raise ValueError("unsafe destination")
        return self


class CredentialSetting(ContractModel):
    id: UUID
    environment: Literal["TEST"]
    kind: Literal["bearer", "database_password", "callback_secret", "api_key", "basic"]
    variable: str = Field(pattern="^[A-Z][A-Z0-9_]{0,127}$")
    name: str | None = Field(default=None, min_length=1, max_length=160, pattern=r"^[^\x00]+$")


class IntegrationSettings(ContractModel):
    network_permits: tuple[NetworkPermitSetting, ...] = Field(default=(), max_length=500)
    credentials: tuple[CredentialSetting, ...] = Field(default=(), max_length=500)

    @model_validator(mode="after")
    def unique_credentials(self) -> Self:
        if len({(item.id, item.environment) for item in self.credentials}) != len(self.credentials):
            raise ValueError("duplicate credential reference")
        return self


def read_integration_settings() -> IntegrationSettings | None:
    if not os.getenv("PLATFORM_CAPABILITY_RUNTIME"):
        return None
    if os.environ["PLATFORM_CAPABILITY_RUNTIME"] != "enabled":
        raise ValueError("integration_configuration_invalid")
    raw = os.getenv("PLATFORM_INTEGRATION_SETTINGS", "{}")
    if len(raw.encode()) > 65536:
        raise ValueError("integration_configuration_invalid")

    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate configuration key")
            result[key] = value
        return result

    try:
        return IntegrationSettings.model_validate(json.loads(raw, object_pairs_hook=unique))
    except (ValueError, RecursionError):
        raise ValueError("integration_configuration_invalid") from None
