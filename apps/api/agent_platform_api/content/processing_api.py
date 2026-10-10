"""HTTP control history only; execution and observation are not public commands."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from agent_platform_api.authorization.api import get_access

from .api import Actor, ContentRoute
from .processing_contracts import (
    CancellationReceipt,
    CancelProcessing,
    ProcessingView,
    RegisterProcessing,
)
from .processing_service import ContentProcessingService

router = APIRouter(tags=["content-processing"], route_class=ContentRoute)
BASE = "/v1/knowledge-assets/{asset_id}/ingestions/{intent_id}/processing"


def get_processing(request: Request) -> ContentProcessingService:
    get_access(request)
    service = getattr(request.app.state, "content_processing_service", None)
    if not isinstance(service, ContentProcessingService):
        raise HTTPException(503, "content processing service is not configured")
    return service


Service = Annotated[ContentProcessingService, Depends(get_processing)]


@router.get(BASE, response_model=ProcessingView)
def read(asset_id: UUID, intent_id: UUID, service: Service, actor: Actor) -> ProcessingView:
    return service.view(asset_id, intent_id, actor, uuid4())


@router.post(BASE, response_model=ProcessingView)
def register(
    asset_id: UUID,
    intent_id: UUID,
    body: RegisterProcessing,
    service: Service,
    actor: Actor,
) -> ProcessingView:
    trace = uuid4()
    state = service.register(asset_id, intent_id, actor, trace, body.idempotency_key)
    return service.view(asset_id, intent_id, actor, trace, state)


@router.post(BASE + "/cancel", response_model=ProcessingView)
def cancel(
    asset_id: UUID,
    intent_id: UUID,
    body: CancelProcessing,
    service: Service,
    actor: Actor,
) -> ProcessingView:
    trace = uuid4()
    state = service.cancel(
        asset_id, intent_id, body.expected_revision, actor, trace, body.idempotency_key
    )
    return service.view(asset_id, intent_id, actor, trace, state)


@router.get(BASE + "/command-receipts/{key}", response_model=CancellationReceipt)
def receipt(
    asset_id: UUID,
    intent_id: UUID,
    key: UUID,
    service: Service,
    actor: Actor,
) -> CancellationReceipt:
    return service.cancellation_receipt(asset_id, intent_id, actor, uuid4(), key)


async def processing_error(_request: Request, error: Exception) -> JSONResponse:
    code = str(error)
    if code in ("processing_not_registered", "processing_receipt_not_found", "intent_not_found"):
        status = 404
    elif code in (
        "processing_asset_unavailable",
        "processing_state_source_mismatch",
        "processing_idempotency_conflict",
        "processing_revision_conflict",
        "terminal_state",
    ):
        status = 409
    else:
        code, status = "processing_unavailable", 503
    return JSONResponse(status_code=status, content={"code": code})
