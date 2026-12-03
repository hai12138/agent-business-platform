"""Dataset routes (prefix /v1/datasets) plus the two data-source / job routes they need."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, JsonValue

from agent_platform_api.authorization.api import get_access

from .domain import (
    Dataset,
    DatasetDefinition,
    DatasetError,
    DatasetJob,
    DatasetKind,
    DatasetRevision,
    StructureSnapshot,
)
from .repository import PostgresDatasetRepository
from .service import DatasetApplication

router = APIRouter(tags=["datasets"])


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateDataset(_Body):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    source_id: UUID
    binding_id: UUID
    binding_revision: int = Field(ge=1)
    kind: DatasetKind
    locator: dict[str, JsonValue]


class SaveDraft(_Body):
    expected_revision: int = Field(ge=0)
    definition: DatasetDefinition


class ExpectedRevision(_Body):
    expected_revision: int = Field(ge=1)


class DescribeStructure(_Body):
    openapi: dict[str, JsonValue] | None = None
    sample: JsonValue | None = None
    endpoint: str | None = Field(default=None, max_length=1000)
    list_path: str | None = Field(default=None, max_length=200)


class ListRelations(_Body):
    binding_id: UUID
    binding_revision: int = Field(ge=1)


def get_datasets(request: Request) -> DatasetApplication:
    access = get_access(request)
    repository = getattr(request.app.state, "dataset_repository", None)
    if not isinstance(repository, PostgresDatasetRepository):
        raise HTTPException(503, "dataset service is not configured")
    return DatasetApplication(access, repository)


DatasetDependency = Annotated[DatasetApplication, Depends(get_datasets)]


@router.get("/v1/datasets", response_model=tuple[Dataset, ...])
def list_datasets(app: DatasetDependency) -> tuple[Dataset, ...]:
    return app.datasets()


@router.post("/v1/datasets", status_code=201, response_model=Dataset)
def create_dataset(request: CreateDataset, app: DatasetDependency) -> Dataset:
    return app.create(**request.model_dump())


@router.get("/v1/datasets/{dataset_id}", response_model=Dataset)
def get_dataset(dataset_id: UUID, app: DatasetDependency) -> Dataset:
    return app.dataset(dataset_id)


@router.get("/v1/datasets/{dataset_id}/revisions", response_model=tuple[DatasetRevision, ...])
def revisions(dataset_id: UUID, app: DatasetDependency) -> tuple[DatasetRevision, ...]:
    return app.revisions(dataset_id)


@router.get("/v1/datasets/{dataset_id}/revisions/{revision}", response_model=DatasetRevision)
def get_revision(dataset_id: UUID, revision: int, app: DatasetDependency) -> DatasetRevision:
    return app.revision(dataset_id, revision)


@router.put("/v1/datasets/{dataset_id}/draft", response_model=DatasetRevision)
def save_draft(dataset_id: UUID, request: SaveDraft, app: DatasetDependency) -> DatasetRevision:
    return app.save_draft(dataset_id, request.expected_revision, request.definition)


@router.post("/v1/datasets/{dataset_id}/confirm", response_model=DatasetRevision)
def confirm(dataset_id: UUID, request: ExpectedRevision, app: DatasetDependency) -> DatasetRevision:
    return app.confirm(dataset_id, request.expected_revision)


@router.post("/v1/datasets/{dataset_id}/structure", response_model=None)
def structure(
    dataset_id: UUID, app: DatasetDependency, request: DescribeStructure | None = None
) -> Any:
    dataset = app.dataset(dataset_id)
    if dataset.kind == "postgresql_relation":
        return JSONResponse(
            status_code=202, content=app.read_structure(dataset_id).model_dump(mode="json")
        )
    body = request or DescribeStructure()
    snapshot = app.describe_rest(
        dataset_id,
        openapi_document=dict(body.openapi) if body.openapi is not None else None,
        sample=body.sample,
        endpoint=body.endpoint,
        list_path=body.list_path,
    )
    return JSONResponse(status_code=200, content=snapshot.model_dump(mode="json"))


@router.post("/v1/datasets/{dataset_id}/analyze", status_code=202, response_model=DatasetJob)
def analyze(dataset_id: UUID, app: DatasetDependency) -> DatasetJob:
    return app.analyze(dataset_id)


@router.get("/v1/datasets/{dataset_id}/jobs/latest", response_model=DatasetJob | None)
def latest_job(
    dataset_id: UUID, app: DatasetDependency, kind: str = Query(default="analyze")
) -> DatasetJob | None:
    return app.latest_job(dataset_id, kind)


@router.get("/v1/datasets/{dataset_id}/snapshots/latest", response_model=StructureSnapshot)
def latest_snapshot(dataset_id: UUID, app: DatasetDependency) -> StructureSnapshot:
    return app.latest_snapshot(dataset_id)


@router.post("/v1/data-sources/{source_id}/relations", status_code=202, response_model=DatasetJob)
def list_relations(source_id: UUID, request: ListRelations, app: DatasetDependency) -> DatasetJob:
    return app.list_relations(source_id, request.binding_id, request.binding_revision)


@router.get("/v1/dataset-jobs/{job_id}", response_model=DatasetJob)
def get_job(job_id: UUID, app: DatasetDependency) -> DatasetJob:
    return app.job(job_id)


async def dataset_error(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, DatasetError)
    return JSONResponse(status_code=error.status, content={"code": error.code})
