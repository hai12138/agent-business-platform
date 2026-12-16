"""Knowledge document deletion routes (CR-KNOWLEDGE-DOCUMENT-DELETE-20261216)."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject

from .api import get_subject
from .document_deletion import DocumentDeletionService

router = APIRouter(prefix="/v1/knowledge-assets/{asset_id}", tags=["knowledge"])


def get_service(request: Request) -> DocumentDeletionService:
    get_access(request)
    found = getattr(request.app.state, "knowledge_document_deletion", None)
    if not isinstance(found, DocumentDeletionService):
        raise HTTPException(503, "knowledge document deletion unavailable")
    return found


Deletion = Annotated[DocumentDeletionService, Depends(get_service)]
Actor = Annotated[Subject, Depends(get_subject)]


@router.get("/document-deletions", response_model=None)
def deletions(asset_id: UUID, service: Deletion, actor: Actor) -> Any:
    return service.states(asset_id, actor, uuid4())


@router.post("/documents/{file_id}/deletion", status_code=202, response_model=None)
def delete_document(asset_id: UUID, file_id: UUID, service: Deletion, actor: Actor) -> Any:
    return service.delete(asset_id, file_id, actor, uuid4())


@router.post("/documents/{file_id}/deletion/retry", response_model=None)
def retry_deletion(asset_id: UUID, file_id: UUID, service: Deletion, actor: Actor) -> Any:
    return service.retry(asset_id, file_id, actor, uuid4())
