from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import ValidationError

from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.domain import Business, ResourceKind
from agent_platform_api.business.proposals import Proposal
from agent_platform_api.business.readiness import Readiness
from agent_platform_api.business.resources import Resolution
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.provider_execution.domain import ExecutionError
from agent_platform_api.provider_execution.manual_probe import ManualConnectionProbe
from agent_platform_api.provider_execution.repository import ProviderExecutionRepository

from .application import AnalystApplication
from .domain import (
    AnalystArchiveRequest,
    AnalystBindingRequest,
    AnalystCancellationRequest,
    AnalystConfirmation,
    AnalystConfirmationRequest,
    AnalystConversation,
    AnalystMessage,
    AnalystMessageRequest,
    AnalystRejectionRequest,
    AnalystRevisionRequest,
    AnalystStart,
    StoredAnalystTurn,
)
from .execution_status import (
    AnalystExecutionStatus,
    ExecutionStatusUnavailable,
    execution_status,
)

router = APIRouter(prefix="/v1/analyst-conversations", tags=["business-analyst"])


def get_analyst(request: Request) -> AnalystApplication:
    get_access(request)
    application = getattr(request.app.state, "analyst_application", None)
    if not isinstance(application, AnalystApplication):
        raise HTTPException(503, "analyst application is not configured")
    return application


AnalystDependency = Annotated[AnalystApplication, Depends(get_analyst)]


@router.post("", status_code=201, response_model=AnalystConversation)
def start(body: AnalystStart, app: AnalystDependency) -> AnalystConversation:
    return app.start(body)


@router.get("", response_model=tuple[AnalystConversation, ...])
def discover(
    request: Request, business_id: Annotated[UUID, Query()], app: AnalystDependency
) -> tuple[AnalystConversation, ...]:
    if (
        list(request.query_params.keys()) != ["business_id"]
        or len(request.query_params.getlist("business_id")) != 1
    ):
        raise HTTPException(422, "exactly one business_id is required")
    return app.discover(business_id)


@router.get("/{identifier}", response_model=AnalystConversation)
def get(identifier: UUID, app: AnalystDependency) -> AnalystConversation:
    return app.get(identifier)


@router.post("/{identifier}/archive", response_model=AnalystConversation)
def archive(
    identifier: UUID,
    body: AnalystArchiveRequest,
    app: AnalystDependency,
) -> AnalystConversation:
    return app.archive(identifier, body)


@router.post("/{identifier}/messages", status_code=202, response_model=StoredAnalystTurn)
def send(
    identifier: UUID, body: AnalystMessageRequest, app: AnalystDependency
) -> StoredAnalystTurn:
    return app.send(identifier, body)


@router.get("/{identifier}/messages", response_model=tuple[AnalystMessage, ...])
def messages(identifier: UUID, app: AnalystDependency) -> tuple[AnalystMessage, ...]:
    return app.messages(identifier)


@router.get("/{identifier}/turns/{turn_id}", response_model=StoredAnalystTurn)
def turn(identifier: UUID, turn_id: UUID, app: AnalystDependency) -> StoredAnalystTurn:
    return app.get_turn(identifier, turn_id)


@router.get("/{identifier}/turns/{turn_id}/execution-status", response_model=AnalystExecutionStatus)
def read_execution_status(
    identifier: UUID, turn_id: UUID, request: Request, app: AnalystDependency
) -> AnalystExecutionStatus:
    retained = app.get_turn(identifier, turn_id)
    conversation = app.get(identifier)
    if (
        retained.id != turn_id
        or retained.conversation_id != conversation.id
        or retained.owner_id != conversation.owner_id
        or retained.business_id != conversation.business_id
    ):
        raise HTTPException(409, "analyst_execution_status_not_ready")
    probe = getattr(request.app.state, "manual_connection_probe", None)
    ledger = probe.repository if isinstance(probe, ManualConnectionProbe) else None
    if not isinstance(ledger, ProviderExecutionRepository):
        ledger = None
    try:
        return execution_status(retained, ledger)
    except ExecutionStatusUnavailable:
        raise HTTPException(503, "analyst_execution_status_unavailable") from None
    except (ExecutionError, ValidationError):
        raise HTTPException(409, "analyst_execution_status_not_ready") from None
    except Exception:
        raise HTTPException(503, "analyst_execution_status_unavailable") from None


@router.post("/{identifier}/turns/{turn_id}/cancel", response_model=StoredAnalystTurn)
def cancel(
    identifier: UUID,
    turn_id: UUID,
    body: AnalystCancellationRequest,
    app: AnalystDependency,
) -> StoredAnalystTurn:
    return app.cancel(identifier, turn_id, body)


@router.get("/{identifier}/turns/{turn_id}/proposal", response_model=Proposal)
def proposal(identifier: UUID, turn_id: UUID, app: AnalystDependency) -> Proposal:
    return app.get_proposal(identifier, turn_id)


@router.post("/{identifier}/turns/{turn_id}/confirm", response_model=AnalystConfirmation)
def confirm(
    identifier: UUID,
    turn_id: UUID,
    body: AnalystConfirmationRequest,
    app: AnalystDependency,
) -> AnalystConfirmation:
    return app.confirm(identifier, turn_id, body)


@router.post("/{identifier}/turns/{turn_id}/reject", response_model=Proposal)
def reject(
    identifier: UUID,
    turn_id: UUID,
    body: AnalystRejectionRequest,
    app: AnalystDependency,
) -> Proposal:
    return app.reject(identifier, turn_id, body)


@router.get("/{identifier}/resources/{kind}", response_model=Resolution)
def resources(
    identifier: UUID,
    kind: ResourceKind,
    app: AnalystDependency,
    query: Annotated[str, Query(max_length=160)] = "",
) -> Resolution:
    return app.resources(identifier, kind, query)


@router.get("/{identifier}/readiness", response_model=Readiness)
def readiness(identifier: UUID, app: AnalystDependency) -> Readiness:
    return app.readiness(identifier)


@router.post("/{identifier}/bindings", response_model=Business)
def bind(identifier: UUID, body: AnalystBindingRequest, app: AnalystDependency) -> Business:
    return app.bind(identifier, body)


@router.post("/{identifier}/versions", status_code=201, response_model=BusinessVersion)
def freeze(
    identifier: UUID, body: AnalystRevisionRequest, app: AnalystDependency
) -> BusinessVersion:
    return app.freeze(identifier, body)
