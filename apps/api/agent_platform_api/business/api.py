from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.tenancy import catalog_tenant

from .application import ModelingApplication
from .domain import Blueprint, Business, Definition, ResourceKind, Revision
from .errors import BusinessNotFound, ModelingError, RevisionConflict
from .proposals import Interview, Proposal
from .readiness import Dependency, Readiness, references
from .resources import Resolution
from .service import ExecutableCheck, ModelingService
from .version import BusinessVersion

router = APIRouter(prefix="/v1/businesses", tags=["business-modeling"])


class CreateBusiness(Definition):
    blueprint: Blueprint


class RevisionRequest(Definition):
    expected_revision: int = Field(ge=1, strict=True)


class SaveDraft(RevisionRequest):
    blueprint: Blueprint


class ProposeChange(RevisionRequest):
    interview: Interview


class BindResource(RevisionRequest):
    requirement_id: UUID
    resource_id: UUID
    version: str = Field(min_length=1, max_length=200)


def get_modeling(request: Request) -> ModelingApplication:
    access = get_access(request)
    service = getattr(request.app.state, "modeling_service", None)
    if not isinstance(service, ModelingService):
        raise HTTPException(503, "modeling service is not configured")
    return ModelingApplication(access, service)


ModelingDependency = Annotated[ModelingApplication, Depends(get_modeling)]


@router.post("", status_code=201, response_model=Business)
def create_business(body: CreateBusiness, app: ModelingDependency) -> Business:
    return app.perform(
        "create",
        None,
        lambda actor, trace: app.service.create(
            body.blueprint,
            actor_id=actor,
            trace_id=trace,
        ),
    )


