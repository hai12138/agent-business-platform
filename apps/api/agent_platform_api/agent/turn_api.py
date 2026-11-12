from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field

from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.domain import Definition

from .agent_session_read import AgentSessionReader
from .api import Actor
from .turn import ConversationTurns
from .turn_domain import ConversationMessage, ConversationTurn, MessageRequest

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


@router.post("/turns/{turn_id}/cancel", response_model=ConversationTurn)
def cancel(
    conversation_id: UUID, turn_id: UUID, body: CancelTurn, service: Service, actor: Actor
) -> ConversationTurn:
    return service.cancel(
        conversation_id, turn_id, body.expected_revision, subject=actor, trace_id=uuid4()
    )
