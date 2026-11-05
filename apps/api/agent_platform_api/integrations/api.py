from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import Field, JsonValue

from agent_platform_api.authorization.api import get_access
from agent_platform_api.capability.discovery import CapabilityDiscovery, DiscoveryRun
from agent_platform_api.capability.errors import (
    CapabilityConflict,
    CapabilityError,
    CapabilityNotFound,
    CapabilityUnavailable,
)
from agent_platform_api.capability.models import ContractModel

from .application import IntegrationApplication
from .credential_catalog import CredentialKind, CredentialReference, IntegrationCredentialCatalog
from .discovery_jobs import DatabaseDiscoveryJobs, DiscoveryJob
from .domain import BindingConfiguration, DataSource, SourceKind
from .registry import IntegrationRegistry

router = APIRouter(prefix="/v1/data-sources", tags=["integrations"])


class CreateSource(ContractModel):
    name: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00]+$")
    kind: SourceKind
    request_id: UUID | None = None


class ExpectedRevision(ContractModel):
    expected_revision: int = Field(ge=1)


class DiscoverOpenApi(ContractModel):
    document: dict[str, JsonValue]


class DiscoverDatabase(ContractModel):
    request_id: UUID
    binding_id: UUID
    binding_revision: int = Field(ge=1)


def get_integrations(request: Request) -> IntegrationApplication:
    access = get_access(request)
    registry = getattr(request.app.state, "integration_registry", None)
    if not isinstance(registry, IntegrationRegistry):
        raise HTTPException(503, "integration service is not configured")
    discovery = getattr(request.app.state, "capability_discovery", None)
    jobs = getattr(request.app.state, "discovery_jobs", None)
    credentials = getattr(request.app.state, "integration_credentials", None)
    return IntegrationApplication(
        access,
        registry,
        discovery if isinstance(discovery, CapabilityDiscovery) else None,
        jobs if isinstance(jobs, DatabaseDiscoveryJobs) else None,
        credentials if isinstance(credentials, IntegrationCredentialCatalog) else None,
    )


IntegrationDependency = Annotated[IntegrationApplication, Depends(get_integrations)]


@router.get("/credential-references", response_model=tuple[CredentialReference, ...])
def credential_references(
    app: IntegrationDependency, kind: CredentialKind, source_id: UUID | None = None
) -> tuple[CredentialReference, ...]:
    return app.credential_references(kind, source_id)


@router.post("/{source_id}/discovery/postgresql", status_code=202, response_model=DiscoveryJob)
def discover_database(
    source_id: UUID, request: DiscoverDatabase, app: IntegrationDependency
) -> DiscoveryJob:
    return app.prepare_discovery(
        source_id,
        binding_id=request.binding_id,
        binding_revision=request.binding_revision,
        request_id=request.request_id,
    )


@router.get("/{source_id}/discovery/jobs/{job_id}", response_model=DiscoveryJob)
def discovery_job(source_id: UUID, job_id: UUID, app: IntegrationDependency) -> DiscoveryJob:
    return app.discovery_job(source_id, job_id)


@router.get("/{source_id}/discovery/requests/{request_id}", response_model=DiscoveryJob)
def discovery_request(
    source_id: UUID, request_id: UUID, app: IntegrationDependency
) -> DiscoveryJob:
    return app.discovery_request(source_id, request_id)


@router.get("/{source_id}/discovery", response_model=tuple[DiscoveryRun, ...])
def discovery_history(source_id: UUID, app: IntegrationDependency) -> tuple[DiscoveryRun, ...]:
    return app.discovery_history(source_id)


@router.post("/{source_id}/discovery/openapi", response_model=DiscoveryRun)
def discover_openapi(
    source_id: UUID, request: DiscoverOpenApi, app: IntegrationDependency
) -> DiscoveryRun:
    return app.discover_openapi(source_id, dict(request.document))


@router.post("", status_code=201, response_model=DataSource)
def create_source(request: CreateSource, app: IntegrationDependency) -> DataSource:
    return app.create(name=request.name, kind=request.kind, request_id=request.request_id)


@router.get("/requests/{request_id}", response_model=DataSource)
def creation_request(request_id: UUID, app: IntegrationDependency) -> DataSource:
    return app.creation_request(request_id)


@router.get("/{source_id}", response_model=DataSource)
def get_source(source_id: UUID, app: IntegrationDependency) -> DataSource:
    return app.source(source_id)


@router.get("", response_model=tuple[DataSource, ...])
def list_sources(
    app: IntegrationDependency,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> tuple[DataSource, ...]:
    return app.sources(limit, offset)


@router.get("/{source_id}/bindings", response_model=tuple[BindingConfiguration, ...])
def list_bindings(source_id: UUID, app: IntegrationDependency) -> tuple[BindingConfiguration, ...]:
    return app.bindings(source_id)


@router.post("/{source_id}/bindings", status_code=201, response_model=BindingConfiguration)
def create_binding(
    source_id: UUID,
    request: BindingConfiguration,
    app: IntegrationDependency,
) -> BindingConfiguration:
    return app.bind(source_id, request)


@router.post("/{source_id}/disable", response_model=DataSource)
def disable_source(
    source_id: UUID,
    request: ExpectedRevision,
    app: IntegrationDependency,
) -> DataSource:
    return app.disable(source_id, request.expected_revision)


async def capability_error(_request: Request, error: Exception) -> JSONResponse:
    status = (
        503
        if isinstance(error, CapabilityUnavailable)
        else 404
        if isinstance(error, CapabilityNotFound)
        else (409 if isinstance(error, CapabilityConflict) else 422)
    )
    return JSONResponse(
        status_code=status,
        content={
            "code": str(error) if isinstance(error, CapabilityError) else "capability_unavailable"
        },
    )
