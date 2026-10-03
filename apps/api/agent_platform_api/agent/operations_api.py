from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from agent_platform_api.authorization.api import get_access

from .api import Actor
from .operations import ConversationOperationRecovery, ConversationOperations

router = APIRouter(tags=["conversation recovery"])


def get_service(request: Request) -> ConversationOperationRecovery:
    get_access(request)
    service = getattr(request.app.state, "conversation_operations", None)
    if not isinstance(service, ConversationOperationRecovery):
        raise HTTPException(503, "conversation recovery is not configured")
    return service


Service = Annotated[ConversationOperationRecovery, Depends(get_service)]


@router.get(
    "/v1/conversations/{conversation_id}/turns/{turn_id}/operations",
    response_model=ConversationOperations,
)
def operations(
    conversation_id: UUID,
    turn_id: UUID,
    service: Service,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationOperations:
    return service.list(
        conversation_id, turn_id, subject=actor, trace_id=uuid4(), limit=limit, offset=offset
    )
