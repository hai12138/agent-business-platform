import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import Field

from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.domain import Definition

from .agent_session_read import AgentSessionReader
from .api import Actor
from .turn import ConversationTurns
from .turn_domain import ConversationMessage, ConversationTurn, MessageRequest
from .turn_stream import TooManyStreams, TurnStreamHub

STREAM_SECONDS = 1800
TICKET_SECONDS = 60
router = APIRouter(prefix="/v1/conversations/{conversation_id}", tags=["conversation turns"])


class CancelTurn(Definition):
    expected_revision: int = Field(ge=1)


def get_service(request: Request) -> ConversationTurns:
    get_access(request)
    service = getattr(request.app.state, "conversation_turns", None)
    if not isinstance(service, ConversationTurns):
        raise HTTPException(503, "conversation turns are not configured")
    return service


Service = Annotated[ConversationTurns, Depends(get_service)]


@router.post("/messages", response_model=ConversationTurn, status_code=201)
def send(
    conversation_id: UUID, body: MessageRequest, service: Service, actor: Actor
) -> ConversationTurn:
    return service.send(conversation_id, body, subject=actor, trace_id=uuid4())


@router.get("/messages", response_model=tuple[ConversationMessage, ...])
def messages(
    conversation_id: UUID,
    service: Service,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[ConversationMessage, ...]:
    return service.messages(
        conversation_id, subject=actor, trace_id=uuid4(), limit=limit, offset=offset
    )


@router.get("/turns/{turn_id}", response_model=ConversationTurn)
def turn(conversation_id: UUID, turn_id: UUID, service: Service, actor: Actor) -> ConversationTurn:
    return service.get(conversation_id, turn_id, subject=actor, trace_id=uuid4())


@router.get("/turns/{turn_id}/session")
def session(conversation_id: UUID, turn_id: UUID, request: Request, actor: Actor) -> dict[str, Any]:
    get_access(request)
    reader = getattr(request.app.state, "agent_session_reader", None)
    if not isinstance(reader, AgentSessionReader):
        raise HTTPException(503, "agent sessions are not configured")
    return reader.view(conversation_id, turn_id, subject=actor, trace_id=uuid4())


@router.post("/turns/{turn_id}/stream-ticket")
def stream_ticket(
    conversation_id: UUID, turn_id: UUID, request: Request, actor: Actor
) -> dict[str, Any]:
    """Issue a single-use, 60 s ticket for the best-effort text preview of one turn.

    Authorization is the session read's own call, run through the access middleware. It is
    checked once, at issue: a revocation while the stream is open is not re-checked for this
    turn's preview, which lasts at most 30 minutes. The persisted session read stays
    authoritative.
    """
    get_access(request)
    reader = getattr(request.app.state, "agent_session_reader", None)
    hub = getattr(request.app.state, "turn_stream_hub", None)
    if not isinstance(reader, AgentSessionReader) or not isinstance(hub, TurnStreamHub):
        raise HTTPException(503, "turn streaming is not configured")
    reader.view(conversation_id, turn_id, subject=actor, trace_id=uuid4())
    return {
        "ticket": hub.tickets.issue(actor.id, conversation_id, turn_id),
        "expires_in": TICKET_SECONDS,
    }


stream_router = APIRouter(prefix="/v1", tags=["conversation turns"])


class StreamTicket(Definition):
    ticket: str = Field(min_length=20, max_length=200)


@stream_router.post("/turn-streams")
async def turn_stream(body: StreamTicket, request: Request) -> StreamingResponse:
    """Stream the preview outside the access context; the ticket is the only credential."""
    hub = getattr(request.app.state, "turn_stream_hub", None)
    turns = getattr(request.app.state, "conversation_turns", None)
    if not isinstance(hub, TurnStreamHub) or not isinstance(turns, ConversationTurns):
        raise HTTPException(503, "turn streaming is not configured")
    grant = hub.tickets.consume(body.ticket)
    if grant is None:
        return StreamingResponse(iter(()), status_code=401, media_type="text/plain")
    try:
        channel = hub.subscribe(grant.turn, grant.subject, asyncio.get_running_loop())
    except TooManyStreams:
        raise HTTPException(429, "too many open streams") from None

    def terminal() -> bool:
        return turns.repository.get(grant.turn).status in ("completed", "failed", "cancelled")

    def frame(event: dict[str, object]) -> str:
        return "data: " + json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n\n"

    async def events() -> AsyncIterator[str]:
        started = checked = beat = time.monotonic()
        try:
            while time.monotonic() - started < STREAM_SECONDS:
                try:
                    event = await asyncio.wait_for(channel.get(), timeout=1.0)
                except TimeoutError:
                    event = None
                now = time.monotonic()
                if event is not None:
                    yield frame(event)
                    if event.get("k") == "turn_end":
                        return
                elif now - beat >= 15:
                    beat = now
                    yield ": heartbeat\n\n"
                if now - checked >= 5:
                    checked = now
                    if await run_in_threadpool(terminal):
                        yield frame({"k": "turn_end"})
                        return
        finally:
            hub.unsubscribe(grant.turn, grant.subject, channel)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/turns/{turn_id}/cancel", response_model=ConversationTurn)
def cancel(
    conversation_id: UUID, turn_id: UUID, body: CancelTurn, service: Service, actor: Actor
) -> ConversationTurn:
    return service.cancel(
        conversation_id, turn_id, body.expected_revision, subject=actor, trace_id=uuid4()
    )
