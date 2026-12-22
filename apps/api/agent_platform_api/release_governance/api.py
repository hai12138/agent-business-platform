from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from agent_platform_api.agent.api import Actor
from agent_platform_api.agent.assembly import AgentAssemblyService
from agent_platform_api.agent.conversation_domain import Conversation
from agent_platform_api.agent.runtime_administration_api import get_services
from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.domain import Definition
from agent_platform_api.runtime.api import QueryDependency

from .domain import (
    BindChannel,
    Candidate,
    Capture,
    Channel,
    Command,
    CreateChannel,
    Deployment,
    Lifecycle,
    Operation,
    PageQuery,
    Preflight,
    Promote,
    Receipt,
    ReleaseError,
    TestReleasePage,
    UpdateChannel,
)
from .repository import Kind
from .routing import MyAgent, ReleasedConversationService, RoutedConversationRequest, WorkAgent
from .service import ReleaseService
from .source import PlatformReleaseSource

router = APIRouter(prefix="/v1/release-center", tags=["release-center"])


def get_source(request: Request) -> PlatformReleaseSource:
    services = get_services(request)
    assembly = getattr(request.app.state, "agent_assembly", None)
    if not isinstance(assembly, AgentAssemblyService):
        raise HTTPException(503, "release source unavailable")
    return PlatformReleaseSource(assembly, services)


def get_service(request: Request) -> ReleaseService:
    get_access(request)
    service = getattr(request.app.state, "release_service", None)
    if not isinstance(service, ReleaseService):
        raise HTTPException(503, "release management is not configured")
    return service


Service = Annotated[ReleaseService, Depends(get_service)]
SourceReader = Annotated[PlatformReleaseSource, Depends(get_source)]


@router.post("/conversations", response_model=Conversation, status_code=201)
def open_current_route(
    body: RoutedConversationRequest, service: Service, request: Request, actor: Actor
) -> Conversation:
    runtime = get_services(request)
    return ReleasedConversationService(service, runtime.conversations).open(body, actor, uuid4())


@router.get("/my-agents", response_model=tuple[MyAgent, ...])
def my_agents(
    channel: Annotated[Literal["web", "h5", "wechat"], Query()],
    service: Service,
    request: Request,
    actor: Actor,
) -> tuple[MyAgent, ...]:
    runtime = get_services(request)
    return ReleasedConversationService(service, runtime.conversations).my_agents(
        channel, actor, uuid4()
    )


@router.get("/work-agent", response_model=WorkAgent)
def work_agent(
    instance_id: UUID,
    channel: Annotated[Literal["web", "h5"], Query()],
    service: Service,
    request: Request,
    actor: Actor,
    queries: QueryDependency,
) -> WorkAgent:
    runtime = get_services(request)
    found = ReleasedConversationService(service, runtime.conversations).work_agent(
        instance_id, channel, actor, uuid4(), queries.human
    )
    return WorkAgent(agent_id=found)


@router.get("/conversation-receipts/{key}", response_model=Conversation)
def recover_conversation(
    key: str, service: Service, request: Request, actor: Actor
) -> Conversation:
    if not 1 <= len(key) <= 160 or any(ord(char) < 32 for char in key):
        raise HTTPException(422, "invalid conversation key")
    runtime = get_services(request)
    return ReleasedConversationService(service, runtime.conversations).recover(key, actor, uuid4())


class TestPageQuery(Definition):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=10000)


class ReleasePage(Definition):
    items: tuple[Candidate | Channel | Deployment, ...]
    next_offset: int | None
    scope: Literal["visible_page"] = "visible_page"


@router.get("/test-versions", response_model=TestReleasePage)
def test_versions(
    query: Annotated[TestPageQuery, Query()], source: SourceReader, actor: Actor
) -> TestReleasePage:
    return source.test_page(actor, uuid4(), query.limit, query.offset)


