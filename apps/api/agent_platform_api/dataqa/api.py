"""问数 model routes (prefix /v1/data-qa/models)."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.datasets.domain import DatasetError

from .domain import DataQaModel
from .engine import QaError
from .explore import ExploreInput
from .facts import PostgresDataQaFacts
from .ledger import QueryLedger
from .live_wiring import live_kwargs
from .publication import DataQaPublications
from .service import DataQaApplication, QueryInput
from .validation import describe

router = APIRouter(prefix="/v1/data-qa/models", tags=["data-qa"])


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateModel(_Body):
    name: str = Field(min_length=1, max_length=160)
    purpose: str = Field(default="", max_length=4000)


class SaveContent(_Body):
    expected_revision: int = Field(ge=1)
    content: dict[str, Any]
    name: str | None = Field(default=None, min_length=1, max_length=160)


class Revision(_Body):
    expected_revision: int = Field(ge=1)


class Publish(_Body):
    version_id: UUID


def get_dataqa(request: Request) -> DataQaApplication:
    access = get_access(request)
    service = getattr(request.app.state, "modeling_service", None)
    state = request.app.state
    publications = getattr(state, "dataqa_publications", None)
    facts = getattr(state, "dataqa_facts", None)
    ledger = getattr(state, "dataqa_ledger", None)
    if (
        not isinstance(service, ModelingService)
        or not isinstance(publications, DataQaPublications)
        or not isinstance(facts, PostgresDataQaFacts)
        or not isinstance(ledger, QueryLedger)
    ):
        raise HTTPException(503, "data-qa service is not configured")
    return DataQaApplication(
        access,
        ModelingApplication(access, service),
        publications,
        getattr(state, "dataqa_viewsets", None),
        facts,
        ledger,
        str(getattr(state, "dataqa_reader_dsn", "")),
        runs=getattr(state, "dataqa_runs", None),
        **live_kwargs(state),
    )


Dependency = Annotated[DataQaApplication, Depends(get_dataqa)]


def _json(value: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(status_code=status, content=jsonable_encoder(value))


@router.get("", response_model=None)
def list_models(
    app: Dependency,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Any:
    return _json(app.list(limit, offset))


@router.post("", status_code=201, response_model=None)
def create_model(body: CreateModel, app: Dependency) -> Any:
    return _json(app.create(body.name, body.purpose), 201)


@router.get("/{business_id}", response_model=None)
@router.get("/{business_id}/draft", response_model=None)
def get_model(business_id: UUID, app: Dependency) -> Any:
    return _json(app.get(business_id))


@router.put("/{business_id}/draft", response_model=None)
def save_model(business_id: UUID, body: SaveContent, app: Dependency) -> Any:
    try:
        content = DataQaModel.model_validate(body.content)
    except ValidationError as error:
        codes = sorted({str(e["msg"]).removeprefix("Value error, ") for e in error.errors()})
        raise QaError("model_invalid", "问数模型内容不合法：" + describe(codes)) from None
    return _json(app.save(business_id, body.expected_revision, content, body.name))


@router.get("/{business_id}/readiness", response_model=None)
def readiness(business_id: UUID, app: Dependency) -> Any:
    return _json(app.readiness(business_id))


@router.get("/{business_id}/suggested-relations", response_model=None)
def suggested_relations(business_id: UUID, app: Dependency) -> Any:
    return _json(app.suggestions(business_id))


@router.get("/{business_id}/process-sources", response_model=None)
def process_sources(business_id: UUID, app: Dependency) -> Any:
    return _json(app.process_sources(business_id))


@router.post("/{business_id}/versions", status_code=201, response_model=None)
def freeze(business_id: UUID, body: Revision, app: Dependency) -> Any:
    return _json(app.freeze(business_id, body.expected_revision), 201)


@router.get("/{business_id}/versions", response_model=None)
def versions(business_id: UUID, app: Dependency) -> Any:
    return _json(app.versions(business_id))


@router.post("/{business_id}/publish", response_model=None)
def publish(business_id: UUID, body: Publish, app: Dependency) -> Any:
    return _json(app.publish(business_id, body.version_id))


@router.post("/{business_id}/draft-requests", status_code=202, response_model=None)
def request_draft(business_id: UUID, app: Dependency) -> Any:
    return _json(app.request_draft(business_id), 202)


@router.get("/{business_id}/draft-requests/latest", response_model=None)
def latest_draft(business_id: UUID, app: Dependency) -> Any:
    return _json(app.latest_draft(business_id))


@router.post("/{business_id}/evaluations", status_code=202, response_model=None)
def request_evaluation(business_id: UUID, body: Publish, app: Dependency) -> Any:
    return _json(app.request_evaluation(business_id, body.version_id), 202)


@router.get("/{business_id}/evaluations/latest", response_model=None)
def latest_evaluation(business_id: UUID, version_id: UUID, app: Dependency) -> Any:
    return _json(app.latest_evaluation(business_id, version_id))


@router.get("/{business_id}/gate", response_model=None)
def gate(business_id: UUID, version_id: UUID, app: Dependency) -> Any:
    return _json(app.gate(business_id, version_id))


@router.get("/{business_id}/publication", response_model=None)
def publication(business_id: UUID, app: Dependency) -> Any:
    return _json(app.publication(business_id))


@router.post("/{business_id}/query", response_model=None)
def query(business_id: UUID, body: QueryInput, app: Dependency) -> Any:
    return _json(app.query(business_id, body, preview=False))


class ExploreBody(ExploreInput):
    draft: bool = False


class AssistBody(_Body):
    question: str = Field(min_length=1, max_length=500)
    draft: bool = False


def _explore_input(body: ExploreBody) -> ExploreInput:
    return ExploreInput.model_validate(body.model_dump(exclude={"draft"}, exclude_unset=True))


@router.post("/{business_id}/explore", response_model=None)
def explore(business_id: UUID, body: ExploreBody, app: Dependency) -> Any:
    return _json(app.explore(business_id, _explore_input(body), draft=body.draft))


@router.post("/{business_id}/explore/metric", response_model=None)
def explore_metric(business_id: UUID, body: ExploreBody, app: Dependency) -> Any:
    return _json(app.explore_metric(business_id, _explore_input(body)))


@router.post("/{business_id}/explore/assist", response_model=None, status_code=202)
def explore_assist(business_id: UUID, body: AssistBody, app: Dependency) -> Any:
    return _json(app.request_explore_assist(business_id, body.question, draft=body.draft))


@router.get("/{business_id}/explore/assist/latest", response_model=None)
def explore_assist_latest(business_id: UUID, app: Dependency) -> Any:
    return _json(app.latest_explore_assist(business_id))


@router.post("/{business_id}/draft-query", response_model=None)
def draft_query(business_id: UUID, body: QueryInput, app: Dependency) -> Any:
    return _json(app.query(business_id, body, preview=True))


async def qa_error(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, QaError | DatasetError)
    code = getattr(error, "code", str(error))
    message = getattr(error, "message", code)
    status = (
        503
        if code == "dataqa_unavailable"
        else 404
        if code == "not_published"
        else 409
        if code == "gate_not_passed"
        else 422
    )
    return JSONResponse(status_code=status, content={"code": code, "message": message})
