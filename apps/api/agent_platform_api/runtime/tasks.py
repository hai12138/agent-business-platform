from collections.abc import Iterable
from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.business.domain import Definition, TaskActionName

from .domain import FieldValue


class TimeLimitStatus(Definition):
    """The configured handling limit with its due time and whether it is exceeded (display only)."""

    amount: int
    unit: Literal["minute", "hour", "day", "week"]
    due_at: datetime
    overdue: bool


class SummaryItem(Definition):
    # the field: model egress filters decide per field id
    id: UUID
    label: str
    value: str


class TaskSummary(Definition):
    """Who applied and the key values, for open tasks in lists (never stored)."""

    applicant_name: str | None = Field(default=None, exclude_if=lambda value: value is None)
    items: tuple[SummaryItem, ...] = ()
    # sent back by a rejection or return; the reason is only in the task interaction
    returned: bool = Field(default=False, exclude_if=lambda value: not value)


def handler_ids(
    state: str,
    candidate_ids: Iterable[UUID],
    participants: Iterable[tuple[UUID, str, UUID | None]],
) -> set[UUID]:
    """Who is expected to act on an open task now: the candidates of an unclaimed one, else its
    active participants and the delegates of delegated ones. `participants` are (user, state,
    delegate). Reminders and the agent's to-do list share this."""
    if state == "unclaimed":
        return set(candidate_ids)
    return {
        person
        for user, participant_state, delegate in participants
        if participant_state in ("active", "delegated")
        for person in ((user,) if participant_state == "active" else (delegate,))
        if person is not None
    }


class TaskParticipant(Definition):
    id: UUID
    user_id: UUID
    placement: Literal["original", "before", "after", "parallel"] = "original"
    state: Literal[
        "active", "waiting", "delegated", "awaiting_confirmation", "completed", "closed"
    ] = "active"
    delegate_id: UUID | None = None
    delegated_outcome: str | None = None
    outcome: str | None = None
    order: int = Field(default=0, ge=0)


class HumanTask(Definition):
    id: UUID
    instance_id: UUID
    engine_task_id: str = Field(min_length=1, max_length=300)
    node_id: str = Field(min_length=1, max_length=160)
    state: Literal[
        "unclaimed", "assigned", "in_progress", "completed", "cancelled", "intervention_required"
    ]
    participants: tuple[TaskParticipant, ...] = ()
    candidate_ids: tuple[UUID, ...] = ()
    pending_command_id: UUID | None = None
    revision: int = Field(ge=1)
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime
    time_limit: TimeLimitStatus | None = Field(default=None, exclude_if=lambda value: value is None)
    summary: TaskSummary | None = Field(default=None, exclude_if=lambda value: value is None)


class TaskObservation(Definition):
    engine_task_id: str
    process_instance_id: str
    definition_id: str
    node_id: str


class TaskActionRequest(Definition):
    action: TaskActionName
    expected_revision: int = Field(ge=1)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    confirmed: Literal[True]
    target_user_id: UUID | None = None
    comment: str = Field(default="", max_length=500)
    fields: dict[str, FieldValue] = Field(default_factory=dict, max_length=200)

    @model_validator(mode="after")
    def explicit_reason_and_target(self) -> Self:
        if "\x00" in self.comment:
            raise ValueError("invalid_comment_encoding")
        if self.action in ("reject", "return") and not self.comment.strip():
            raise ValueError("reason_required")
        if (self.action in ("transfer", "delegate", "add_participant")) != (
            self.target_user_id is not None
        ):
            raise ValueError("action_target_mismatch")
        return self
