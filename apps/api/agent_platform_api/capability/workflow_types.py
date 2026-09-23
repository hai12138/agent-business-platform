from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.runtime.domain import BusinessInstance, FieldValue

from .invocation import Invocation
from .models import ContractModel


class WorkflowCapabilityOccurrence(ContractModel):
    id: UUID
    instance_id: UUID
    invocation_id: UUID
    occurrence_id: str = Field(min_length=1, max_length=200)
    execution_id: str = Field(min_length=1, max_length=200)
    node_id: str = Field(min_length=1, max_length=160)
    state: Literal["waiting", "resuming", "unknown", "resumed"]
    revision: int = Field(ge=1)
    created_at: datetime
    updated_at: datetime

    @property
    def marker(self) -> str:
        return "platform_capability_" + self.id.hex


class CapabilityWorkflowRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, identifier: UUID) -> WorkflowCapabilityOccurrence: ...
    def find(
        self, instance_id: UUID, occurrence_id: str
    ) -> WorkflowCapabilityOccurrence | None: ...
    def list(self, instance_id: UUID) -> tuple[WorkflowCapabilityOccurrence, ...]: ...
    def attach(
        self,
        instance: BusinessInstance,
        invocation: Invocation,
        *,
        occurrence_id: str,
        execution_id: str,
    ) -> WorkflowCapabilityOccurrence: ...
    def claim(
        self, identifier: UUID, *, patch: dict[str, FieldValue]
    ) -> WorkflowCapabilityOccurrence | None: ...
    def advance(
        self, expected: WorkflowCapabilityOccurrence, state: Literal["unknown", "resumed"]
    ) -> WorkflowCapabilityOccurrence: ...
