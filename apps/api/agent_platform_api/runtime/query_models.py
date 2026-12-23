from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition, FieldValidation, TaskActionName

from .diagnostics import RuntimeDiagnostic
from .domain import BusinessInstance, FieldValue, RuntimeEvent
from .failures import RuntimeFailure
from .tasks import HumanTask, SummaryItem, TimeLimitStatus


class TaskPage(Definition):
    items: tuple[HumanTask, ...]
    next_cursor: UUID | None = None


class RuntimeSummary(Definition):
    id: UUID
    business_id: UUID
    version_id: UUID
    deployment_id: UUID
    business_name: str
    business_status_id: UUID
    business_status_label: str
    workflow_state: Literal[
        "starting", "running", "completed", "cancelled", "intervention_required"
    ]
    integration_status: Literal["pending", "succeeded", "failed", "outcome_unknown"]
    applicant_id: UUID
    # Absent when unknown: summaries recorded before these fields existed are hash-pinned in
    # query receipts, so an explicit null would change their serialization.
    applicant_name: str | None = Field(default=None, exclude_if=lambda value: value is None)
    current_node_name: str | None = Field(default=None, exclude_if=lambda value: value is None)
    revision: int
    created_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)
    updated_at: datetime
    time_limit: TimeLimitStatus | None = Field(default=None, exclude_if=lambda value: value is None)
    summary_items: tuple[SummaryItem, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @classmethod
    def from_instance(
        cls, instance: BusinessInstance, *, name: str, status_label: str
    ) -> "RuntimeSummary":
        return cls(
            **instance.model_dump(include=set(cls.model_fields)),
            business_name=name,
            business_status_label=status_label,
        )


class RuntimeField(Definition):
    id: UUID
    label: str
    section: str
    field_type: Literal[
        "text", "integer", "decimal", "boolean", "date", "datetime", "choice", "file"
    ]
    required: bool
    readonly: bool
    validation: FieldValidation
    value: FieldValue = None


class RuntimeAction(Definition):
    action: TaskActionName
    enabled: bool
    confirmation: Literal[True] = True
    requires_reason: bool = False
    requires_input: bool = False
    eligible_target_ids: tuple[UUID, ...] = ()
    failure: RuntimeFailure | None = None


class ReturnItem(Definition):
    handler_name: str | None = None
    comment: str
    at: datetime


class ReturnInfo(Definition):
    """Why this task is back: the step that rejected or returned the work."""

    node_id: str
    node_name: str
    action: str
    outcome: str | None = None
    items: tuple[ReturnItem, ...]


class TaskInteraction(Definition):
    task: HumanTask
    summary: RuntimeSummary
    node_name: str
    fields: tuple[RuntimeField, ...]
    actions: tuple[RuntimeAction, ...]
    returned: ReturnInfo | None = Field(default=None, exclude_if=lambda value: value is None)


class InstancePage(Definition):
    items: tuple[RuntimeSummary, ...]
    next_cursor: UUID | None = None


class RuntimeNode(Definition):
    id: str
    name: str
    kind: str


class InstanceDetail(Definition):
    summary: RuntimeSummary
    fields: tuple[RuntimeField, ...]
    workflow_nodes: tuple[RuntimeNode, ...]
    tasks: tuple[HumanTask, ...]
    next_task_cursor: UUID | None = None


class RuntimeTimelineEvent(RuntimeEvent):
    """An event as read on the timeline; the handler's comment is joined, never stored on events."""

    comment: str | None = Field(default=None, exclude_if=lambda value: value is None)


class RuntimeTimeline(Definition):
    instance_id: UUID
    events: tuple[RuntimeTimelineEvent, ...]
    diagnostics: tuple[RuntimeDiagnostic, ...]


class DeploymentOption(Definition):
    id: UUID
    business_id: UUID
    version_id: UUID
    business_name: str
    environment: Literal["TEST"] = "TEST"
    ready: bool


class DeploymentPage(Definition):
    items: tuple[DeploymentOption, ...]
    next_cursor: UUID | None = None


class StartInteraction(Definition):
    deployment: DeploymentOption
    fields: tuple[RuntimeField, ...]
    sources: tuple[Literal["api", "admin_test"], ...] = ("api", "admin_test")
    confirmation: Literal[True] = True
