"""Screenshot read of one browser step: only the owner of the conversation sees it."""

from __future__ import annotations

import base64
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from agent_platform_api.authorization.api import AccessDependency

router = APIRouter(prefix="/v1/browser-steps", tags=["agent-browser"])


@router.get("/{step_id}/screenshot")
def screenshot(step_id: UUID, request: Request, access: AccessDependency) -> dict[str, str]:
    ledger = getattr(request.app.state, "browser_ledger", None)
    if ledger is None:
        raise HTTPException(404, "browser_unavailable")
    png = ledger.screenshot(step_id, access.current_subject().id)
    if png is None:
        raise HTTPException(404, "screenshot_not_found")
    return {"png_base64": base64.b64encode(png).decode("ascii")}
