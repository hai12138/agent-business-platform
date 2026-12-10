"""Visitor routes: no OIDC; signed cookie, CSRF header, per-visitor conversation ownership."""

from __future__ import annotations

import os
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.agent.agent_session_read import AgentSessionReader
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import (
    ConversationMessage,
    ConversationTurn,
    MessageRequest,
)
from agent_platform_api.agent.turn_stream import TurnStreamHub
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.release_governance.service import ReleaseService

from . import scope
from .cookie import COOKIE_NAME, MAX_AGE_SECONDS, VisitorCookies, discover_key_file, read_key_file
from .eligibility import PUBLIC_UNAVAILABLE
from .repository import PostgresVisitorRepository
from .service import LinkUnavailable, NotYourConversation, VisitorService

CSRF_HEADER = "x-abp-visitor"
router = APIRouter(prefix="/v1/visit/{link}", tags=["visitor"])


class OpenConversation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(default="访客咨询", min_length=1, max_length=200)


class VisitorRuntime:
    def __init__(
        self, service: VisitorService, cookies: VisitorCookies, secure: bool = True
    ) -> None:
        self.service, self.cookies, self.secure = service, cookies, secure


def _runtime(request: Request) -> VisitorRuntime:
    runtime = getattr(request.app.state, "visitor_runtime", None)
    if not isinstance(runtime, VisitorRuntime):
        raise HTTPException(503, "visitor access is not configured")
    return runtime


