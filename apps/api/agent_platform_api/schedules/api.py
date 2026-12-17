"""/v1/scheduled-tasks: the owner's proposal card (read, confirm, decline)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from agent_platform_api.authorization.api import AccessDependency

from .store import ScheduledTasks, ScheduleError, compute_next, schedule_text
from .tools import local_text

router = APIRouter(prefix="/v1/scheduled-tasks", tags=["agent-scheduled-tasks"])


def _store(request: Request) -> ScheduledTasks:
    store = getattr(request.app.state, "scheduled_tasks", None)
    if store is None:
        raise HTTPException(503, {"code": "scheduled_tasks_unavailable"})
    return store  # type: ignore[no-any-return]


def task_view(row: dict[str, Any]) -> dict[str, Any]:
    upcoming = row["next_run_at"]
    if row["state"] == "proposed":
        now = datetime.now(UTC)
        upcoming = compute_next(row | {"anchor_at": now}, now)
    return {
        "id": str(row["id"]),
        "state": row["state"],
        "title": row["title"],
        "instruction": row["instruction"],
        "schedule": schedule_text(row),
        "next_run": local_text(upcoming),
        "replaces_id": None if row["replaces_id"] is None else str(row["replaces_id"]),
        "end_reason": row["end_reason"],
    }


def _decide(
    request: Request, access: AccessDependency, task_id: UUID, decision: str
) -> dict[str, Any]:
    store, owner = _store(request), access.current_subject().id
    try:
        row = (
            store.confirm(task_id, owner)
            if decision == "confirm"
            else store.decline(task_id, owner)
        )
    except ScheduleError as error:
        raise HTTPException(error.status, {"code": error.code}) from error
    return task_view(row)


@router.get("/{task_id}")
def read_task(task_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    row = _store(request).get(task_id, access.current_subject().id)
    if row is None:
        raise HTTPException(404, {"code": "schedule_not_found"})
    return task_view(row)


@router.post("/{task_id}/confirm")
def confirm_task(task_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    return _decide(request, access, task_id, "confirm")


@router.post("/{task_id}/decline")
def decline_task(task_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    return _decide(request, access, task_id, "decline")
