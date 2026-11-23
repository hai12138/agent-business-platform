from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.api import ModelingDependency
from agent_platform_api.business.domain import Definition
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.runtime.domain import CommandReceipt

from .action_intents import ActionInput, ActionIntent
from .capability_queries import BusinessCapabilityQueries
from .composition import PublicationServices
from .errors import PublicationError
from .publication import (
    CapabilityMapping,
    PublicationCandidate,
    PublicationTest,
    QueryInput,
    TestPublication,
)
from .publication_action_tests import PublicationActionTests
from .publication_catalogue import BusinessPublicationCatalogue, PublicationCatalogueItem
from .publication_query_tests import EnterpriseTestReceipt, PublicationQueryTests

router = APIRouter(prefix="/v1/business-capability-publications", tags=["business-publication"])


class TestQueryRequest(QueryInput):
    """No client-supplied evidence, authority, target facts or success flag."""

    request_id: UUID | None = None


def query_tests(services: PublicationServices) -> PublicationQueryTests:
    testing = services.testing
    if testing.capabilities is None:
        raise HTTPException(503, "capability runtime is not configured")
    queries = BusinessCapabilityQueries(
        services.publications, testing.queries, testing.authorization
    )
    queries.attach_capabilities(testing.capabilities)
    dsn = getattr(services.publications.repository, "_dsn")  # noqa: B009
    return PublicationQueryTests(services.publications, queries, PostgresInvocationRepository(dsn))


def action_tests(services: PublicationServices) -> PublicationActionTests:
    tests = query_tests(services)
    return PublicationActionTests(tests.publications, tests.queries, tests.invocations)


class PublicationConfirmation(Definition):
    confirmed: Literal[True]


class ActionEvidenceRequest(Definition):
    """Evidence is resolved server-side; no receipt, actor or result may be supplied."""


def get_services(request: Request) -> PublicationServices:
    get_access(request)
    services = getattr(request.app.state, "publication_services", None)
    if not isinstance(services, PublicationServices):
        raise HTTPException(503, "publication service is not configured")
    return services


def get_subject(request: Request) -> Subject:
    return get_access(request).current_subject()


Services = Annotated[PublicationServices, Depends(get_services)]
Actor = Annotated[Subject, Depends(get_subject)]


@router.get("", response_model=tuple[PublicationCatalogueItem, ...])
def catalogue(
    services: Services,
    modeling: ModelingDependency,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    business_id: UUID | None = None,
    business_version_id: UUID | None = None,
) -> tuple[PublicationCatalogueItem, ...]:
    return BusinessPublicationCatalogue(services.publications, modeling).list(
        limit=limit, offset=offset, business_id=business_id, version_id=business_version_id
    )


@router.post("/candidates", response_model=PublicationCandidate, status_code=201)
def prepare(body: CapabilityMapping, services: Services, actor: Actor) -> PublicationCandidate:
    return services.publications.prepare(body, subject=actor, trace_id=uuid4())


@router.get("/candidates/{candidate_id}", response_model=PublicationCandidate)
def candidate(candidate_id: UUID, services: Services, actor: Actor) -> PublicationCandidate:
    return services.publications.read_candidate(candidate_id, subject=actor, trace_id=uuid4())


@router.post(
    "/candidates/{candidate_id}/tests",
    response_model=PublicationTest | EnterpriseTestReceipt,
    status_code=201,
)
def test_query(
    candidate_id: UUID,
    body: TestQueryRequest,
    services: Services,
    actor: Actor,
    response: Response,
) -> PublicationTest | EnterpriseTestReceipt:
    with services.publications.repository.transaction():
        operation = services.publications.repository.candidate(candidate_id).mapping.operation
    if operation == "enterprise_query":
        if body.request_id is None:
            raise PublicationError("test_request_id_required")
        response.status_code = 202
        return query_tests(services).submit(
            candidate_id, dict(body.fields), body.request_id, subject=actor, trace_id=uuid4()
        )
    if operation == "enterprise_action":
        if body.request_id is None:
            raise PublicationError("test_request_id_required")
        response.status_code = 202
        return action_tests(services).submit(
            candidate_id, dict(body.fields), body.request_id, subject=actor, trace_id=uuid4()
        )
    return services.testing.query(
        candidate_id,
        QueryInput(target_id=body.target_id, after_id=body.after_id, fields=body.fields),
        subject=actor,
        trace_id=uuid4(),
    )


@router.get(
    "/candidates/{candidate_id}/test-requests/{request_id}", response_model=EnterpriseTestReceipt
)
def test_request(
    candidate_id: UUID, request_id: UUID, services: Services, actor: Actor
) -> EnterpriseTestReceipt:
    with services.publications.repository.transaction():
        operation = services.publications.repository.candidate(candidate_id).mapping.operation
    reader = action_tests(services) if operation == "enterprise_action" else query_tests(services)
    return reader.read(candidate_id, request_id, subject=actor, trace_id=uuid4())


@router.post("/candidates/{candidate_id}/publish", response_model=TestPublication, status_code=201)
def publish(
    candidate_id: UUID, body: PublicationConfirmation, services: Services, actor: Actor
) -> TestPublication:
    return services.publications.publish(candidate_id, subject=actor, trace_id=uuid4())


@router.post(
    "/candidates/{candidate_id}/action-tests", response_model=ActionIntent, status_code=202
)
def test_action(
    candidate_id: UUID, body: ActionInput, services: Services, actor: Actor
) -> ActionIntent:
    return services.actions.enqueue_test(candidate_id, body, subject=actor, trace_id=uuid4())


@router.get("/action-tests/{intent_id}", response_model=CommandReceipt)
def action_test(intent_id: UUID, services: Services, actor: Actor) -> CommandReceipt:
    return services.actions.read(intent_id, subject=actor, trace_id=uuid4())


@router.post("/action-tests/{intent_id}/evidence", response_model=PublicationTest, status_code=201)
def action_evidence(
    intent_id: UUID, body: ActionEvidenceRequest, services: Services, actor: Actor
) -> PublicationTest:
    return services.action_testing.record(intent_id, subject=actor, trace_id=uuid4())


@router.get("/{publication_id}", response_model=TestPublication)
def publication(publication_id: UUID, services: Services, actor: Actor) -> TestPublication:
    return services.publications.read(publication_id, subject=actor, trace_id=uuid4())


@router.post("/{publication_id}/disable", response_model=TestPublication)
def disable(
    publication_id: UUID, body: PublicationConfirmation, services: Services, actor: Actor
) -> TestPublication:
    return services.publications.disable(publication_id, subject=actor, trace_id=uuid4())


async def publication_error(_request: Request, error: Exception) -> JSONResponse:
    code = str(error) if isinstance(error, PublicationError) else "publication_unavailable"
    return JSONResponse(
        status_code=404 if code.endswith("_not_found") else 409,
        content={"code": code, "detail": "Publication operation rejected."},
    )
