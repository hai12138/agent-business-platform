"""Internal new-command input; trusted attribution is never a public request DTO."""
import hashlib
import json
from typing import Literal
from uuid import UUID

from pydantic import Field

from .domain import Definition
from .policy_definition import PolicyDefinition, PolicyHead


class PolicyWriteError(RuntimeError):
    """Static policy error code, without retained data or driver diagnostics."""


class PolicyWrite(Definition):
    business_id: UUID
    actor_id: UUID
    authority_version: int = Field(strict=True, ge=0)
    trace_id: UUID
    idempotency_key: UUID
    expected_etag: int = Field(strict=True, ge=0)
    definition: PolicyDefinition

    def digest(self, operation: Literal["create", "revise"], policy_id: UUID | None) -> str:
        bound = {"operation": operation, "business_id": str(self.business_id),
                 "policy_id": str(policy_id) if policy_id is not None else None,
                 "request": self.model_dump(mode="json", exclude_none=True,
                     include={"idempotency_key", "expected_etag", "definition"})}
        return hashlib.sha256(json.dumps(bound, sort_keys=True, separators=(",", ":")).encode(
            "utf-8")).hexdigest()


class PolicyWriteResult(Definition):
    """Provisional when borrowed; never send as an applied receipt before owner commit."""
    command_id: UUID
    head: PolicyHead
