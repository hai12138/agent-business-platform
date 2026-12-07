"""G3 additive finite /2 surface. No request or default app can install a trusted issuer."""

import logging
from collections.abc import Callable, Coroutine
from typing import Annotated, Any, Literal, Self
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import Field, SerializerFunctionWrapHandler, model_serializer, model_validator

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.models import ContractModel
from agent_platform_api.content_provider.domain import BrokerError
from agent_platform_api.content_provider.g_domain import BudgetOffer
from agent_platform_api.content_provider.security_waiver import SecurityCheck

from .api import Actor, Service
from .domain import ContentError
from .live_contracts import Blocker, RetrieveLive
from .live_domain import LiveQualification
from .live_publication import LivePublicationService
from .live_publication_domain import (
    PreparePublication,
    ProcessLive,
    PublicationReceipt,
    PublicationSummaryV2,
    PublishReport,
    RequirementPage,
    RetrieveBudgeted,
    VerifyProcess,
)
from .live_v2_service import LiveV2Service
from .processing import Status

V2Blocker = (
    Blocker
    | Literal[
        "live_business_requirements_unavailable",
        "live_validation_unavailable",
        "live_pending_command",
    ]
)

logger = logging.getLogger(__name__)


class SecurityAcceptance(ContractModel):
    environment: Literal["TEST"] = "TEST"
    disposition: Literal["accepted_test_only"] = "accepted_test_only"
    finding_status: Literal["OPEN"] = "OPEN"
    open_findings: int = Field(ge=1, le=10000, strict=True)
    decision_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    scan_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    waived_checks: tuple[SecurityCheck, ...] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def closed_acceptance(self) -> Self:
        if (
            self.decision_digest == self.scan_digest
            or len(set(self.waived_checks)) != len(self.waived_checks)
            or "no_unresolved_security_gate" not in self.waived_checks
        ):
            raise ValueError("invalid_security_acceptance")
        return self


def _security_acceptance(
    qualification: LiveQualification,
    *,
    asset: UUID,
    generation: UUID,
    revision: int,
    source_digest: str,
) -> SecurityAcceptance | None:
    material = qualification.material
    if (
        material.asset_id,
        material.generation_id,
        material.source_revision,
        material.source_digest,
    ) != (asset, generation, revision, source_digest):
        raise ContentError("live_qualification_unavailable")
    waiver = material.security_waiver
    if waiver is None:
        return None
    # A publication qualification belongs to its publisher, while this exact retained
    # material carries the producer's acceptance. Display does not transfer either role.
    waiver.require_scope(
        actor_id=waiver.actor_id,
        asset_id=asset,
        generation_id=generation,
        source_digest=source_digest,
        configuration_digest=material.configuration_digest,
        engine_instance=waiver.engine_instance,
        engine_artifact=material.profile.reference(),
    )
    return SecurityAcceptance.model_validate(
        {name: getattr(waiver, name) for name in SecurityAcceptance.model_fields}
    )


