from collections.abc import Callable, Coroutine
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import Field, field_validator

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition, ResourceReference
from agent_platform_api.model_approvals.domain import ModelPricing

from .deletion import DeleteModel, ModelDeletionService
from .domain import (
    ConstraintProjection,
    Environment,
    MetadataError,
    MetadataPage,
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
    Purpose,
    PurposeDefaultItem,
    PurposeDefaults,
)
from .execution_read import ModelExecutionRead, execution_read
from .service import ModelGovernanceService


class MetadataRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            allowed: set[str] = set()
            if request.method == "GET":
                if request.url.path == "/v1/model-registry":
                    allowed = {"limit", "offset", "environment"}
                elif request.url.path == "/v1/model-policies":
                    allowed = {"limit", "offset", "pool", "agent_id"}
                elif request.url.path.endswith("/revisions"):
                    allowed = {"limit", "offset"}
            if set(request.query_params) - allowed or any(
                len(request.query_params.getlist(key)) != 1 for key in request.query_params
            ):
                return JSONResponse(status_code=422, content={"code": "unknown_metadata_query"})
            try:
                return await original(request)
            except RequestValidationError:
                # Never reflect pasted secret values or endpoint userinfo from invalid input.
                return JSONResponse(status_code=422, content={"code": "invalid_metadata_input"})

        return handler


router = APIRouter(tags=["model-governance"], route_class=MetadataRoute)


class Reason(Definition):
    reason: str = Field(min_length=1, max_length=2000)


class CreateModel(Reason):
    configuration: ModelConfiguration
    pricing: ModelPricing | None = None


class UpdateModel(CreateModel):
    expected_revision: int = Field(ge=1, strict=True)


class CreatePolicy(Reason):
    configuration: PolicyConfiguration


class UpdatePolicy(CreatePolicy):
    expected_revision: int = Field(ge=1, strict=True)


class DisableModel(Reason):
    expected_revision: int = Field(ge=1, strict=True)


class EnableModel(DisableModel):
    confirmed: Literal[True]

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit_confirmation(cls, value: object) -> object:
        if value is not True:
            raise ValueError("explicit_confirmation_required")
        return value


class UpdatePurposeDefault(Definition):
    registry_id: UUID | None
    expected_revision: int | None = Field(ge=0, strict=True)


def _approve(
    request: Request, registry_id: UUID, actor: Subject, pricing: ModelPricing | None
) -> None:
    """Saving a model is its approval; a failure never fails the save (never raises)."""
    from agent_platform_api.model_approvals.service import ModelApprovalService

    approvals = getattr(request.app.state, "model_approvals", None)
    if isinstance(approvals, ModelApprovalService):
        approvals.ensure_saved(registry_id, actor, uuid4(), pricing)


def get_service(request: Request) -> ModelGovernanceService:
    get_access(request)
    service = getattr(request.app.state, "model_governance", None)
    if not isinstance(service, ModelGovernanceService):
        raise HTTPException(503, "model metadata service is not configured")
    return service


def get_subject(request: Request) -> Subject:
    return get_access(request).current_subject()


Service = Annotated[ModelGovernanceService, Depends(get_service)]
Actor = Annotated[Subject, Depends(get_subject)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/v1/model-registry", response_model=MetadataPage)
def models(
    service: Service,
    actor: Actor,
    limit: Limit = 50,
    offset: Offset = 0,
    environment: Environment | None = None,
) -> MetadataPage:
    return service.page("registry", actor, uuid4(), limit, offset, environment)


@router.post("/v1/model-registry", response_model=MetadataRecord, status_code=201)
def create_model(
    body: CreateModel, request: Request, service: Service, actor: Actor
) -> MetadataRecord:
    result = service.save(body.configuration, body.reason, actor, uuid4())
    _approve(request, result.id, actor, body.pricing)
    return result


@router.get("/v1/model-registry/{identity}", response_model=MetadataRecord)
def model(identity: UUID, service: Service, actor: Actor) -> MetadataRecord:
    return service.get("registry", identity, actor, uuid4())


@router.put("/v1/model-registry/{identity}", response_model=MetadataRecord)
def update_model(
    identity: UUID, body: UpdateModel, request: Request, service: Service, actor: Actor
) -> MetadataRecord:
    result = service.save(
        body.configuration, body.reason, actor, uuid4(), identity, body.expected_revision
    )
    _approve(request, result.id, actor, body.pricing)
    return result


@router.get("/v1/model-registry/{identity}/revisions", response_model=MetadataPage)
def model_history(
    identity: UUID, service: Service, actor: Actor, limit: Limit = 50, offset: Offset = 0
) -> MetadataPage:
    return service.history("registry", identity, actor, uuid4(), limit, offset)


@router.get("/v1/model-registry/{identity}/revisions/{revision}", response_model=MetadataRecord)
def model_revision(identity: UUID, revision: int, service: Service, actor: Actor) -> MetadataRecord:
    return service.get("registry", identity, actor, uuid4(), revision)


@router.post("/v1/model-registry/{identity}/delete", response_model=MetadataRecord)
def delete_model(
    identity: UUID, body: DeleteModel, request: Request, actor: Actor
) -> MetadataRecord:
    from agent_platform_api.model_credentials.domain import CredentialError
    from agent_platform_api.model_credentials.service import ModelCredentialService

    metadata = getattr(request.app.state, "model_governance", None)
    credentials = getattr(request.app.state, "model_credentials", None)
    if not isinstance(metadata, ModelGovernanceService) or not isinstance(
        credentials, ModelCredentialService
    ):
        raise HTTPException(503)
    try:
        return ModelDeletionService(metadata, credentials).delete(identity, body, actor, uuid4())
    except CredentialError as error:
        raise MetadataError(error.code) from error


@router.post("/v1/model-registry/{identity}/disable", response_model=MetadataRecord)
def disable(identity: UUID, body: DisableModel, service: Service, actor: Actor) -> MetadataRecord:
    return service.disable(identity, body.expected_revision, body.reason, actor, uuid4())


@router.post("/v1/model-registry/{identity}/enable", response_model=MetadataRecord)
def enable(identity: UUID, body: EnableModel, service: Service, actor: Actor) -> MetadataRecord:
    return service.enable(identity, body.expected_revision, body.reason, actor, uuid4())


@router.get("/v1/model-policies", response_model=MetadataPage)
def policies(
    service: Service,
    actor: Actor,
    limit: Limit = 50,
    offset: Offset = 0,
    pool: Literal["platform_ai", "agent_runtime"] | None = None,
    agent_id: UUID | None = None,
) -> MetadataPage:
    return service.page("policy", actor, uuid4(), limit, offset, pool=pool, agent_id=agent_id)


@router.post("/v1/model-policies", response_model=MetadataRecord, status_code=201)
def create_policy(body: CreatePolicy, service: Service, actor: Actor) -> MetadataRecord:
    return service.save(body.configuration, body.reason, actor, uuid4())


@router.get("/v1/model-policies/{identity}", response_model=MetadataRecord)
def policy(identity: UUID, service: Service, actor: Actor) -> MetadataRecord:
    return service.get("policy", identity, actor, uuid4())


@router.put("/v1/model-policies/{identity}", response_model=MetadataRecord)
def update_policy(
    identity: UUID, body: UpdatePolicy, service: Service, actor: Actor
) -> MetadataRecord:
    return service.save(
        body.configuration, body.reason, actor, uuid4(), identity, body.expected_revision
    )


@router.get("/v1/model-policies/{identity}/revisions", response_model=MetadataPage)
def policy_history(
    identity: UUID, service: Service, actor: Actor, limit: Limit = 50, offset: Offset = 0
) -> MetadataPage:
    return service.history("policy", identity, actor, uuid4(), limit, offset)


@router.get("/v1/model-policies/{identity}/revisions/{revision}", response_model=MetadataRecord)
def policy_revision(
    identity: UUID, revision: int, service: Service, actor: Actor
) -> MetadataRecord:
    return service.get("policy", identity, actor, uuid4(), revision)


@router.get(
    "/v1/model-policies/{identity}/revisions/{revision}/execution",
    response_model=ModelExecutionRead,
)
def execution_projection(
    identity: UUID, revision: int, request: Request, service: Service, actor: Actor
) -> ModelExecutionRead:
    from agent_platform_api.provider_execution.governed_agent import GovernedAgentPolicyResolver

    row = service.get("policy", identity, actor, uuid4(), revision)
    assert isinstance(row.configuration, PolicyConfiguration)
    resolver = getattr(request.app.state, "governed_agent_policy_resolver", None)
    bound = (
        (lambda reference: resolver(reference) is not None)
        if isinstance(resolver, GovernedAgentPolicyResolver)
        else None
    )
    return execution_read(
        service.repository.dsn,
        service.repository,
        ResourceReference(resource_id=identity, version=str(row.selected_revision)),
        row.configuration,
        bound,
    )


@router.get(
    "/v1/model-policies/{identity}/constraint-projection", response_model=ConstraintProjection
)
def projection(identity: UUID, service: Service, actor: Actor) -> ConstraintProjection:
    return service.projection(identity, actor, uuid4())


@router.get("/v1/model-defaults", response_model=PurposeDefaults)
def purpose_defaults(service: Service, actor: Actor) -> PurposeDefaults:
    return service.defaults(actor, uuid4())


@router.put("/v1/model-defaults/{purpose}", response_model=PurposeDefaultItem)
def update_purpose_default(
    purpose: Purpose, body: UpdatePurposeDefault, service: Service, actor: Actor
) -> PurposeDefaultItem:
    return service.save_default(purpose, body.registry_id, body.expected_revision, actor, uuid4())


async def metadata_error(_request: Request, error: Exception) -> JSONResponse:
    code = str(error) if isinstance(error, MetadataError) else "metadata_unavailable"
    return JSONResponse(
        status_code=503
        if code == "model_enable_migration_required"
        else 404
        if code.endswith("_not_found")
        else 409,
        content={"code": code, "detail": "Model metadata operation rejected."},
    )
