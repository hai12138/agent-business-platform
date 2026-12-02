"""/v1/browser-plans: the owner's task plan card (owner only)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from agent_platform_api.authorization.api import AccessDependency

from .grants import GrantError, TaskGrants

router = APIRouter(prefix="/v1/browser-plans", tags=["agent-browser"])


def _store(request: Request) -> TaskGrants:
    store = getattr(request.app.state, "browser_grants", None)
    if store is None:
        raise HTTPException(503, {"code": "browser_plan_unavailable"})
    return store  # type: ignore[no-any-return]


def _stamp(value: Any) -> str | None:
    return None if value is None else str(value.isoformat())


def grant_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "state": row["state"],
        "goal": row["goal"],
        "sites": row["sites"],
        "actions": row["actions"],
        "recipients": row["recipients"],
        "details": row["details"],
        "attachment_ids": row["attachment_ids"],
        "end_reason": row["end_reason"],
        "created_at": _stamp(row["created_at"]),
        "decided_at": _stamp(row["decided_at"]),
        "ended_at": _stamp(row["ended_at"]),
    }


def _decide(
    request: Request, access: AccessDependency, plan_id: UUID, decision: str
) -> dict[str, Any]:
    store, owner = _store(request), access.current_subject().id
    try:
        if decision == "confirm":
            store.confirm(plan_id, owner)
        elif decision == "decline":
            store.decline(plan_id, owner)
        else:
            store.end(plan_id, owner, "user")
    except GrantError as error:
        raise HTTPException(error.status, {"code": error.code}) from error
    row = store.get(plan_id, owner)
    assert row is not None
    return grant_view(row)


@router.get("/{plan_id}")
def read_plan(plan_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    row = _store(request).get(plan_id, access.current_subject().id)
    if row is None:
        raise HTTPException(404, {"code": "plan_not_found"})
    return grant_view(row)


@router.post("/{plan_id}/confirm")
def confirm_plan(plan_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    return _decide(request, access, plan_id, "confirm")


@router.post("/{plan_id}/decline")
def decline_plan(plan_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    return _decide(request, access, plan_id, "decline")


@router.post("/{plan_id}/end")
def end_plan(plan_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    return _decide(request, access, plan_id, "end")