class LiveCapabilitiesV2(ContractModel):
    schema_version: Literal["content-live/2"] = "content-live/2"
    asset_id: UUID
    environment: Literal["TEST"] = "TEST"
    generation_id: UUID | None
    source_revision: int = Field(ge=1, strict=True)
    processing_state: Status | None
    process_allowed: bool
    verify_process_allowed: bool
    retrieve_allowed: bool
    prepare_publication_allowed: bool
    publish_allowed: bool
    blockers: tuple[V2Blocker, ...]
    current_publication: PublicationSummaryV2 | None
    security_acceptance: SecurityAcceptance | None = None

    @model_serializer(mode="wrap")
    def unchanged_legacy_shape(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if self.security_acceptance is None:
            data.pop("security_acceptance", None)
        return data


class LiveV2Route(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            allowed = (
                {"limit", "offset"}
                if request.method == "GET"
                and request.url.path.endswith("/publication-requirements")
                else {"generation_id"}
                if request.method == "GET" and request.url.path.endswith("/capabilities")
                else set()
            )
            if set(request.query_params) - allowed or any(
                len(request.query_params.getlist(k)) != 1 for k in request.query_params
            ):
                return JSONResponse(status_code=422, content={"code": "invalid_content_query"})
            try:
                response = await original(request)
            except BrokerError as error:
                logger.warning(
                    "live knowledge request refused: %s %s", request.url.path.rsplit("/", 1)[-1],
                    str(error)[:80], exc_info=True,
                )  # fmt: skip
                response = JSONResponse(
                    status_code=409, content={"code": "live_execution_unavailable"}
                )
            except RequestValidationError:
                response = JSONResponse(status_code=422, content={"code": "invalid_content_input"})
            response.headers["Cache-Control"] = "no-store"
            return response

        return handler


router = APIRouter(tags=["content-live-v2-test"], route_class=LiveV2Route)
BASE = "/v1/knowledge-assets/{asset_id}/live-v2"


def get_v2(request: Request) -> LivePublicationService:
    get_access(request)
    service = getattr(request.app.state, "content_live_v2_service", None)
    if not isinstance(service, LivePublicationService):
        raise HTTPException(503, "live knowledge unavailable")
    return service


V2Service = Annotated[LivePublicationService, Depends(get_v2)]


@router.get(BASE + "/capabilities", response_model=LiveCapabilitiesV2)
def capabilities(
    asset_id: UUID,
    request: Request,
    content: Service,
    actor: Actor,
    generation_id: UUID | None = None,
) -> LiveCapabilitiesV2:
    service = getattr(request.app.state, "content_live_v2_service", None)
    trace = uuid4()
    with content.repository.transaction():
        current = content.asset(asset_id, actor, trace)
        if current.environment != "TEST" or current.disabled:
            raise ContentError("live_knowledge_test_only")
        if not isinstance(service, LivePublicationService):
            return LiveCapabilitiesV2(
                asset_id=asset_id,
                generation_id=None,
                source_revision=current.revision,
                processing_state=None,
                process_allowed=False,
                verify_process_allowed=False,
                retrieve_allowed=False,
                prepare_publication_allowed=False,
                publish_allowed=False,
                blockers=("live_unconfigured",),
                current_publication=None,
            )
        base = (
            service.commands.capabilities(asset_id, actor, trace, generation_id=generation_id)
            if generation_id is not None
            else service.commands.capabilities(asset_id, actor, trace)
        )
        blockers: list[V2Blocker] = list(base.blockers)
        summary = None
        security = None
        publication_security_checked = False
        if base.current_publication is not None:
            report = service.repository.publication_report(base.current_publication.id)
            summary = PublicationSummaryV2(
                **base.current_publication.model_dump(),
                report_id=report[0] if report else None,
                report_digest=report[1] if report else None,
            )
            publication = service.repository.current_publication(asset_id, current.revision)
            if (
                publication is None
                or publication.id != base.current_publication.id
                or publication.asset_id != asset_id
                or publication.source_revision != current.revision
                or publication.generation_id != base.current_publication.generation_id
                or publication.source_digest != base.current_publication.source_digest
                or (
                    generation_id is None
                    and base.generation_id not in (None, publication.generation_id)
                )
            ):
                raise ContentError("live_publication_unavailable")
            qualification = service.repository.qualification_history(publication.qualification)
            security = _security_acceptance(
                qualification,
                asset=asset_id,
                generation=publication.generation_id,
                revision=publication.source_revision,
                source_digest=publication.source_digest,
            )
            publication_security_checked = True
        prepare = base.publish_allowed
        if prepare and base.generation_id is not None:
            try:
                record = service.commands._publication_scope(
                    asset_id, base.generation_id, actor, trace
                )
                completion = service.repository.completion(record.id)
                qualification = service.repository.qualification(
                    completion.material.qualification.id
                )
                producer = Subject(id=qualification.actor_id, kind=SubjectKind.HUMAN)
                service.validation.completed_validation(
                    record, completion, qualification, producer, trace
                )
            except (ContentError, AccessDeniedError, BrokerError):
                prepare = False
                blockers.append("live_validation_unavailable")
            else:
                prepared_security = _security_acceptance(
                    qualification,
                    asset=asset_id,
                    generation=record.id,
                    revision=record.source_revision,
                    source_digest=record.source_digest,
                )
                if publication_security_checked and security != prepared_security:
                    raise ContentError("live_security_acceptance_mismatch")
                security = prepared_security
        try:
            service.repository.require_no_pending(asset_id, actor.id)
        except ContentError:
            prepare = False
            blockers.append("live_pending_command")
        process = verify = False
        if (
            isinstance(service, LiveV2Service)
            and base.generation_id is not None
            and "live_pending_command" not in blockers
        ):
            try:
                record = service.live._authorize(asset_id, base.generation_id, actor, trace)
                state = service.state(record.id)
                process = state is None or (state.state == "blocked" and state.attempt == 0)
                verify = state is not None and state.state == "pending_verification"
            except (ContentError, AccessDeniedError, BrokerError):
                pass
        return LiveCapabilitiesV2(
            process_allowed=process,
            verify_process_allowed=verify,
            asset_id=asset_id,
            generation_id=base.generation_id,
            source_revision=current.revision,
            processing_state=base.processing_state,
            retrieve_allowed=base.retrieve_allowed and "live_pending_command" not in blockers,
            prepare_publication_allowed=prepare,
            publish_allowed=prepare,
            blockers=tuple(dict.fromkeys(blockers)),
            current_publication=summary,
            security_acceptance=security,
        )


@router.get(BASE + "/publication-requirements", response_model=RequirementPage)
def requirements(
    asset_id: UUID,
    service: V2Service,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RequirementPage:
    trace = uuid4()
    with service.content.repository.transaction():
        service.commands._asset(asset_id, actor, trace)
        service.content.require(actor, "knowledge_asset", "publish", asset_id, "TEST", trace)
        return service.requirements.page(actor, trace, limit, offset)


@router.post(BASE + "/commands", response_model=PublicationReceipt, status_code=202)
def command(
    asset_id: UUID,
    body: Annotated[
        PreparePublication | PublishReport | ProcessLive | VerifyProcess | RetrieveBudgeted,
        Field(discriminator="operation"),
    ],
    service: V2Service,
    actor: Actor,
) -> PublicationReceipt:
    if not isinstance(body, (PreparePublication, PublishReport)) and not isinstance(
        service, LiveV2Service
    ):
        raise ContentError("live_execution_unavailable", 503)
    result = service.accept(asset_id, body, actor, uuid4())  # type: ignore[arg-type]
    if result.status == "accepted":
        service.launch(result.id)
    return result


@router.get(BASE + "/command-receipts/{key}", response_model=PublicationReceipt)
def receipt(asset_id: UUID, key: UUID, service: V2Service, actor: Actor) -> PublicationReceipt:
    return service.receipt(asset_id, key, actor, uuid4())


class QueryBudgetRequest(ContractModel):
    generation_id: UUID
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(ge=1, le=20, strict=True)
    idempotency_key: UUID


class ProcessBudgetRequest(ContractModel):
    generation_id: UUID
    expected_revision: int = Field(ge=1, strict=True)
    idempotency_key: UUID


class BudgetResponse(ContractModel):
    offer: BudgetOffer
    offer_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


@router.post(BASE + "/budget-offer", response_model=BudgetResponse)
def query_budget(
    asset_id: UUID, body: QueryBudgetRequest, service: V2Service, actor: Actor
) -> BudgetResponse:
    if not isinstance(service, LiveV2Service):
        raise ContentError("live_execution_unavailable", 503)
    offer = service.query_offer(
        asset_id, RetrieveLive(operation="retrieve", **body.model_dump()), actor, uuid4()
    )
    return BudgetResponse(offer=offer, offer_digest=offer.digest())


@router.post(BASE + "/process-budget-offer", response_model=BudgetResponse)
def process_budget(
    asset_id: UUID, body: ProcessBudgetRequest, service: V2Service, actor: Actor
) -> BudgetResponse:
    if not isinstance(service, LiveV2Service):
        raise ContentError("live_execution_unavailable", 503)
    offer = service.process_offer(
        asset_id, body.generation_id, body.expected_revision, body.idempotency_key, actor, uuid4()
    )
    return BudgetResponse(offer=offer, offer_digest=offer.digest())
