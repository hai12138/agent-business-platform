"""/v1/wechat-clawbot: the current human's own WeChat binding (no admin privilege involved)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.authorization.api import AccessDependency
from agent_platform_api.authorization.domain import SubjectKind

from .domain import ChannelError
from .service import ClawbotService

router = APIRouter(prefix="/v1/wechat-clawbot", tags=["wechat-clawbot"])


class VerifyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^[0-9]{4,8}$")


class AgentBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: UUID | None


def _service(request: Request) -> ClawbotService:
    service = getattr(request.app.state, "wechat_clawbot", None)
    if service is None:
        raise HTTPException(503, {"code": "clawbot_unavailable"})
    return service  # type: ignore[no-any-return]


def _user(access: AccessDependency) -> UUID:
    subject = access.current_subject()
    if subject.kind is not SubjectKind.HUMAN:
        raise HTTPException(403, {"code": "human_required"})
    return subject.id


def _fail(error: ChannelError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code})


@router.post("/login", status_code=201)
def start_login(request: Request, access: AccessDependency) -> dict[str, Any]:
    try:
        return _service(request).start_login(_user(access))
    except ChannelError as error:
        raise _fail(error) from error


@router.get("/login/{attempt_id}")
def poll_login(attempt_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    try:
        return _service(request).poll_login(_user(access), attempt_id)
    except ChannelError as error:
        raise _fail(error) from error


@router.post("/login/{attempt_id}/verify-code")
def verify_code(
    attempt_id: UUID, body: VerifyBody, request: Request, access: AccessDependency
) -> dict[str, Any]:
    try:
        return _service(request).submit_verify_code(_user(access), attempt_id, body.code)
    except ChannelError as error:
        raise _fail(error) from error


@router.get("/binding")
def get_binding(request: Request, access: AccessDependency) -> dict[str, Any]:
    view = _service(request).binding_view(_user(access))
    return view if view is not None else {"state": "none"}


@router.get("/binding/agents")
def selectable_agents(request: Request, access: AccessDependency) -> list[dict[str, str]]:
    return _service(request).selectable_agents(_user(access))


@router.put("/binding/current-agent")
def set_current_agent(
    body: AgentBody, request: Request, access: AccessDependency
) -> dict[str, Any]:
    try:
        return _service(request).set_current_agent(_user(access), body.agent_id)
    except ChannelError as error:
        raise _fail(error) from error


@router.delete("/binding", status_code=204)
def unbind(request: Request, access: AccessDependency) -> None:
    try:
        _service(request).unbind(_user(access))
    except ChannelError as error:
        raise _fail(error) from error
