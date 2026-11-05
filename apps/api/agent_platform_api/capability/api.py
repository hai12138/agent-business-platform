from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request
from pydantic import Field, JsonValue
from starlette.concurrency import run_in_threadpool

from agent_platform_api.authorization.api import get_access
from agent_platform_api.integrations.registry import IntegrationRegistry

from .application import CapabilityApplication, CatalogAction
from .callback_types import CandidateTestEvent
from .contracts import CapabilityContract, CapabilityReference
from .domain import Capability, CapabilityKind
from .models import ContractModel
from .service import CapabilityRegistry
from .testing import ContractTesting, ContractTestRun

router = APIRouter(prefix="/v1", tags=["enterprise-capabilities"])


class DetectCapability(ContractModel):
    name: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00]+$")
    kind: CapabilityKind
    source_id: UUID
    request_id: UUID | None = None


class ExpectedRevision(ContractModel):
    expected_revision: int = Field(ge=1)


class ConfigureCapability(ExpectedRevision):
    contract: CapabilityContract


class PrepareTest(ContractModel):
    request_id: UUID
    input: dict[str, JsonValue]


class EmptyCommand(ContractModel):
    pass


def get_catalog(request: Request) -> CapabilityApplication:
    access = get_access(request)
    registry = getattr(request.app.state, "capability_registry", None)
    sources = getattr(request.app.state, "integration_registry", None)
    testing = getattr(request.app.state, "capability_testing", None)
    if not isinstance(registry, CapabilityRegistry) or not isinstance(sources, IntegrationRegistry):
        raise HTTPException(503, "capability service is not configured")
    return CapabilityApplication(
        access,
        registry,
        sources,
        testing if isinstance(testing, ContractTesting) else None,
    )


CatalogDependency = Annotated[CapabilityApplication, Depends(get_catalog)]
VersionNumber = Annotated[int, Path(ge=1)]


@router.post("/enterprise-capabilities", status_code=201, response_model=Capability)
def detect(request: DetectCapability, app: CatalogDependency) -> Capability:
    return app.detect(
        name=request.name,
        kind=request.kind,
        source_id=request.source_id,
        request_id=request.request_id,
    )


@router.get("/enterprise-capability-requests/{request_id}", response_model=Capability)
def creation_request(request_id: UUID, app: CatalogDependency) -> Capability:
    return app.creation_request(request_id)


@router.get("/enterprise-capabilities", response_model=tuple[Capability, ...])
def list_catalog(
    app: CatalogDependency,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> tuple[Capability, ...]:
    return app.list(limit, offset)


@router.get(
    "/enterprise-capabilities/{capability_id}/versions/{version}", response_model=Capability
)
def get_version(capability_id: UUID, version: VersionNumber, app: CatalogDependency) -> Capability:
    return app.get(CapabilityReference(capability_id=capability_id, version=version))


@router.put(
    "/enterprise-capabilities/{capability_id}/versions/{version}/contract",
    response_model=Capability,
)
def configure(
    capability_id: UUID,
    version: VersionNumber,
    request: ConfigureCapability,
    app: CatalogDependency,
) -> Capability:
    return app.configure(
        CapabilityReference(capability_id=capability_id, version=version),
        request.expected_revision,
        request.contract,
    )


@router.post(
    "/enterprise-capabilities/{capability_id}/versions/{version}/tests",
    status_code=202,
    response_model=ContractTestRun,
)
def prepare_test(
    capability_id: UUID,
    version: VersionNumber,
    request: PrepareTest,
    app: CatalogDependency,
) -> ContractTestRun:
    return app.prepare_test(
        CapabilityReference(capability_id=capability_id, version=version),
        request.input,
        request.request_id,
    )


@router.get(
    "/enterprise-capabilities/{capability_id}/versions/{version}/test-requests/{request_id}",
    response_model=ContractTestRun,
)
def test_request(
    capability_id: UUID, version: VersionNumber, request_id: UUID, app: CatalogDependency
) -> ContractTestRun:
    return app.test_request(
        CapabilityReference(capability_id=capability_id, version=version), request_id
    )


@router.post(
    "/enterprise-capabilities/{capability_id}/versions/{version}/{action}",
    response_model=Capability,
)
def transition(
    capability_id: UUID,
    version: VersionNumber,
    action: CatalogAction,
    request: ExpectedRevision,
    app: CatalogDependency,
) -> Capability:
    return app.transition(
        CapabilityReference(capability_id=capability_id, version=version),
        action,
        request.expected_revision,
    )


@router.get("/capability-tests/{run_id}", response_model=ContractTestRun)
def test_result(run_id: UUID, app: CatalogDependency) -> ContractTestRun:
    return app.test_result(run_id)


@router.post("/capability-tests/{run_id}/attach", response_model=Capability)
def attach(run_id: UUID, request: EmptyCommand, app: CatalogDependency) -> Capability:
    return app.attach(run_id)


@router.post("/capability-tests/{run_id}/event", response_model=ContractTestRun)
async def test_event(
    run_id: UUID,
    request: Request,
    payload: CandidateTestEvent,
    app: CatalogDependency,
    x_event_timestamp: Annotated[str, Header(pattern="^[0-9]{10,12}$")],
    x_event_signature: Annotated[str, Header(pattern="^[a-f0-9]{64}$")],
) -> ContractTestRun:
    body = await request.body()
    return await run_in_threadpool(
        app.test_event, run_id, body, x_event_timestamp, x_event_signature
    )
