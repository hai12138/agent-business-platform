from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field

from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.domain import Definition

from .api import Actor
from .conversation import ConversationService
from .conversation_domain import Conversation, ConversationRequest

router = APIRouter(tags=["conversations"])


class ArchiveConversation(Definition):
    expected_revision: int = Field(ge=1)


def get_service(request: Request) -> ConversationService:
    get_access(request)
    service = getattr(request.app.state, "conversation_service", None)
    if not isinstance(service, ConversationService):
        raise HTTPException(503, "conversation service is not configured")
    return service


Service = Annotated[ConversationService, Depends(get_service)]


@router.post("/v1/conversations", response_model=Conversation, status_code=201)
def create(body: ConversationRequest, service: Service, actor: Actor) -> Conversation:
    return service.create(body, subject=actor, trace_id=uuid4())


@router.post("/v1/agent-test-conversations", response_model=Conversation, status_code=201)
def create_test(body: ConversationRequest, service: Service, actor: Actor) -> Conversation:
    return service.create_test(body, subject=actor, trace_id=uuid4())


@router.get("/v1/conversations", response_model=tuple[Conversation, ...])
def list_owned(
    service: Service,
    actor: Actor,
    include_archived: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    agent_id: UUID | None = None,
    mode: Annotated[Literal["runtime", "candidate_test"] | None, Query()] = None,
    order: Annotated[Literal["oldest", "newest"], Query()] = "oldest",
    channel: Annotated[list[Literal["web", "h5", "wechat"]] | None, Query()] = None,
) -> tuple[Conversation, ...]:
    return service.list_owned(
        subject=actor,
        trace_id=uuid4(),
        include_archived=include_archived,
        limit=limit,
        offset=offset,
        agent_id=agent_id,
        mode=mode,
        newest=order == "newest",
        channels=None if channel is None else tuple(channel),
    )


@router.get("/v1/conversations/{identifier}", response_model=Conversation)
def conversation(identifier: UUID, service: Service, actor: Actor) -> Conversation:
    return service.get(identifier, subject=actor, trace_id=uuid4())


@router.get("/v1/conversations/{identifier}/revisions", response_model=tuple[Conversation, ...])
def history(identifier: UUID, service: Service, actor: Actor) -> tuple[Conversation, ...]:
    return service.history(identifier, subject=actor, trace_id=uuid4())


@router.post("/v1/conversations/{identifier}/archive", response_model=Conversation)
def archive(
    identifier: UUID, body: ArchiveConversation, service: Service, actor: Actor
) -> Conversation:
    return service.archive(identifier, body.expected_revision, subject=actor, trace_id=uuid4())
