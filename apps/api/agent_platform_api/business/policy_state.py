"""Trusted internal state command; attribution never comes from a public request."""
import hashlib
import json
from typing import Literal
from uuid import UUID

from pydantic import Field, StrictBool, field_validator

from .domain import Definition
from .policy_definition import PositiveRevision


class PolicyStateWrite(Definition):
    business_id: UUID
    actor_id: UUID
    authority_version: int = Field(strict=True, ge=0)
    trace_id: UUID
    idempotency_key: UUID
    expected_etag: PositiveRevision
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def explicit_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("policy_confirmation_required")
        return value

    def digest(self, operation: Literal["enable", "disable"], policy_id: UUID) -> str:
        bound = {"operation": operation, "business_id": str(self.business_id),
                 "policy_id": str(policy_id), "request": self.model_dump(mode="json",
                     include={"idempotency_key", "expected_etag", "confirmed"})}
        return hashlib.sha256(json.dumps(bound, sort_keys=True, separators=(",", ":")).encode(
            "utf-8")).hexdigest()
