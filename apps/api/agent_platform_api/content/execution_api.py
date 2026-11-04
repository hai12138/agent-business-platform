"""Normal current-local knowledge processing, receipts and exact publication endpoints."""

from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import ValidationError

from agent_platform_api.authorization.api import get_access

from .api import Actor
from .execution_domain import ExecutionError, Kind, Value
from .execution_processor import ProcessingReport
from .execution_publication import (
    KnowledgePublication,
    NormalKnowledgePublications,
    PublishKnowledge,
)
from .execution_service import (
    ConfirmKnowledgeBudget,
    KnowledgeBudgetOffer,
    KnowledgeBudgetView,
    KnowledgeCommandReceipt,
    NormalKnowledgeService,
    StartKnowledgeCommand,
)


class ExecutionRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            leaf = request.url.path.rsplit("/", 1)[-1]
            allowed = (
                (
                    {"generation_id", "kind"}
                    if leaf == "offer"
                    else {"generation_id", "kind", "limit", "offset"}
                    if leaf == "budgets"
                    else {"revision"}
                    if leaf == "publications"
                    else set()
                )
                if request.method == "GET"
                else set()
            )
            if set(request.query_params) - allowed or any(
                len(request.query_params.getlist(k)) != 1 for k in request.query_params
            ):
                result: Response = JSONResponse(
                    status_code=422, content={"code": "invalid_content_query"}
                )
            else:
                try:
                    result = await original(request)
                except (RequestValidationError, ValidationError):
                    result = JSONResponse(
                        status_code=422, content={"code": "invalid_knowledge_execution_input"}
                    )
                except ExecutionError as error:
                    status = 404 if error.code.endswith("_not_found") else 409
                    result = JSONResponse(status_code=status, content={"code": error.code})
            result.headers["Cache-Control"] = "no-store"
            return result

        return handler


router = APIRouter(tags=["knowledge-execution"], route_class=ExecutionRoute)
BASE = "/v1/knowledge-assets/{asset_id}/execution"


def get_execution(request: Request) -> NormalKnowledgeService:
    get_access(request)
    service = getattr(request.app.state, "knowledge_execution_service", None)
    if not isinstance(service, NormalKnowledgeService):
        raise HTTPException(503, "knowledge execution unavailable")
    return service


def get_publications(request: Request) -> NormalKnowledgePublications:
    get_access(request)
    service = getattr(request.app.state, "knowledge_execution_publications", None)
    if not isinstance(service, NormalKnowledgePublications):
        raise HTTPException(503, "knowledge publication unavailable")
    return service


Service = Annotated[NormalKnowledgeService, Depends(get_execution)]
Publications = Annotated[NormalKnowledgePublications, Depends(get_publications)]


class OfferedBudget(Value):
    offer: KnowledgeBudgetOffer
    digest: str


class BudgetPage(Value):
    items: tuple[KnowledgeBudgetView, ...]
    next_offset: int | None


class PublicationReport(Value):
    report: ProcessingReport
    digest: str


class ResumeKnowledge(Value):
    pass


@router.get(BASE + "/offer", response_model=OfferedBudget)
def offer(
    asset_id: UUID, generation_id: UUID, kind: Kind, service: Service, actor: Actor
) -> OfferedBudget:
    value = service.offer(asset_id, generation_id, kind, actor, uuid4())
    return OfferedBudget(offer=value, digest=value.digest())


@router.post(BASE + "/budgets", response_model=KnowledgeBudgetView, status_code=201)
def confirm_budget(
    asset_id: UUID, body: ConfirmKnowledgeBudget, service: Service, actor: Actor
) -> KnowledgeBudgetView:
    return service.confirm_budget(asset_id, body, actor, uuid4())


@router.get(BASE + "/budgets", response_model=BudgetPage)
def budgets(
    asset_id: UUID,
    generation_id: UUID,
    kind: Kind,
    service: Service,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> BudgetPage:
    values = service.budgets(asset_id, generation_id, kind, actor, uuid4(), limit, offset)
    return BudgetPage(items=values, next_offset=offset + limit if len(values) == limit else None)


@router.get(BASE + "/budget-receipts/{key}", response_model=KnowledgeBudgetView)
def budget_receipt(
    asset_id: UUID, key: UUID, service: Service, actor: Actor
) -> KnowledgeBudgetView:
    return service.budget_receipt(asset_id, key, actor, uuid4())


@router.post(BASE + "/commands", response_model=KnowledgeCommandReceipt, status_code=202)
def start(
    asset_id: UUID, body: StartKnowledgeCommand, service: Service, actor: Actor
) -> KnowledgeCommandReceipt:
    return service.start(asset_id, body, actor, uuid4())


@router.get(BASE + "/commands/{identity}", response_model=KnowledgeCommandReceipt)
def read(asset_id: UUID, identity: UUID, service: Service, actor: Actor) -> KnowledgeCommandReceipt:
    return service.read(asset_id, identity, actor, uuid4())


@router.post(BASE + "/commands/{identity}/resume", response_model=KnowledgeCommandReceipt)
def resume(
    asset_id: UUID, identity: UUID, body: ResumeKnowledge, service: Service, actor: Actor
) -> KnowledgeCommandReceipt:
    return service.resume(asset_id, identity, actor, uuid4())


@router.get(BASE + "/receipts/{key}", response_model=KnowledgeCommandReceipt)
def receipt(asset_id: UUID, key: UUID, service: Service, actor: Actor) -> KnowledgeCommandReceipt:
    return service.receipt(asset_id, key, actor, uuid4())


@router.get(BASE + "/reports/{identity}", response_model=PublicationReport)
def report(
    asset_id: UUID, identity: UUID, service: Publications, actor: Actor
) -> PublicationReport:
    with service.repository.transaction():
        command = service.repository.command(identity)
        if command.asset_id != asset_id:
            raise ExecutionError("knowledge_command_not_found")
        value = service.report(identity, actor, uuid4(), publish=False, read_only=True)
        return PublicationReport(report=value, digest=value.digest())


@router.post(BASE + "/publications", response_model=KnowledgePublication, status_code=201)
def publish(
    asset_id: UUID, body: PublishKnowledge, service: Publications, actor: Actor
) -> KnowledgePublication:
    return service.publish(asset_id, body, actor, uuid4())


@router.get(BASE + "/publication-receipts/{key}", response_model=KnowledgePublication)
def publication_receipt(
    asset_id: UUID, key: UUID, service: Publications, actor: Actor
) -> KnowledgePublication:
    return service.receipt(asset_id, key, actor, uuid4())


@router.get(BASE + "/publications", response_model=KnowledgePublication | None)
def publication(
    asset_id: UUID,
    service: Publications,
    actor: Actor,
    revision: Annotated[int, Query(ge=1)],
) -> KnowledgePublication | None:
    with service.repository.transaction():
        service._asset(asset_id, revision, actor, uuid4(), publish=False, read_only=True)
        return service.by_version(asset_id, revision)