@router.get("", response_model=tuple[Business, ...])
def list_businesses(
    app: ModelingDependency,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[Business, ...]:
    return app.list_businesses(limit, offset)


@router.get("/{business_id}", response_model=Business)
@router.get("/{business_id}/draft", response_model=Business)
def get_business(business_id: UUID, app: ModelingDependency) -> Business:
    return app.perform("read", business_id, lambda _actor, _trace: app.service.get(business_id))


@router.put("/{business_id}/draft", response_model=Business)
def save_draft(business_id: UUID, body: SaveDraft, app: ModelingDependency) -> Business:
    return app.perform(
        "update",
        business_id,
        lambda actor, trace: app.service.save(
            business_id,
            body.expected_revision,
            body.blueprint,
            actor_id=actor,
            trace_id=trace,
        ),
    )


@router.get("/{business_id}/revisions", response_model=tuple[Revision, ...])
def revisions(business_id: UUID, app: ModelingDependency) -> tuple[Revision, ...]:
    return app.perform("read", business_id, lambda _actor, _trace: app.service.history(business_id))


@router.post("/{business_id}/proposals", status_code=201, response_model=Proposal)
def propose(business_id: UUID, body: ProposeChange, app: ModelingDependency) -> Proposal:
    return app.perform(
        "propose",
        business_id,
        lambda actor, trace: app.service.propose(
            business_id,
            body.expected_revision,
            body.interview,
            actor_id=actor,
            trace_id=trace,
        ),
    )


@router.get("/{business_id}/proposals/{proposal_id}", response_model=Proposal)
def proposal(business_id: UUID, proposal_id: UUID, app: ModelingDependency) -> Proposal:
    return app.perform(
        "read",
        business_id,
        lambda _actor, _trace: app.service.get_proposal(business_id, proposal_id),
    )


@router.get("/{business_id}/proposals", response_model=tuple[Proposal, ...])
def proposals(business_id: UUID, app: ModelingDependency) -> tuple[Proposal, ...]:
    return app.perform(
        "read", business_id, lambda _actor, _trace: app.service.proposals(business_id)
    )


@router.post("/{business_id}/proposals/{proposal_id}/reject", response_model=Proposal)
def reject(business_id: UUID, proposal_id: UUID, app: ModelingDependency) -> Proposal:
    return app.perform(
        "confirm",
        business_id,
        lambda actor, trace: app.service.reject(
            business_id,
            proposal_id,
            actor_id=actor,
            trace_id=trace,
        ),
    )


@router.post("/{business_id}/proposals/{proposal_id}/confirm", response_model=Business)
def confirm(
    business_id: UUID,
    proposal_id: UUID,
    body: RevisionRequest,
    app: ModelingDependency,
) -> Business:
    return app.perform(
        "confirm",
        business_id,
        lambda actor, trace: app.service.confirm(
            business_id,
            proposal_id,
            body.expected_revision,
            actor_id=actor,
            trace_id=trace,
        ),
    )


@router.post("/{business_id}/bindings", response_model=Business)
def bind(business_id: UUID, body: BindResource, app: ModelingDependency) -> Business:
    return app.perform(
        "bind",
        business_id,
        lambda actor, trace: app.service.bind(
            business_id,
            body.expected_revision,
            body.requirement_id,
            body.resource_id,
            body.version,
            actor_id=actor,
            trace_id=trace,
        ),
    )


@router.get("/{business_id}/resources/{kind}", response_model=Resolution)
def search_resources(
    business_id: UUID,
    kind: ResourceKind,
    app: ModelingDependency,
    query: Annotated[str, Query(max_length=160)] = "",
) -> Resolution:
    def search(_actor: object, _trace: object) -> Resolution:
        with catalog_tenant(app.service.repository.business_tenant(business_id)):
            return app.service.resolver.search(kind, query)

    return app.perform("read", business_id, search)


@router.get("/{business_id}/readiness", response_model=Readiness)
def readiness(business_id: UUID, app: ModelingDependency) -> Readiness:
    return app.perform(
        "read", business_id, lambda _actor, _trace: app.service.readiness(business_id)
    )


@router.get("/{business_id}/executable-check", response_model=ExecutableCheck)
def executable_check(business_id: UUID, app: ModelingDependency) -> ExecutableCheck:
    return app.perform(
        "read", business_id, lambda _actor, _trace: app.service.executable_check(business_id)
    )


@router.get("/{business_id}/dependencies", response_model=tuple[Dependency, ...])
def dependencies(business_id: UUID, app: ModelingDependency) -> tuple[Dependency, ...]:
    return app.perform(
        "read",
        business_id,
        lambda _actor, _trace: references(app.service.get(business_id).blueprint),
    )


@router.post("/{business_id}/versions", status_code=201, response_model=BusinessVersion)
def freeze(business_id: UUID, body: RevisionRequest, app: ModelingDependency) -> BusinessVersion:
    return app.perform(
        "freeze",
        business_id,
        lambda actor, trace: app.service.freeze(
            business_id,
            body.expected_revision,
            actor_id=actor,
            trace_id=trace,
        ),
    )


@router.get("/{business_id}/versions", response_model=tuple[BusinessVersion, ...])
def versions(business_id: UUID, app: ModelingDependency) -> tuple[BusinessVersion, ...]:
    return app.perform(
        "read", business_id, lambda _actor, _trace: app.service.versions(business_id)
    )


@router.get("/{business_id}/versions/{version_id}", response_model=BusinessVersion)
def version(business_id: UUID, version_id: UUID, app: ModelingDependency) -> BusinessVersion:
    return app.perform(
        "read", business_id, lambda _actor, _trace: app.service.version(business_id, version_id)
    )


async def modeling_error(_request: Request, error: Exception) -> JSONResponse:
    if isinstance(error, RevisionConflict):
        return JSONResponse(
            status_code=409,
            content={
                "code": "draft_revision_conflict",
                "expected_revision": error.expected,
                "current_revision": error.actual,
            },
        )
    if isinstance(error, BusinessNotFound):
        return JSONResponse(status_code=404, content={"code": "business_resource_not_found"})
    if isinstance(error, ModelingError):
        content: dict[str, object] = {"code": str(error)}
        if error.problems:
            content["problems"] = [problem.model_dump(mode="json") for problem in error.problems]
        return JSONResponse(status_code=422, content=content)
    return JSONResponse(status_code=503, content={"code": "modeling_unavailable"})
