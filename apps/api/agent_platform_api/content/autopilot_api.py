"""Automatic knowledge processing routes (CR-KNOWLEDGE-SIMPLIFY-20261207)."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject

from .api import get_subject
from .autopilot import KnowledgeAutopilot

router = APIRouter(prefix="/v1/knowledge-assets/{asset_id}/auto-process", tags=["knowledge"])


def get_autopilot(request: Request) -> KnowledgeAutopilot:
    get_access(request)
    found = getattr(request.app.state, "knowledge_autopilot", None)
    if not isinstance(found, KnowledgeAutopilot):
        raise HTTPException(503, "knowledge auto-process unavailable")
    return found


Autopilot = Annotated[KnowledgeAutopilot, Depends(get_autopilot)]
Actor = Annotated[Subject, Depends(get_subject)]


def _view(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in row.items()}


@router.post("", status_code=202, response_model=None)
def request_processing(asset_id: UUID, autopilot: Autopilot, actor: Actor) -> Any:
    return _view(autopilot.request(asset_id, actor))


@router.post("/stop", response_model=None)
def stop_processing(asset_id: UUID, autopilot: Autopilot, actor: Actor) -> Any:
    return _view(autopilot.stop(asset_id, actor))


@router.get("", response_model=None)
def latest(asset_id: UUID, autopilot: Autopilot, actor: Actor) -> Any:
    autopilot.authorize(asset_id, actor)
    return _view(autopilot.latest(asset_id))
