"""HTTP surface of process-data analytics. Routes authorize themselves per business and caller."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from agent_platform_api.authorization.api import AccessDependency
from agent_platform_api.authorization.errors import AccessDeniedError

from .execution import AnalyticsError, ProcessAnalytics, ProcessQuery
from .results import ResultStore

router = APIRouter(prefix="/v1/analytics", tags=["process-analytics"])


class QueryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_id: UUID
    columns: list[dict[str, str]]
    rows: list[list[Any]]
    caption: dict[str, Any]


class ChartSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_id: UUID
    type: str
    x: str
    y: list[str]
    series: str | None = None


def analytics(request: Request) -> ProcessAnalytics:
    service = getattr(request.app.state, "process_analytics", None)
    if not isinstance(service, ProcessAnalytics):
        raise HTTPException(503, "analytics_unavailable")
    return service


def results(request: Request) -> ResultStore:
    store = getattr(request.app.state, "analytics_results", None)
    if not isinstance(store, ResultStore):
        raise HTTPException(503, "analytics_unavailable")
    return store


AnalyticsDependency = Annotated[ProcessAnalytics, Depends(analytics)]
ResultsDependency = Annotated[ResultStore, Depends(results)]


def _failure(error: AnalyticsError) -> HTTPException:
    return HTTPException(error.status, error.code)


@router.get("/process/{business_id}/catalog")
def catalog(
    business_id: UUID, access: AccessDependency, service: AnalyticsDependency
) -> dict[str, Any]:
    try:
        return service.catalog(access.current_subject(), business_id)
    except AnalyticsError as error:
        raise _failure(error) from error


@router.post("/process/{business_id}/query", response_model=QueryResponse)
def query(
    business_id: UUID,
    body: ProcessQuery,
    access: AccessDependency,
    service: AnalyticsDependency,
    store: ResultsDependency,
) -> QueryResponse:
    subject = access.current_subject()
    try:
        result = service.query(subject, business_id, body)
    except AnalyticsError as error:
        raise _failure(error) from error
    stored = store.put(subject.id, business_id, result)
    return QueryResponse(
        result_id=stored.result_id,
        columns=result.columns,
        rows=result.rows,
        caption=result.caption,
    )


@router.get("/results/{result_id}", response_model=QueryResponse)
def read_result(
    result_id: UUID, access: AccessDependency, store: ResultsDependency
) -> QueryResponse:
    stored = store.get(result_id, access.current_subject().id)
    if stored is None:
        raise AccessDeniedError()
    return QueryResponse(
        result_id=stored.result_id,
        columns=stored.result.columns,
        rows=stored.result.rows,
        caption=stored.result.caption,
    )
