from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field

from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.domain import Definition

from .api import Actor
from .entry import AgentRuntimeAdministration
from .entry_domain import AgentEntryPolicy, AgentRuntimeConfiguration

router = APIRouter(tags=["agent-test-runtime"])


class ConfigureAgentRuntime(Definition):
    expected_revision: int = Field(ge=0)
    policy: AgentEntryPolicy


def get_service(request: Request) -> AgentRuntimeAdministration:
    get_access(request)
    service = getattr(request.app.state, "agent_runtime_administration", None)
    if not isinstance(service, AgentRuntimeAdministration):
        raise HTTPException(503, "agent runtime administration is not configured")
    return service


Service = Annotated[AgentRuntimeAdministration, Depends(get_service)]


@router.get(
    "/v1/agents/{agent_id}/versions/{version_id}/runtime-configuration",
    response_model=AgentRuntimeConfiguration | None,
)
def version_configuration(
    agent_id: UUID, version_id: UUID, service: Service, actor: Actor
) -> AgentRuntimeConfiguration | None:
    return service.read_version(agent_id, version_id, subject=actor, trace_id=uuid4())


@router.put(
    "/v1/agents/{agent_id}/versions/{version_id}/runtime-configuration",
    response_model=AgentRuntimeConfiguration,
)
def configure(
    agent_id: UUID,
    version_id: UUID,
    body: ConfigureAgentRuntime,
    service: Service,
    actor: Actor,
) -> AgentRuntimeConfiguration:
    return service.configure(
        agent_id,
        version_id,
        body.expected_revision,
        body.policy,
        subject=actor,
        trace_id=uuid4(),
    )


@router.get(
    "/v1/agent-runtime-configurations/{identifier}", response_model=AgentRuntimeConfiguration
)
def configuration(identifier: UUID, service: Service, actor: Actor) -> AgentRuntimeConfiguration:
    return service.read(identifier, subject=actor, trace_id=uuid4())


@router.get(
    "/v1/agent-runtime-configurations/{identifier}/revisions",
    response_model=tuple[AgentRuntimeConfiguration, ...],
)
def history(
    identifier: UUID, service: Service, actor: Actor
) -> tuple[AgentRuntimeConfiguration, ...]:
    return service.history(identifier, subject=actor, trace_id=uuid4())