@router.get("/receipts/{operation}/{key}", response_model=Receipt)
def receipt(operation: Operation, key: UUID, service: Service, actor: Actor) -> Receipt:
    return service.recover(operation, key, actor, uuid4())


@router.get("/preflights/{identifier}", response_model=Preflight)
def preflight(identifier: UUID, service: Service, actor: Actor) -> Preflight:
    with service.repository.transaction():
        result = service.repository.preflight(identifier)
        service.read("candidate", result.candidate_id, actor, uuid4())
        return result


@router.get("/records/{kind}", response_model=ReleasePage)
def records(
    kind: Kind, query: Annotated[PageQuery, Query()], service: Service, actor: Actor
) -> ReleasePage:
    items, next_offset = service.page(
        kind, query.environment, query.limit, query.offset, actor, uuid4()
    )
    return ReleasePage(items=items, next_offset=next_offset)


@router.get("/records/{kind}/{identifier}", response_model=Candidate | Channel | Deployment)
def record(
    kind: Kind, identifier: UUID, service: Service, actor: Actor
) -> Candidate | Channel | Deployment:
    return service.read(kind, identifier, actor, uuid4())


@router.get("/history/{kind}/{identifier}", response_model=tuple[Channel | Deployment, ...])
def history(
    kind: Literal["channel", "deployment"], identifier: UUID, service: Service, actor: Actor
) -> tuple[Channel | Deployment, ...]:
    with service.repository.transaction():
        service.read(kind, identifier, actor, uuid4())
        if kind == "channel":
            return service.repository.channel_history(identifier)
        return service.repository.deployment_history(identifier)


@router.post("/candidates", response_model=Receipt, status_code=201)
def capture(body: Capture, service: Service, actor: Actor) -> Receipt:
    return service.execute("capture", body, actor, uuid4())


@router.post("/candidates/{identifier}/preflight", response_model=Receipt, status_code=201)
def check(identifier: UUID, body: Command, service: Service, actor: Actor) -> Receipt:
    return service.execute("preflight", body, actor, uuid4(), identifier)


@router.post("/candidates/{identifier}/promote", response_model=Receipt, status_code=201)
def promote(identifier: UUID, body: Promote, service: Service, actor: Actor) -> Receipt:
    return service.execute("promote", body, actor, uuid4(), identifier)


@router.post("/deployments/{identifier}/{operation}", response_model=Receipt)
def lifecycle(
    identifier: UUID,
    operation: Literal["pause", "resume", "disable"],
    body: Lifecycle,
    service: Service,
    actor: Actor,
) -> Receipt:
    return service.execute(operation, body, actor, uuid4(), identifier)


@router.post("/channels", response_model=Receipt, status_code=201)
def create_channel(body: CreateChannel, service: Service, actor: Actor) -> Receipt:
    return service.execute("channel_create", body, actor, uuid4())


@router.post("/channels/{identifier}/configuration", response_model=Receipt)
def update_channel(
    identifier: UUID, body: UpdateChannel, service: Service, actor: Actor
) -> Receipt:
    return service.execute("channel_update", body, actor, uuid4(), identifier)


@router.post("/channels/{identifier}/verify", response_model=Receipt)
def verify(identifier: UUID, body: Lifecycle, service: Service, actor: Actor) -> Receipt:
    return service.execute("channel_verify", body, actor, uuid4(), identifier)


@router.post("/channels/{identifier}/{operation}", response_model=Receipt)
def bind(
    identifier: UUID,
    operation: Literal["bind", "rollback"],
    body: BindChannel,
    service: Service,
    actor: Actor,
) -> Receipt:
    return service.execute(
        "channel_bind" if operation == "bind" else "rollback", body, actor, uuid4(), identifier
    )


async def release_error(_request: Request, error: Exception) -> JSONResponse:
    code = str(error) if isinstance(error, ReleaseError) else "release_unavailable"
    return JSONResponse(
        status_code=404 if code.endswith("_not_found") else 409,
        content={"code": code, "detail": "Release operation rejected."},
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )
