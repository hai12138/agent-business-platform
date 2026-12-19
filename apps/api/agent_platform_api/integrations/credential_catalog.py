"""Safe metadata for operator-registered integration credentials; never resolve material."""

import os
from collections.abc import Mapping
from typing import Literal
from uuid import UUID

from agent_platform_api.capability.models import ContractModel

from .settings import CredentialSetting

CredentialKind = Literal[
    "bearer", "database_password", "callback_secret", "api_key", "basic"
]


class CredentialReference(ContractModel):
    id: UUID
    name: str
    kind: CredentialKind
    environment: Literal["TEST"] = "TEST"
    available: bool
    stored: bool = False


class IntegrationCredentialCatalog:
    def __init__(self, settings: tuple[CredentialSetting, ...]) -> None:
        self.settings = settings

    def references(
        self, kind: CredentialKind, *, environ: Mapping[str, str] | None = None
    ) -> tuple[CredentialReference, ...]:
        values = os.environ if environ is None else environ
        return tuple(
            CredentialReference(
                id=item.id,
                name=item.name or str(item.id),
                kind=item.kind,
                available=bool(values.get(item.variable))
                and "\x00" not in values.get(item.variable, ""),
            )
            for item in self.settings
            if item.kind == kind
        )
