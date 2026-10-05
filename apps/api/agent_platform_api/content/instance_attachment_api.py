from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from agent_platform_api.authorization.api import get_access
from agent_platform_api.persistence.instance_attachment_repository import (
    PostgresInstanceAttachmentRepository,
)
from agent_platform_api.runtime.service import RuntimeService

from .api import Actor, ContentRoute
from .api import get_service as get_content
from .instance_attachment_service import InstanceAttachmentService
from .instance_attachments import (
    AttachFile,
    AttachmentPage,
    AttachmentReceipt,
    AttachmentRecord,
    RemoveAttachment,
)

router = APIRouter(tags=["instance-attachments"], route_class=ContentRoute)


def get_service(request: Request) -> InstanceAttachmentService:
    get_access(request)
    content = get_content(request)
    instances = getattr(request.app.state, "runtime_service", None)
    if not isinstance(instances, RuntimeService):
        raise HTTPException(503, "instance service is not configured")
    return InstanceAttachmentService(
        PostgresInstanceAttachmentRepository(content.repository.dsn), content, instances
    )


Service = Annotated[InstanceAttachmentService, Depends(get_service)]


@router.get("/v1/business-instances/{instance}/attachments", response_model=AttachmentPage)
def page(
    instance: UUID,
    service: Service,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AttachmentPage:
    return service.page(instance, actor, uuid4(), limit, offset)


@router.post("/v1/business-instances/{instance}/attachments", response_model=AttachmentReceipt)
def attach(instance: UUID, body: AttachFile, service: Service, actor: Actor) -> AttachmentReceipt:
    return service.attach(instance, body, actor, uuid4())


@router.get(
    "/v1/business-instances/{instance}/attachment-receipts/{key}", response_model=AttachmentReceipt
)
def receipt(
    instance: UUID,
    key: UUID,
    operation: Literal["attach", "remove"],
    service: Service,
    actor: Actor,
) -> AttachmentReceipt:
    return service.receipt(instance, operation, key, actor, uuid4())


@router.get(
    "/v1/business-instances/{instance}/attachments/{identity}", response_model=AttachmentRecord
)
def get(instance: UUID, identity: UUID, service: Service, actor: Actor) -> AttachmentRecord:
    return service.get(instance, identity, actor, uuid4())


@router.get("/v1/business-instances/{instance}/attachments/{identity}/content")
def download(instance: UUID, identity: UUID, service: Service, actor: Actor) -> Response:
    return Response(
        service.download(instance, identity, actor, uuid4()),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/v1/business-instances/{instance}/attachments/{identity}/remove",
    response_model=AttachmentReceipt,
)
def remove(
    instance: UUID, identity: UUID, body: RemoveAttachment, service: Service, actor: Actor
) -> AttachmentReceipt:
    return service.remove(instance, identity, body, actor, uuid4())
