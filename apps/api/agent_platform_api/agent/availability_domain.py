"""Explicit TEST runtime availability is separate from immutable execution evidence."""

from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability


class AgentRuntimeDeployRequest(Definition):
    expected_configuration_revision: int = Field(ge=1)
    expected_availability_revision: int = Field(ge=0)
    result_id: UUID


class AgentRuntimeDisableRequest(Definition):
    expected_availability_revision: int = Field(ge=1)


class AgentRuntimeAvailabilityState(Definition):
    configuration_id: UUID
    configuration_revision: int = Field(ge=1)
    configuration_digest: str = Field(pattern="^[a-f0-9]{64}$")
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    claim_id: UUID
    claim_hash: str = Field(pattern="^[a-f0-9]{64}$")
    result_id: UUID
    result_hash: str = Field(pattern="^[a-f0-9]{64}$")
    model_evidence_hash: str = Field(pattern="^[a-f0-9]{64}$")
    capabilities: tuple[AssembledCapability, ...] = Field(min_length=1, max_length=100)
    environment: Literal["TEST"] = "TEST"
    enabled: bool = True
    revision: int = Field(ge=1)
    actor_id: UUID
    trace_id: UUID
    changed_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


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
