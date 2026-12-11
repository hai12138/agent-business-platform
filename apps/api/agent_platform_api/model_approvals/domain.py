from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator, model_validator

from agent_platform_api.business.domain import Definition, ResourceReference

ApprovalPurpose = Literal["connection_test", "business_analysis", "agent"]
ApprovalStatus = Literal["none", "active", "expired", "revoked", "stale", "reapproval_required"]
APPROVAL_PURPOSES: tuple[ApprovalPurpose, ...] = (
    "connection_test",
    "business_analysis",
    "agent",
)


class ApprovalError(Exception):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class ModelPricing(Definition):
    """Optional metering prices sent with a model save; absent means 0 (token usage only)."""

    currency: str = Field(pattern=r"^[A-Z]{3}$")
    input_minor_units_per_million: int = Field(ge=0, le=1000000000, strict=True)
    output_minor_units_per_million: int | None = Field(
        default=None, ge=0, le=1000000000, strict=True
    )
    price_reference: ResourceReference | None = None


class SaveModelApproval(Definition):
    expected_revision: int | None = Field(default=None, strict=True, ge=0)
    allowed_addresses: tuple[str, ...] = Field(min_length=1, max_length=16)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    input_minor_units_per_million: int = Field(ge=0, le=1000000000, strict=True)
    output_minor_units_per_million: int | None = Field(
        default=None, ge=0, le=1000000000, strict=True
    )
    price_reference: ResourceReference
    valid_until: AwareDatetime
    purposes: tuple[ApprovalPurpose, ...] = Field(min_length=1, max_length=3)
    reason: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def bounded(self) -> "SaveModelApproval":
        if len(set(self.allowed_addresses)) != len(self.allowed_addresses):
            raise ValueError("model_approval_invalid")
        if "connection_test" not in self.purposes or len(set(self.purposes)) != len(self.purposes):
            raise ValueError("model_approval_invalid")
        if not self.reason.strip():
            raise ValueError("model_approval_invalid")
        version = self.price_reference.version
        if version.lower() in ("latest", "current") or any(mark in version for mark in ("*", "?")):
            raise ValueError("model_approval_invalid")
        return self


class RevokeModelApproval(Definition):
    expected_revision: int = Field(strict=True, ge=1)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("model_approval_invalid")
        return value


class ModelApprovalItem(Definition):
    registry_id: UUID
    registry_revision: int
    revision: int
    status: ApprovalStatus
    protocol: str | None = None
    endpoint: str | None = None
    allowed_addresses: tuple[str, ...] = ()
    resolved_addresses: tuple[str, ...] = ()
    currency: str | None = None
    input_minor_units_per_million: int | None = None
    output_minor_units_per_million: int | None = None
    price_reference: ResourceReference | None = None
    valid_until: datetime | None = None
    purposes: tuple[ApprovalPurpose, ...] = ()
    destination_id: UUID | None = None
    approved_by: UUID | None = None
    approved_at: datetime | None = None
    reason: str | None = None
    revoked: bool = False
    blocked_reason: str | None = None
    blocked_detail: str | None = None
