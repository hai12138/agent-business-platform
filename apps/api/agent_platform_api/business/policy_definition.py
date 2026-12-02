"""Business-owned constraint values; validation is not dependency resolution or a grant."""

from datetime import UTC, datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

from agent_platform_api.business.domain import (
    CapabilityAuthorizationRequirement,
    Definition,
    ResourceReference,
)

# CR-K01-BPP-001's finite set must not grow with unrelated future runtime actions.
POLICY_OPERATIONS = frozenset(
    "start complete submit approve reject return claim release transfer delegate "
    "add_participant withdraw cancel".split()
)
PositiveRevision = Annotated[int, Field(strict=True, ge=1)]


class PolicyReference(ResourceReference):
    version: Annotated[
        str, StringConstraints(strict=True, strip_whitespace=False, pattern=r"^[1-9][0-9]*$")
    ]


class PolicyDefinition(CapabilityAuthorizationRequirement):
    """Reuse constraint validation, never turn a policy reference into an inline declaration.

    Role existence, Business domain, current read/enabled state and exact version eligibility
    still require the authoritative service. These values do not assert any of those facts.
    """

    name: str = Field(min_length=1, max_length=160)
    resource_ids: tuple[UUID, ...] = Field(max_length=200)

    @model_validator(mode="after")
    def policy_constraints(self) -> Self:
        if not self.any_of_roles and not self.any_of_subjects:
            raise ValueError("a policy requires a role or a subject")
        if "workflow_operation" in self.model_fields_set and self.workflow_operation is None:
            raise ValueError("policy_operation_null_forbidden")
        if self.workflow_operation is not None and self.workflow_operation not in POLICY_OPERATIONS:
            raise ValueError("policy_operation_unsupported")
        return self


class PolicyHead(Definition):
    id: UUID
    business_id: UUID
    current_version: PositiveRevision
    enabled: StrictBool
    etag: PositiveRevision


class PolicyVersion(Definition):
    policy_id: UUID
    business_id: UUID
    version: PositiveRevision
    definition: PolicyDefinition
    created_by: UUID
    created_at: AwareDatetime = Field(strict=True)

    @field_validator("created_at")
    @classmethod
    def utc_timestamp(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)
