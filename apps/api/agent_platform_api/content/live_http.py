"""Explicit asynchronous D1 routes. Default composition cannot execute live knowledge."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from agent_platform_api.authorization.api import get_access

from .api import Actor, ContentRoute, Service
from .domain import ContentError
from .live_commands import LiveCommandService
from .live_contracts import LiveCapabilities, LiveCommandBody, LiveCommandReceipt

router = APIRouter(tags=["content-live-test"], route_class=ContentRoute)
BASE = "/v1/knowledge-assets/{asset_id}"


def get_live(request: Request) -> LiveCommandService:
    get_access(request)
    service = getattr(request.app.state, "content_live_service", None)
    if not isinstance(service, LiveCommandService):
        raise HTTPException(503, "live knowledge unavailable")
    return service


LiveService = Annotated[LiveCommandService, Depends(get_live)]


@router.get(BASE + "/live-capabilities", response_model=LiveCapabilities)
def capabilities(
    asset_id: UUID, request: Request, content: Service, actor: Actor
) -> LiveCapabilities:
    service = getattr(request.app.state, "content_live_service", None)
    if isinstance(service, LiveCommandService):
        return service.capabilities(asset_id, actor, uuid4())
    current = content.asset(asset_id, actor, uuid4())
    if current.environment != "TEST" or current.disabled:
        raise ContentError("live_knowledge_test_only")
    return LiveCapabilities(
        asset_id=asset_id,
        generation_id=None,
        source_revision=current.revision,
        processing_state=None,
        retrieve_allowed=False,
        publish_allowed=False,
        blockers=("live_unconfigured",),
        current_publication=None,
    )


@router.post(BASE + "/live-commands", response_model=LiveCommandReceipt, status_code=202)
def command(
    asset_id: UUID, body: LiveCommandBody, service: LiveService, actor: Actor
) -> LiveCommandReceipt:
    result = service.accept(asset_id, body, actor, uuid4())
    if result.status == "accepted":
        service.launch(result.id)
    return result


@router.get(BASE + "/live-command-receipts/{key}", response_model=LiveCommandReceipt)
def receipt(asset_id: UUID, key: UUID, service: LiveService, actor: Actor) -> LiveCommandReceipt:
    return service.receipt(asset_id, key, actor, uuid4())


# Versioned additive protocol; the default application still has no live issuer.
from .live_v2_http import router as live_v2_router  # noqa: E402

router.include_router(live_v2_router)
