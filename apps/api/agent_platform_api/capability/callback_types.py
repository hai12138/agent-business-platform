import hashlib
import json
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, JsonValue

from agent_platform_api.authorization.domain import Subject

from .contracts import CapabilityReference, ProviderReference
from .models import ContractModel


class CallbackEvent(ContractModel):
    schema_version: Literal["1"] = "1"
    event_id: UUID
    invocation_id: UUID
    capability: CapabilityReference
    provider: ProviderReference
    environment: Literal["TEST", "PROD"]
    name: str = Field(min_length=1, max_length=160)
    output: dict[str, JsonValue]

    def fingerprint(self) -> str:
        return hashlib.sha256(
            json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()


class CallbackReceipt(ContractModel):
    id: UUID
    invocation_id: UUID
    known_invocation_id: UUID | None
    event_id: UUID | None
    source_id: UUID | None
    fingerprint: str = Field(pattern="^[a-f0-9]{64}$")
    actor: Subject
    trace_id: UUID
    state: Literal["accepted", "quarantined"]
    code: str = Field(min_length=1, max_length=100, pattern="^[a-z0-9_]+$")
    created_at: datetime
