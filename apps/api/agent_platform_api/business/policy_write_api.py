"""Strict policy commands; the original AccessMiddleware owns commit and response release."""
from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.application import Operation
from agent_platform_api.authorization.domain import SubjectKind

from .policy_application import KIND, BusinessPolicyApplication
from .policy_commands import (
    CreatePolicy,
    PolicyOperation,
    PolicyReceipt,
    RevisePolicy,
    SetPolicyState,
)
from .policy_http import policy_write_error
from .policy_write import PolicyWriteError


async def get_commands(request: Request) -> BusinessPolicyApplication:
    access = get_access(request)
    if access.current_subject().kind is not SubjectKind.HUMAN or access.environment != "TEST":
        await run_in_threadpool(access.require, Operation("read", KIND, None))
        raise HTTPException(403)
    service = getattr(request.app.state, "business_policy_application", None)
    if not isinstance(service, BusinessPolicyApplication) or service.access is not access:
        raise HTTPException(503)
    if request.query_params:
        raise HTTPException(422)
    return service


class _HumanCommandRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            await get_commands(request)  # Identity/context BEFORE FastAPI parses JSON or DTOs.
            return await original(request)
        return handler


router = APIRouter(prefix="/v1/businesses/{business_id}/permission-policies",
                   tags=["business-permission-policy"], route_class=_HumanCommandRoute)
Commands = Annotated[BusinessPolicyApplication, Depends(get_commands)]


def _respond(app: BusinessPolicyApplication, business_id: UUID, operation: PolicyOperation,
             body: CreatePolicy | RevisePolicy | SetPolicyState,
             policy_id: UUID | None = None) -> JSONResponse:
    try:
        result = app.command_in_context(business_id, operation, body, policy_id)
        # Still provisional here: AccessMiddleware commits before forwarding this response.
        return JSONResponse(result.receipt.model_dump(mode="json"),
                            status_code=result.success_status)
    except PolicyWriteError as error:
        return policy_write_error(str(error))


@router.post("", response_model=PolicyReceipt, status_code=201)
def create(business_id: UUID, body: CreatePolicy, app: Commands) -> JSONResponse:
    return _respond(app, business_id, "create", body)


@router.post("/{policy_id}/revisions", response_model=PolicyReceipt)
def revise(business_id: UUID, policy_id: UUID, body: RevisePolicy, app: Commands) -> JSONResponse:
    return _respond(app, business_id, "revise", body, policy_id)


@router.post("/{policy_id}/enable", response_model=PolicyReceipt)
def enable(business_id: UUID, policy_id: UUID, body: SetPolicyState, app: Commands) -> JSONResponse:
    return _respond(app, business_id, "enable", body, policy_id)


@router.post("/{policy_id}/disable", response_model=PolicyReceipt)
def disable(business_id: UUID, policy_id: UUID, body: SetPolicyState,
            app: Commands) -> JSONResponse:
    return _respond(app, business_id, "disable", body, policy_id)
