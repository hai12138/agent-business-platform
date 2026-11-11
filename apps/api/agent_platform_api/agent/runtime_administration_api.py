"""Additive administration transport; never runs workers or accepts caller success evidence."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from agent_platform_api.authorization.api import get_access

from .api import Actor
from .availability_domain import (
    AgentRuntimeAvailabilityState,
    AgentRuntimeDeployRequest,
    AgentRuntimeDisableRequest,
)
from .entry_discovery import AgentEntryDiscovery, AgentRuntimeEntryItem
from .my_work import (
    AgentInstancePage,
    AgentMyWorkPage,
    AgentMyWorkQuery,
    AgentMyWorkService,
    AgentTaskPage,
)
from .routing_evaluation_domain import (
    AgentRoutingEvaluationListItem,
    AgentRoutingEvaluationReadback,
    AgentRoutingEvaluationRequest,
    AgentRoutingEvaluationRun,
)
from .runtime_composition import AgentRuntimeServices
from .runtime_evidence_domain import AgentRuntimeTestClaim, AgentRuntimeTestRequest
from .runtime_test_readback import AgentRuntimeTestReadback, AgentRuntimeTestReadbackService

router = APIRouter(tags=["agent-test-runtime"])


def get_services(request: Request) -> AgentRuntimeServices:
    get_access(request)
    services = getattr(request.app.state, "agent_runtime_services", None)
    if not isinstance(services, AgentRuntimeServices):
        raise HTTPException(503, "agent runtime services are not configured")
    return services


Services = Annotated[AgentRuntimeServices, Depends(get_services)]


@router.get(
    "/v1/agent-runtime-configurations/{configuration_id}/my-work",
    response_model=AgentMyWorkPage,
    tags=["agent-my-work"],
)
def my_work(
    configuration_id: UUID, query: Annotated[AgentMyWorkQuery, Query()],
    services: Services, actor: Actor,
) -> AgentTaskPage | AgentInstancePage:
    queries = services.invocations.queries
    return AgentMyWorkService(services.entry, queries.publications, queries.queries).read(
        configuration_id, query, subject=actor, trace_id=uuid4()
    )


@router.get("/v1/agent-runtime-entries", response_model=tuple[AgentRuntimeEntryItem, ...])
def entries(
    services: Services, actor: Actor, channel: Literal["web", "h5"] = "web",
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[AgentRuntimeEntryItem, ...]:
    return AgentEntryDiscovery(services.entry, services.invocations.queries.publications).list(
        channel, subject=actor, trace_id=uuid4(), limit=limit, offset=offset
    )


@router.post(
    "/v1/agent-runtime-configurations/{identifier}/tests",
    response_model=AgentRuntimeTestClaim,
    status_code=202,
)
def request_test(
    identifier: UUID, body: AgentRuntimeTestRequest, services: Services, actor: Actor
) -> AgentRuntimeTestClaim:
    return services.testing.request(identifier, body, subject=actor, trace_id=uuid4())


@router.get("/v1/agent-runtime-tests/{identifier}", response_model=AgentRuntimeTestReadback)
def read_test(identifier: UUID, services: Services, actor: Actor) -> AgentRuntimeTestReadback:
    return AgentRuntimeTestReadbackService(
        services.testing, services.turns, services.invocations
    ).read(identifier, subject=actor, trace_id=uuid4())


@router.post(
    "/v1/agent-runtime-configurations/{identifier}/routing-evaluations",
    response_model=AgentRoutingEvaluationRun,
    status_code=202,
)
def request_routing_evaluation(
    identifier: UUID, body: AgentRoutingEvaluationRequest, services: Services, actor: Actor
) -> AgentRoutingEvaluationRun:
    return services.routing_evaluations.request(
        identifier, body, subject=actor, trace_id=uuid4()
    )


@router.get(
    "/v1/agent-runtime-configurations/{identifier}/routing-evaluations",
    response_model=tuple[AgentRoutingEvaluationListItem, ...],
)
def list_routing_evaluations(
    identifier: UUID, services: Services, actor: Actor,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[AgentRoutingEvaluationListItem, ...]:
    return services.routing_evaluations.list(
        identifier, subject=actor, trace_id=uuid4(), limit=limit, offset=offset
    )


@router.get(
    "/v1/routing-evaluations/{identifier}", response_model=AgentRoutingEvaluationReadback
)
def read_routing_evaluation(
    identifier: UUID, services: Services, actor: Actor
) -> AgentRoutingEvaluationReadback:
    return services.routing_evaluations.read(identifier, subject=actor, trace_id=uuid4())


@router.get(
    "/v1/agent-runtime-configurations/{identifier}/availability",
    response_model=AgentRuntimeAvailabilityState | None,
)
def availability(
    identifier: UUID, services: Services, actor: Actor
) -> AgentRuntimeAvailabilityState | None:
    return services.availability.read(identifier, subject=actor, trace_id=uuid4())


@router.post(
    "/v1/agent-runtime-configurations/{identifier}/deploy",
    response_model=AgentRuntimeAvailabilityState,
)
def deploy(
    identifier: UUID, body: AgentRuntimeDeployRequest, services: Services, actor: Actor
) -> AgentRuntimeAvailabilityState:
    return services.availability.deploy(identifier, body, subject=actor, trace_id=uuid4())


@router.post(
    "/v1/agent-runtime-configurations/{identifier}/disable",
    response_model=AgentRuntimeAvailabilityState,
)
def disable(
    identifier: UUID, body: AgentRuntimeDisableRequest, services: Services, actor: Actor
) -> AgentRuntimeAvailabilityState:
    return services.availability.disable(identifier, body, subject=actor, trace_id=uuid4())
