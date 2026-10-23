"""Read-only management router. Composition is explicit; no writes or automatic activation."""
import re
from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.application import Operation
from agent_platform_api.authorization.domain import SubjectKind

from .domain import Definition
from .policy_application import KIND
from .policy_commands import PolicyReceipt
from .policy_http import policy_error
from .policy_pages import ImpactPage, Page, PolicyDetail, PolicyPage, VersionPage, Window
from .policy_reads import BusinessPolicyReads
from .policy_repository import PolicyReadUnavailable
from .policy_write import PolicyWriteError

router = APIRouter(prefix="/v1/businesses/{business_id}/permission-policies",
                   tags=["business-permission-policy"])


async def get_reads(request: Request) -> BusinessPolicyReads:
    access = get_access(request)
    if access.current_subject().kind is not SubjectKind.HUMAN or access.environment != "TEST":
        await run_in_threadpool(access.require, Operation("read", KIND, None))
        raise HTTPException(403)
    service = getattr(request.app.state, "business_policy_reads", None)
    if not isinstance(service, BusinessPolicyReads) or service.access is not access:
        raise HTTPException(503)
    if await request.body():
        raise HTTPException(422)
    return service


Reads = Annotated[BusinessPolicyReads, Depends(get_reads)]


def _number(value: str) -> int:
    if re.fullmatch(r"[0-9]+", value) is None:
        raise ValueError("invalid_integer")
    return int(value)


def _params(request: Request, allowed: set[str]) -> tuple[Window, str]:
    pairs = request.query_params.multi_items()
    if any(k not in allowed for k, _ in pairs) or len(pairs) != len(dict(pairs)):
        raise HTTPException(422)
    values = dict(pairs)
    try:
        window = Window(limit=_number(values.get("limit", "20")),
                        offset=_number(values.get("offset", "0")))
        query = values.get("query", "").strip()
        if len(query) > 160:
            raise ValueError("invalid_query")
        return window, query
    except ValueError:
        raise HTTPException(422) from None


def _respond(read: Callable[[], Definition]) -> JSONResponse:
    try:
        value = read()
        payload = value.model_dump(mode="json", exclude_none=True)
        if isinstance(value, Page):
            payload["next_offset"] = value.next_offset
        return JSONResponse(payload)
    except PolicyReadUnavailable:
        return policy_error(503)
    except PolicyWriteError as error:
        return policy_error({"policy_not_found": 404, "policy_request_invalid": 422}.get(
            str(error), 503))


@router.get("", response_model=PolicyPage)
def list_policies(business_id: UUID, request: Request, app: Reads) -> JSONResponse:
    window, query = _params(request, {"query", "limit", "offset"})
    return _respond(lambda: app.list(business_id, window, query))


@router.get("/commands/{idempotency_key}", response_model=PolicyReceipt)
def receipt(business_id: UUID, idempotency_key: UUID, request: Request, app: Reads) -> JSONResponse:
    _params(request, set())
    return _respond(lambda: app.receipt(business_id, idempotency_key))


@router.get("/{policy_id}", response_model=PolicyDetail)
def detail(business_id: UUID, policy_id: UUID, request: Request, app: Reads) -> JSONResponse:
    _params(request, set())
    return _respond(lambda: app.detail(business_id, policy_id))


@router.get("/{policy_id}/versions", response_model=VersionPage)
def versions(business_id: UUID, policy_id: UUID, request: Request, app: Reads) -> JSONResponse:
    window, _ = _params(request, {"limit", "offset"})
    return _respond(lambda: app.versions(business_id, policy_id, window))


@router.get("/{policy_id}/versions/{version}", response_model=PolicyDetail)
def exact(business_id: UUID, policy_id: UUID, version: str, request: Request,
          app: Reads) -> JSONResponse:
    _params(request, set())
    try:
        number = _number(version)
        if number < 1:
            raise ValueError("invalid_version")
    except ValueError:
        raise HTTPException(422) from None
    return _respond(lambda: app.detail(business_id, policy_id, number))


@router.get("/{policy_id}/impact", response_model=ImpactPage)
def impact(business_id: UUID, policy_id: UUID, request: Request, app: Reads) -> JSONResponse:
    window, _ = _params(request, {"limit", "offset"})
    return _respond(lambda: app.impact(business_id, policy_id, window))
