"""Display-only handling time limits: due time and overdue flag from the instance's own version.

A task is timed from its creation to its completion (or now while open); a transfer or delegation
keeps the same task, a return creates a new task with its own timing. Nothing notifies or acts."""

from datetime import UTC, datetime, timedelta

from agent_platform_api.business.domain import Blueprint, TimeLimit

from .domain import BusinessInstance
from .tasks import HumanTask, TimeLimitStatus

CLOSED_TASK_STATES = ("completed", "cancelled")
CLOSED_INSTANCE_STATES = ("completed", "cancelled")


def utcnow() -> datetime:
    return datetime.now(UTC)


def status_of(
    limit: TimeLimit | None, started: datetime, ended: datetime | None, now: datetime
) -> TimeLimitStatus | None:
    if limit is None:
        return None
    due = started + timedelta(seconds=limit.seconds)
    return TimeLimitStatus(
        amount=limit.amount, unit=limit.unit, due_at=due, overdue=(ended or now) > due
    )


def task_status(task: HumanTask, blueprint: Blueprint, now: datetime) -> TimeLimitStatus | None:
    runtime = blueprint.runtime_definition
    definition = (
        next((t for t in runtime.human_tasks if t.node_id == task.node_id), None)
        if runtime
        else None
    )
    if definition is None:
        return None
    ended = task.updated_at if task.state in CLOSED_TASK_STATES else None
    return status_of(definition.time_limit, task.created_at, ended, now)


def instance_status(
    instance: BusinessInstance, blueprint: Blueprint, now: datetime
) -> TimeLimitStatus | None:
    runtime = blueprint.runtime_definition
    if runtime is None:
        return None
    ended = instance.updated_at if instance.workflow_state in CLOSED_INSTANCE_STATES else None
    return status_of(runtime.process_time_limit, instance.created_at, ended, now)