def _address(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def _csrf(request: Request) -> None:
    if request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(403, PUBLIC_UNAVAILABLE)


def _unavailable(error: Exception) -> HTTPException:
    if isinstance(error, NotYourConversation) or (
        isinstance(error, LinkUnavailable) and not error.known
    ):
        return HTTPException(404, "不存在")
    return HTTPException(403, PUBLIC_UNAVAILABLE)


def _visitor(request: Request, runtime: VisitorRuntime) -> UUID:
    visitor = runtime.cookies.read(request.cookies.get(COOKIE_NAME))
    if visitor is None:
        raise HTTPException(404, "不存在")
    return visitor


def _set_cookie(response: Response, runtime: VisitorRuntime, visitor: UUID) -> None:
    response.set_cookie(
        COOKIE_NAME,
        runtime.cookies.issue(visitor),
        max_age=MAX_AGE_SECONDS,
        path="/",
        httponly=True,
        secure=runtime.secure,
        samesite="lax",
    )


@router.get("")
async def describe(link: UUID, request: Request, response: Response) -> dict[str, str]:
    runtime = _runtime(request)
    try:
        info = await run_in_threadpool(runtime.service.describe, link)
        visitor = runtime.cookies.read(request.cookies.get(COOKIE_NAME))
        if visitor is None:
            from uuid import uuid4

            visitor = uuid4()
        await run_in_threadpool(runtime.service.register, link, visitor, _address(request))
    except (LinkUnavailable, NotYourConversation) as error:
        raise _unavailable(error) from None
    _set_cookie(response, runtime, visitor)
    return info


@router.post("/conversations", response_model=Conversation, status_code=201)
async def open_conversation(
    link: UUID, body: OpenConversation, request: Request, response: Response
) -> Conversation:
    _csrf(request)
    runtime = _runtime(request)
    try:
        visitor = _visitor(request, runtime)
        created = await run_in_threadpool(
            runtime.service.open_conversation, link, visitor, _address(request), body.title
        )
    except (LinkUnavailable, NotYourConversation) as error:
        raise _unavailable(error) from None
    return created


async def _guarded(request: Request, call: Any, *arguments: Any) -> Any:
    runtime = _runtime(request)
    try:
        visitor = _visitor(request, runtime)
        return await run_in_threadpool(call(runtime.service), arguments[0], visitor, *arguments[1:])
    except (LinkUnavailable, NotYourConversation) as error:
        raise _unavailable(error) from None


@router.get("/conversations/{conversation_id}", response_model=Conversation)
async def conversation(link: UUID, conversation_id: UUID, request: Request) -> Conversation:
    result: Conversation = await _guarded(request, lambda s: s.conversation, link, conversation_id)
    return result


@router.post(
    "/conversations/{conversation_id}/turns", response_model=ConversationTurn, status_code=201
)
async def send(
    link: UUID, conversation_id: UUID, body: MessageRequest, request: Request
) -> ConversationTurn:
    _csrf(request)
    result: ConversationTurn = await _guarded(
        request, lambda s: s.send, link, conversation_id, body
    )
    return result


@router.get(
    "/conversations/{conversation_id}/messages", response_model=tuple[ConversationMessage, ...]
)
async def messages(
    link: UUID,
    conversation_id: UUID,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[ConversationMessage, ...]:
    result: tuple[ConversationMessage, ...] = await _guarded(
        request, lambda s: s.messages, link, conversation_id, limit, offset
    )
    return result


@router.get("/conversations/{conversation_id}/turns/{turn_id}", response_model=ConversationTurn)
async def turn(
    link: UUID, conversation_id: UUID, turn_id: UUID, request: Request
) -> ConversationTurn:
    result: ConversationTurn = await _guarded(
        request, lambda s: s.turn, link, conversation_id, turn_id
    )
    return result


@router.get("/conversations/{conversation_id}/turns/{turn_id}/session")
async def session(
    link: UUID, conversation_id: UUID, turn_id: UUID, request: Request
) -> dict[str, Any]:
    reader = getattr(request.app.state, "agent_session_reader", None)
    if not isinstance(reader, AgentSessionReader):
        raise HTTPException(503, "agent sessions are not configured")
    result: dict[str, Any] = await _guarded(
        request,
        lambda s: lambda *a: s.session(*a, reader),
        link,
        conversation_id,
        turn_id,
    )
    return result


@router.post("/conversations/{conversation_id}/turns/{turn_id}/stream-ticket")
async def stream_ticket(
    link: UUID, conversation_id: UUID, turn_id: UUID, request: Request
) -> dict[str, Any]:
    _csrf(request)
    reader = getattr(request.app.state, "agent_session_reader", None)
    hub = getattr(request.app.state, "turn_stream_hub", None)
    if not isinstance(reader, AgentSessionReader) or not isinstance(hub, TurnStreamHub):
        raise HTTPException(503, "turn streaming is not configured")
    ticket: str = await _guarded(
        request,
        lambda s: lambda *a: s.stream_ticket(*a, reader, hub),
        link,
        conversation_id,
        turn_id,
    )
    return {"ticket": ticket, "expires_in": 60}


def install_visitor_access(application: FastAPI, dsn: str) -> None:
    """Composition after the release center: routes, cookie key and the entry's visitor policy."""
    access = getattr(application.state, "access_application", None)
    releases = getattr(application.state, "release_service", None)
    conversations = getattr(application.state, "conversation_service", None)
    turns = getattr(application.state, "conversation_turns", None)
    key_path = discover_key_file()
    if (
        key_path is None
        or not isinstance(access, AccessApplication)
        or not isinstance(releases, ReleaseService)
        or not isinstance(conversations, ConversationService)
        or not isinstance(turns, ConversationTurns)
    ):
        return  # visitor access stays off without its key file or the conversation graph
    key = read_key_file(key_path)
    service = VisitorService(
        access,
        releases,
        conversations,
        turns,
        PostgresVisitorRepository(dsn),
        PostgresContentRepository(dsn),
        key,
    )
    scope.TURN_SCOPE = service.turn_scope
    content_service = getattr(application.state, "content_service", None)
    if content_service is not None:
        content_service.visitor_rule = True
    conversations.entry.visitor_policy = service.policy
    conversations.entry.administration.visitor_policy = service.policy
    releases.visitor_policy = service.policy
    # Plain-HTTP installations (--http) cannot send a Secure cookie back.
    secure = not os.environ.get("PLATFORM_PUBLIC_BASE_URL", "https://").startswith("http://")
    application.state.visitor_runtime = VisitorRuntime(service, VisitorCookies(key), secure)
    application.include_router(router)
