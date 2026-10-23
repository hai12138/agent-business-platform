"""Approved closed management values; no client identity or authority fields."""
from datetime import UTC, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool, field_validator, model_validator

from .domain import Definition
from .policy_definition import PolicyDefinition, PositiveRevision

PolicyOperation = Literal["create", "revise", "enable", "disable"]


class CreatePolicy(Definition):
    expected_etag: int = Field(strict=True, ge=0, le=0)
    idempotency_key: UUID
    definition: PolicyDefinition


class RevisePolicy(CreatePolicy):
    expected_etag: PositiveRevision


class SetPolicyState(Definition):
    expected_etag: PositiveRevision
    idempotency_key: UUID
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("policy_confirmation_required")
        return value


class PolicyReceipt(Definition):
    idempotency_key: UUID
    business_id: UUID
    policy_id: UUID
    operation: PolicyOperation
    definition_version: PositiveRevision
    head_etag: PositiveRevision
    enabled: StrictBool
    actor_id: UUID
    applied_at: AwareDatetime = Field(strict=True)

    @field_validator("applied_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class StoredPolicyReceipt(Definition):
    """Private request binding/status; never serialize this as the public receipt."""
    command_id: UUID
    request_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    expected_etag: int = Field(strict=True, ge=0)
    success_status: int = Field(strict=True, ge=200, le=201)
    receipt: PolicyReceipt

    @model_validator(mode="after")
    def consistent(self) -> Self:
        r = self.receipt
        if (r.head_etag != self.expected_etag + 1
            or self.success_status != (201 if r.operation == "create" else 200)
            or (r.operation == "create") != (self.expected_etag == 0)
            or (r.operation == "create" and (r.definition_version != 1 or r.enabled))
            or (r.operation == "revise" and r.definition_version <= 1)
            or (r.operation == "enable" and not r.enabled)
            or (r.operation == "disable" and r.enabled)):
            raise ValueError("policy_receipt_inconsistent")
        return self
