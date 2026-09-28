"""Human admission/read APIs and an independently authenticated, closed Gateway callback."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.errors import AccessDeniedError

from .action_api import configured_action_execution
from .action_execution_domain import ConversationActionReceipt
from .api import Actor
from .errors import AgentError, PublicationError
from .gateway_authentication import ForwardingAuthenticationError, GatewayForwardVerifier
from .invocation_domain import AgentInvocation, AgentInvocationReceipt, QueryInvocationRequest
from .invocations import AgentInvocationService

router = APIRouter(tags=["agent invocations"])


def get_service(request: Request) -> AgentInvocationService:
    get_access(request)
    return _configured_service(request)


def _configured_service(request: Request) -> AgentInvocationService:
    service = getattr(request.app.state, "agent_invocations", None)
    if not isinstance(service, AgentInvocationService):
        raise HTTPException(503, "agent invocation service is not configured")
    return service


Service = Annotated[AgentInvocationService, Depends(get_service)]


@router.post(
    "/v1/conversations/{conversation_id}/turns/{turn_id}/query-invocations",
    response_model=AgentInvocation,
    status_code=201,
)
def prepare_query(
    conversation_id: UUID,
    turn_id: UUID,
    body: QueryInvocationRequest,
    service: Service,
    actor: Actor,
) -> AgentInvocation:
    return service.prepare_query(conversation_id, turn_id, body, subject=actor, trace_id=uuid4())


@router.get("/v1/agent-invocations/{invocation_id}/receipt", response_model=AgentInvocationReceipt)
def receipt(invocation_id: UUID, service: Service, actor: Actor) -> AgentInvocationReceipt:
    return service.receipt(invocation_id, subject=actor, trace_id=uuid4())


@router.post(
    "/internal/agent-invocations/execute",
    response_model=AgentInvocationReceipt | ConversationActionReceipt,
)
async def execute(request: Request) -> AgentInvocationReceipt | ConversationActionReceipt:
    # This path does not accept a Bearer principal. The callback key proves transport only;
    # the service derives the original Human and all current authority from retained facts.
    verifier = getattr(request.app.state, "gateway_forward_verifier", None)
    if not isinstance(verifier, GatewayForwardVerifier):
        raise HTTPException(503, "gateway forwarding is not configured")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 4096:
            raise HTTPException(413, "gateway forwarding request too large")
    try:
        forward = verifier.verify(bytes(body), request.headers)
    except ForwardingAuthenticationError as error:
        raise HTTPException(401, "gateway forwarding authentication required") from error
    try:
        if forward.mode == "action":
            action = configured_action_execution(request)
            return await run_in_threadpool(action.execute, forward)
        query = _configured_service(request)
        return await run_in_threadpool(query.execute, forward)
    except HTTPException:
        raise
    except AccessDeniedError as error:
        raise HTTPException(403, "gateway invocation denied") from error
    except (AgentError, PublicationError) as error:
        raise HTTPException(409, "gateway invocation rejected") from error
    except Exception as error:
        # Do not expose private persistence/provider diagnostics to this transport endpoint.
        raise HTTPException(503, "gateway invocation unavailable") from error
