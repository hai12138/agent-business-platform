"""Owner-scoped Human offers/confirmation; no client execution result or actor claims."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from agent_platform_api.authorization.api import get_access

from .action_confirmation_domain import (
    ActionConfirmationRequest,
    ActionOffer,
    ActionPreparation,
    ConfirmedActionInvocation,
    OfferContext,
)
from .action_confirmations import ConversationActions
from .action_execution import ConversationActionExecution
from .action_execution_domain import ConversationActionReceipt
from .api import Actor

router = APIRouter(tags=["conversation actions"])


def get_confirmations(request: Request) -> ConversationActions:
    get_access(request)
    service = getattr(request.app.state, "conversation_actions", None)
    if not isinstance(service, ConversationActions):
        raise HTTPException(503, "conversation actions are not configured")
    return service


def configured_action_execution(request: Request) -> ConversationActionExecution:
    service = getattr(request.app.state, "conversation_action_execution", None)
    if not isinstance(service, ConversationActionExecution):
        raise HTTPException(503, "conversation action execution is not configured")
    return service


def get_execution(request: Request) -> ConversationActionExecution:
    get_access(request)
    return configured_action_execution(request)


Confirmations = Annotated[ConversationActions, Depends(get_confirmations)]
Execution = Annotated[ConversationActionExecution, Depends(get_execution)]


@router.post(
    "/v1/conversations/{conversation_id}/turns/{turn_id}/action-offers",
    response_model=ActionOffer,
    status_code=201,
)
def offer(
    conversation_id: UUID,
    turn_id: UUID,
    body: ActionPreparation,
    service: Confirmations,
    actor: Actor,
) -> ActionOffer:
    return service.prepare(conversation_id, turn_id, body, subject=actor, trace_id=uuid4())


@router.get("/v1/conversation-action-offers/{offer_id}", response_model=ActionOffer)
def read_offer(offer_id: UUID, service: Confirmations, actor: Actor) -> ActionOffer:
    return service.read_offer(offer_id, subject=actor, trace_id=uuid4())


@router.get("/v1/conversation-action-offers/{offer_id}/display")
def offer_display(
    offer_id: UUID, service: Confirmations, actor: Actor
) -> dict[str, dict[str, str | None]]:
    return service.offer_display(offer_id, subject=actor, trace_id=uuid4())


@router.get("/v1/conversation-action-offers/{offer_id}/context", response_model=OfferContext)
def offer_context(offer_id: UUID, service: Confirmations, actor: Actor) -> OfferContext:
    return service.offer_context(offer_id, subject=actor, trace_id=uuid4())


@router.post(
    "/v1/conversation-action-offers/{offer_id}/confirm",
    response_model=ConfirmedActionInvocation,
    status_code=201,
)
def confirm(
    offer_id: UUID, body: ActionConfirmationRequest, service: Confirmations, actor: Actor
) -> ConfirmedActionInvocation:
    return service.confirm(offer_id, body, subject=actor, trace_id=uuid4())


@router.get(
    "/v1/conversation-action-invocations/{invocation_id}/receipt",
    response_model=ConversationActionReceipt,
)
def receipt(invocation_id: UUID, service: Execution, actor: Actor) -> ConversationActionReceipt:
    return service.receipt(invocation_id, subject=actor, trace_id=uuid4())
