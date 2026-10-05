from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.authorization.api import get_access
from agent_platform_api.persistence.attachment_repository import PostgresAttachmentRepository

from .api import Actor, ContentRoute
from .api import get_service as get_content
from .attachment_service import AttachmentService
from .attachments import (
    AttachFile,
    AttachmentPage,
    AttachmentReceipt,
    AttachmentRecord,
    RemoveAttachment,
)

router = APIRouter(tags=["conversation-attachments"], route_class=ContentRoute)


def get_service(request: Request) -> AttachmentService:
    get_access(request)
    content = get_content(request)
    conversations = getattr(request.app.state, "conversation_service", None)
    if not isinstance(conversations, ConversationService):
        raise HTTPException(503, "conversation service is not configured")
    return AttachmentService(
        PostgresAttachmentRepository(content.repository.dsn), content, conversations
    )


Service = Annotated[AttachmentService, Depends(get_service)]


@router.get("/v1/conversations/{conversation}/attachments", response_model=AttachmentPage)
def page(
    conversation: UUID,
    service: Service,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AttachmentPage:
    return service.page(conversation, actor, uuid4(), limit, offset)


@router.post("/v1/conversations/{conversation}/attachments", response_model=AttachmentReceipt)
def attach(
    conversation: UUID, body: AttachFile, service: Service, actor: Actor
) -> AttachmentReceipt:
    return service.attach(conversation, body, actor, uuid4())


@router.get(
    "/v1/conversations/{conversation}/attachment-receipts/{key}", response_model=AttachmentReceipt
)
def receipt(
    conversation: UUID,
    key: UUID,
    operation: Literal["attach", "remove"],
    service: Service,
    actor: Actor,
) -> AttachmentReceipt:
    return service.receipt(conversation, operation, key, actor, uuid4())


@router.get(
    "/v1/conversations/{conversation}/attachments/{identity}", response_model=AttachmentRecord
)
def get(conversation: UUID, identity: UUID, service: Service, actor: Actor) -> AttachmentRecord:
    return service.get(conversation, identity, actor, uuid4())


@router.get("/v1/conversations/{conversation}/attachments/{identity}/content")
def download(conversation: UUID, identity: UUID, service: Service, actor: Actor) -> Response:
    return Response(
        service.download(conversation, identity, actor, uuid4()),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/v1/conversations/{conversation}/attachments/{identity}/remove",
    response_model=AttachmentReceipt,
)
def remove(
    conversation: UUID, identity: UUID, body: RemoveAttachment, service: Service, actor: Actor
) -> AttachmentReceipt:
    return service.remove(conversation, identity, body, actor, uuid4())
