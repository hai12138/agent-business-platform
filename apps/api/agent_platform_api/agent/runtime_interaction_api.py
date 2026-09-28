from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from agent_platform_api.authorization.api import get_access

from .api import Actor
from .runtime_interaction import ConversationInteractionService
from .runtime_interaction_domain import ConversationInteraction

router = APIRouter(tags=["conversation runtime interactions"])


def get_service(request: Request) -> ConversationInteractionService:
    get_access(request)
    service = getattr(request.app.state, "conversation_interactions", None)
    if not isinstance(service, ConversationInteractionService):
        raise HTTPException(503, "conversation runtime interactions are not configured")
    return service


Service = Annotated[ConversationInteractionService, Depends(get_service)]


@router.get(
    "/v1/conversations/{conversation_id}/turns/{turn_id}/interaction",
    response_model=ConversationInteraction,
)
def interaction(
    conversation_id: UUID, turn_id: UUID, service: Service, actor: Actor
) -> ConversationInteraction:
    return service.get(conversation_id, turn_id, subject=actor, trace_id=uuid4())
