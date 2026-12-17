from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import Field

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition

from .assembly import AgentAssemblyService
from .domain import Agent, AgentConfiguration, AgentRevision, AgentUsage, AgentVersion
from .errors import AgentError
from .knowledge_options import KnowledgeOption, knowledge_options

router = APIRouter(prefix="/v1/agents", tags=["agents"])
catalog_router = APIRouter(prefix="/v1", tags=["agents"])


class BaseCapability(Definition):
    id: Literal[
        "current_time",
        "attachments",
        "knowledge_search",
        "process_analytics",
        "browser",
        "scheduled_tasks",
    ]
    name: str
    description: str
    requires: Literal["knowledge", "business"] | None


BASE_CAPABILITY_CATALOG: tuple[BaseCapability, ...] = (
    BaseCapability(
        id="current_time",
        name="当前时间",
        description="让智能体能查询当前日期和时间，回答与时间有关的问题。",
        requires=None,
    ),
    BaseCapability(
        id="attachments",
        name="读取对话附件",
        description="让智能体能列出并读取用户在对话中上传的附件文字内容。",
        requires=None,
    ),
    BaseCapability(
        id="knowledge_search",
        name="检索知识库",
        description="让智能体在回答前检索所选知识库并依据原文作答，需先选择知识库才会生效。",
        requires="knowledge",
    ),
    BaseCapability(
        id="process_analytics",
        name="流程数据分析",
        description=(
            "让智能体按对话者的数据权限，统计已装配业务的流程数据（数量、完成率、处理时长、"
            "节点积压等），并以表格和图表回答；需先装配至少一个业务能力才会生效。"
        ),
        requires="business",
    ),
    BaseCapability(
        id="browser",
        name="浏览器操作",
        description=(
            "让智能体在隔离的浏览器里打开公网网页、读取内容、跟随链接、滚动和输入文字（只填写、"
            "不提交）；网页内容一律视为不可信，内网和本机地址不可访问。"
        ),
        requires=None,
    ),
    BaseCapability(
        id="scheduled_tasks",
        name="定时任务",
        description=(
            "让用户在对话中设定定时或周期性的任务（如每天 8 点推送某业务情况），确认后到点由智能体"
            "以用户身份自动执行并推送到站内通知和微信；办理类操作仍需用户确认后才执行。"
        ),
        requires=None,
    ),
)


class UpdateAgent(Definition):
    expected_revision: int = Field(ge=1)
    configuration: AgentConfiguration


class FreezeAgent(Definition):
    expected_revision: int = Field(ge=1)
    confirmed: Literal[True]


def get_service(request: Request) -> AgentAssemblyService:
    get_access(request)
    service = getattr(request.app.state, "agent_assembly", None)
    if not isinstance(service, AgentAssemblyService):
        raise HTTPException(503, "agent service is not configured")
    return service


def get_subject(request: Request) -> Subject:
    return get_access(request).current_subject()


Service = Annotated[AgentAssemblyService, Depends(get_service)]
Actor = Annotated[Subject, Depends(get_subject)]


@catalog_router.get("/agent-base-capabilities", response_model=tuple[BaseCapability, ...])
def base_capabilities(actor: Actor) -> tuple[BaseCapability, ...]:
    return BASE_CAPABILITY_CATALOG


@router.post("", response_model=Agent, status_code=201)
def create(body: AgentConfiguration, service: Service, actor: Actor) -> Agent:
    return service.create(body, subject=actor, trace_id=uuid4())


@router.get("/knowledge-options", response_model=tuple[KnowledgeOption, ...])
def knowledge_options_read(request: Request, actor: Actor) -> tuple[KnowledgeOption, ...]:
    content = getattr(request.app.state, "content_service", None)
    port = getattr(request.app.state, "agent_knowledge", None)
    reader = getattr(getattr(port, "delegate", None), "reader", None)
    if content is None or reader is None:
        raise HTTPException(503, "knowledge service is not configured")
    return knowledge_options(content, reader, actor, uuid4())


@router.get("", response_model=tuple[Agent, ...])
def agents(
    service: Service,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[Agent, ...]:
    return service.list_agents(subject=actor, trace_id=uuid4(), limit=limit, offset=offset)


@router.get("/{agent_id}", response_model=Agent)
def agent(agent_id: UUID, service: Service, actor: Actor) -> Agent:
    return service.get(agent_id, subject=actor, trace_id=uuid4())


@router.put("/{agent_id}/draft", response_model=Agent)
def update(agent_id: UUID, body: UpdateAgent, service: Service, actor: Actor) -> Agent:
    return service.update(
        agent_id, body.expected_revision, body.configuration, subject=actor, trace_id=uuid4()
    )


@router.get("/{agent_id}/usages", response_model=tuple[AgentUsage, ...])
def usages(agent_id: UUID, service: Service, actor: Actor) -> tuple[AgentUsage, ...]:
    return service.usages(agent_id, subject=actor, trace_id=uuid4())


@router.delete("/{agent_id}", status_code=204)
def delete(agent_id: UUID, service: Service, actor: Actor) -> Response:
    service.delete(agent_id, subject=actor, trace_id=uuid4())
    return Response(status_code=204)


@router.get("/{agent_id}/revisions", response_model=tuple[AgentRevision, ...])
def history(agent_id: UUID, service: Service, actor: Actor) -> tuple[AgentRevision, ...]:
    return service.history(agent_id, subject=actor, trace_id=uuid4())


@router.post("/{agent_id}/versions", response_model=AgentVersion, status_code=201)
def freeze(agent_id: UUID, body: FreezeAgent, service: Service, actor: Actor) -> AgentVersion:
    return service.freeze(agent_id, body.expected_revision, subject=actor, trace_id=uuid4())


@router.get("/{agent_id}/versions", response_model=tuple[AgentVersion, ...])
def versions(agent_id: UUID, service: Service, actor: Actor) -> tuple[AgentVersion, ...]:
    return service.versions(agent_id, subject=actor, trace_id=uuid4())


@router.get("/{agent_id}/versions/{version_id}", response_model=AgentVersion)
def version(agent_id: UUID, version_id: UUID, service: Service, actor: Actor) -> AgentVersion:
    return service.version(agent_id, version_id, subject=actor, trace_id=uuid4())


async def agent_error(_request: Request, error: Exception) -> JSONResponse:
    code = str(error) if isinstance(error, AgentError) else "agent_unavailable"
    return JSONResponse(
        status_code=404 if code.endswith("_not_found") else 409,
        content={"code": code, "detail": "Agent operation rejected."},
    )
