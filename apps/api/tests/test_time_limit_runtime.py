from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from test_node_notification_blueprint import base_dump

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.runtime.domain import BusinessInstance
from agent_platform_api.runtime.tasks import HumanTask
from agent_platform_api.runtime.time_limits import instance_status, task_status

T0 = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)


def blueprint(
    task_limit: dict[str, Any] | None = None, process_limit: dict[str, Any] | None = None
) -> Blueprint:
    dump = base_dump()
    if task_limit:
        dump["runtime_definition"]["human_tasks"][0]["time_limit"] = task_limit
    if process_limit:
        dump["runtime_definition"]["process_time_limit"] = process_limit
    return Blueprint.model_validate(dump)


def task(blue: Blueprint, state: str, created: datetime, updated: datetime) -> HumanTask:
    node = blue.runtime_definition.human_tasks[0].node_id  # type: ignore[union-attr]
    return HumanTask(
        id=uuid4(),
        instance_id=uuid4(),
        engine_task_id="e",
        node_id=node,
        state=state,  # type: ignore[arg-type]
        revision=1,
        created_at=created,
        updated_at=updated,
    )


def instance(state: str, created: datetime, updated: datetime) -> BusinessInstance:
    return BusinessInstance(
        id=uuid4(),
        business_id=uuid4(),
        version_id=uuid4(),
        deployment_id=uuid4(),
        definition_id="d",
        applicant_id=uuid4(),
        source="api",
        fields={},
        business_status_id=uuid4(),
        workflow_state=state,  # type: ignore[arg-type]
        integration_status="pending",
        revision=1,
        created_at=created,
        updated_at=updated,
    )


LIMIT = {"amount": 2, "unit": "hour"}


def test_no_limit_gives_no_status() -> None:
    blue = blueprint()
    assert task_status(task(blue, "assigned", T0, T0), blue, T0 + timedelta(days=9)) is None
    assert instance_status(instance("running", T0, T0), blue, T0 + timedelta(days=9)) is None


def test_open_task_within_and_past_the_limit() -> None:
    blue = blueprint(LIMIT)
    open_task = task(blue, "assigned", T0, T0)
    within = task_status(open_task, blue, T0 + timedelta(hours=1, minutes=59))
    assert within is not None and not within.overdue
    assert within.due_at == T0 + timedelta(hours=2) and (within.amount, within.unit) == (2, "hour")
    late = task_status(open_task, blue, T0 + timedelta(hours=2, seconds=1))
    assert late is not None and late.overdue


def test_completed_task_is_judged_by_its_completion_not_by_now() -> None:
    blue = blueprint(LIMIT)
    now = T0 + timedelta(days=30)
    on_time = task(blue, "completed", T0, T0 + timedelta(hours=1))
    late = task(blue, "completed", T0, T0 + timedelta(hours=3))
    assert task_status(on_time, blue, now).overdue is False  # type: ignore[union-attr]
    assert task_status(late, blue, now).overdue is True  # type: ignore[union-attr]


def test_transfer_keeps_the_task_timing_and_a_return_starts_a_new_one() -> None:
    blue = blueprint(LIMIT)
    now = T0 + timedelta(hours=3)
    transferred = task(
        blue, "assigned", T0, T0 + timedelta(hours=2, minutes=30)
    )  # same task, updated
    assert task_status(transferred, blue, now).due_at == T0 + timedelta(hours=2)  # type: ignore[union-attr]
    returned = task(blue, "assigned", T0 + timedelta(hours=2, minutes=30), now)  # new task
    fresh = task_status(returned, blue, now)
    assert fresh is not None and fresh.due_at == T0 + timedelta(hours=4.5) and not fresh.overdue


def test_process_limit_counts_from_start_until_completion() -> None:
    blue = blueprint(process_limit={"amount": 1, "unit": "day"})
    now = T0 + timedelta(days=5)
    open_instance = instance("running", T0, T0)
    assert instance_status(open_instance, blue, T0 + timedelta(hours=23)).overdue is False  # type: ignore[union-attr]
    assert instance_status(open_instance, blue, now).overdue is True  # type: ignore[union-attr]
    done_on_time = instance("completed", T0, T0 + timedelta(hours=5))
    assert instance_status(done_on_time, blue, now).overdue is False  # type: ignore[union-attr]
    done_late = instance("completed", T0, T0 + timedelta(days=2))
    assert instance_status(done_late, blue, now).overdue is True  # type: ignore[union-attr]
