from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject

from .domain import (
    ApprovalError,
    ModelApprovalItem,
    RevokeModelApproval,
    SaveModelApproval,
)
from .service import ModelApprovalService


class ApprovalRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Any]]:
        return super().get_route_handler()


def get_service(request: Request) -> ModelApprovalService:
    get_access(request)
    service = getattr(request.app.state, "model_approvals", None)
    if not isinstance(service, ModelApprovalService):
        raise HTTPException(503, "model approval service is not configured")
    return service


def get_subject(request: Request) -> Subject:
    return get_access(request).current_subject()


Service = Annotated[ModelApprovalService, Depends(get_service)]
Actor = Annotated[Subject, Depends(get_subject)]

router = APIRouter(prefix="/v1/model-registry/{registry_id}/approval", tags=["model-approvals"])


@router.get("", response_model=ModelApprovalItem)
def get_approval(registry_id: UUID, service: Service, actor: Actor) -> ModelApprovalItem:
    return service.get(registry_id, actor, uuid4())


@router.post("/resolve", response_model=dict)
def resolve_approval(registry_id: UUID, service: Service, actor: Actor) -> dict[str, Any]:
    return {"resolved_addresses": list(service.resolve(registry_id, actor, uuid4()))}


@router.put("", response_model=ModelApprovalItem)
def save_approval(
    registry_id: UUID, body: SaveModelApproval, service: Service, actor: Actor
) -> ModelApprovalItem:
    return service.save(registry_id, body, actor, uuid4())


@router.post("/revoke", response_model=ModelApprovalItem)
def revoke_approval(
    registry_id: UUID, body: RevokeModelApproval, service: Service, actor: Actor
) -> ModelApprovalItem:
    return service.revoke(registry_id, body, actor, uuid4())


async def approval_error(_request: Request, error: Exception) -> JSONResponse:
    code = str(error) if isinstance(error, ApprovalError) else "model_approval_unavailable"
    status = (
        404
        if code == "model_approval_not_found"
        else 409
        if code
        in (
            "model_approval_revision_conflict",
            "model_approval_addresses_changed",
            "model_approval_protocol_unsupported",
            "model_approval_unavailable",
            "model_approval_egress_unavailable",
            "model_approval_invalid",
        )
        else 503
    )
    return JSONResponse(
        status_code=status,
        content={"code": code, "detail": "Model approval operation rejected."},
    )
