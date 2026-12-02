"""/v1/browser-takeovers: the owner's live view and input for a takeover (owner only)."""

from __future__ import annotations

import base64
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.authorization.api import AccessDependency

from .takeover import MAX_TEXT, VIEWPORT_HEIGHT, VIEWPORT_WIDTH, TakeoverError, Takeovers

router = APIRouter(prefix="/v1/browser-takeovers", tags=["agent-browser"])


class InputBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["click", "drag", "wheel", "text", "key"]
    payload: dict[str, Any] | None = None
    text: str | None = Field(default=None, max_length=MAX_TEXT)


def _store(request: Request) -> Takeovers:
    store = getattr(request.app.state, "browser_takeovers", None)
    if store is None:
        raise HTTPException(503, {"code": "browser_takeover_unavailable"})
    return store  # type: ignore[no-any-return]


def _fail(error: TakeoverError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code})


def takeover_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "state": row["state"],
        "reason": row["reason"],
        "end_reason": row["end_reason"],
        "input_counts": row["input_counts"],
        "viewport": {"width": VIEWPORT_WIDTH, "height": VIEWPORT_HEIGHT},
        "created_at": row["created_at"].isoformat(),
    }


@router.get("/{takeover_id}")
def read_takeover(takeover_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    row = _store(request).get(takeover_id, access.current_subject().id)
    if row is None:
        raise HTTPException(404, {"code": "takeover_not_found"})
    return takeover_view(row)


@router.get("/{takeover_id}/frame")
def read_frame(takeover_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    frame = _store(request).frame(takeover_id, access.current_subject().id)
    if frame is None:
        raise HTTPException(404, {"code": "takeover_frame_unavailable"})
    return {
        "seq": frame["seq"],
        "media_type": frame["media_type"],
        "image_base64": base64.b64encode(frame["image"]).decode("ascii"),
        "width": frame["width"],
        "height": frame["height"],
        "captured_at": frame["captured_at"].isoformat(),
    }


@router.post("/{takeover_id}/input", status_code=202)
def send_input(
    takeover_id: UUID, body: InputBody, request: Request, access: AccessDependency
) -> dict[str, int]:
    try:
        sequence = _store(request).submit(
            takeover_id, access.current_subject().id, body.kind, body.payload, body.text
        )
    except TakeoverError as error:
        raise _fail(error) from error
    return {"sequence": sequence}


@router.post("/{takeover_id}/end")
def end_takeover(takeover_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    store, owner = _store(request), access.current_subject().id
    row = store.get(takeover_id, owner)
    if row is None:
        raise HTTPException(404, {"code": "takeover_not_found"})
    store.end(takeover_id, owner, "user")
    ended = store.get(takeover_id, owner)
    assert ended is not None
    return takeover_view(ended)
