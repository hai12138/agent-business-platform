from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, StrictBool, StrictFloat, StrictInt, StrictStr

from agent_platform_api.business.domain import Definition
from agent_platform_api.environment import Environment


class RuntimeConflict(ValueError):
    """A command key or expected revision conflicts with durable runtime facts."""


class RuntimeNotFound(ValueError):
    pass


class RuntimeValidationError(ValueError):
    pass


class WorkflowDeployment(Definition):
    id: UUID
    business_id: UUID
    version_id: UUID
    environment: Environment = "TEST"
    snapshot_hash: str
    artifact_hash: str
    process_key: str
    artifact: str
    engine_deployment_id: str | None = None
    definition_id: str | None = None
    created_at: datetime


FieldValue = StrictStr | StrictInt | StrictFloat | StrictBool | None


class BusinessStart(Definition):
    deployment_id: UUID
    source: Literal["api", "admin_test", "conversation", "event", "schedule"]
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    fields: dict[str, FieldValue] = Field(default_factory=dict, max_length=200)


class BusinessInstance(Definition):
    id: UUID
    business_id: UUID
    version_id: UUID
    deployment_id: UUID
    definition_id: str
    process_instance_id: str | None = None
    applicant_id: UUID
    source: Literal["api", "admin_test", "conversation", "event", "schedule"]
    fields: dict[str, FieldValue]
    business_status_id: UUID
    workflow_state: Literal[
        "starting", "running", "completed", "cancelled", "intervention_required"
    ]
    integration_status: Literal["pending", "succeeded", "failed", "outcome_unknown"]
    revision: int
    created_at: datetime
    updated_at: datetime


class CommandReceipt(Definition):
    id: UUID
    target_id: UUID
    business_id: UUID
    version_id: UUID
    actor_id: UUID
    kind: Literal["deploy", "start", "task", "terminate"]
    key: str
    request_hash: str
    state: Literal["pending", "dispatching", "succeeded", "failed", "outcome_unknown"]
    revision: int
    error_code: str | None = None
    trace_id: UUID
    created_at: datetime
    updated_at: datetime


class RuntimeEvent(Definition):
    id: UUID
    aggregate_id: UUID
    business_id: UUID
    version_id: UUID
    actor_id: UUID | None
    event_type: str
    revision: int
    command_id: UUID | None
    trace_id: UUID
    occurred_at: datetime
    source: Literal["human", "engine", "system"] = "human"
    instance_id: UUID | None = None
    node_id: str | None = None
    outcome: str | None = None
    cause_event_id: UUID | None = None
    engine_occurrence_id: str | None = None
    from_status_id: UUID | None = None
    to_status_id: UUID | None = None
    error_code: str | None = None
