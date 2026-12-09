"""Explicit TEST runtime availability is separate from immutable execution evidence."""

from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability


class AgentRuntimeDeployRequest(Definition):
    expected_configuration_revision: int = Field(ge=1)
    expected_availability_revision: int = Field(ge=0)
    result_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    dataqa_evidence_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)


class AgentRuntimeDisableRequest(Definition):
    expected_availability_revision: int = Field(ge=1)


class AgentRuntimeAvailabilityState(Definition):
    configuration_id: UUID
    configuration_revision: int = Field(ge=1)
    configuration_digest: str = Field(pattern="^[a-f0-9]{64}$")
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    claim_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    claim_hash: str | None = Field(
        default=None, pattern="^[a-f0-9]{64}$", exclude_if=lambda value: value is None
    )
    result_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    result_hash: str | None = Field(
        default=None, pattern="^[a-f0-9]{64}$", exclude_if=lambda value: value is None
    )
    model_evidence_hash: str | None = Field(
        default=None, pattern="^[a-f0-9]{64}$", exclude_if=lambda value: value is None
    )
    dataqa_evidence_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    dataqa_evidence_hash: str | None = Field(
        default=None, pattern="^[a-f0-9]{64}$", exclude_if=lambda value: value is None
    )
    capabilities: tuple[AssembledCapability, ...] = Field(max_length=100)
    # A version that assembles only knowledge has no test evidence to cite; omitted while false.
    knowledge_only: bool = Field(default=False, exclude_if=lambda value: not value)
    environment: Literal["TEST"] = "TEST"
    enabled: bool = True
    revision: int = Field(ge=1)
    actor_id: UUID
    trace_id: UUID
    changed_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def evidence_sources(self) -> Self:
        gateway = (self.claim_id, self.claim_hash, self.result_id, self.result_hash)
        complete = all(item is not None for item in gateway) and self.model_evidence_hash
        if any(item is not None for item in gateway) != bool(complete):
            raise ValueError("agent_availability_evidence_incomplete")
        dataqa = (self.dataqa_evidence_id, self.dataqa_evidence_hash)
        if (dataqa[0] is None) != (dataqa[1] is None):
            raise ValueError("agent_availability_evidence_incomplete")
        if self.knowledge_only and (complete or dataqa[0] is not None or self.capabilities):
            raise ValueError("agent_availability_evidence_incomplete")
        if not complete and dataqa[0] is None and not self.knowledge_only:
            raise ValueError("agent_availability_evidence_required")
        if complete and not self.capabilities:
            raise ValueError("agent_availability_evidence_incomplete")
        return self


class AgentAvailabilityEvent(Definition):
    id: UUID
    configuration_id: UUID
    revision: int = Field(ge=1)
    operation: Literal["runtime.deployed", "runtime.disabled"]
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class AgentAvailabilityRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def find(self, configuration_id: UUID) -> AgentRuntimeAvailabilityState | None: ...
    def save(self, state: AgentRuntimeAvailabilityState, expected: int) -> None: ...
    def history(self, configuration_id: UUID) -> tuple[AgentRuntimeAvailabilityState, ...]: ...
    def events(self, configuration_id: UUID) -> tuple[AgentAvailabilityEvent, ...]: ...
