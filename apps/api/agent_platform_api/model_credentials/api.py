"""Opt-in TEST credential routes; authentication and dispatch remain separate boundaries."""

import json
import logging
import math
from collections.abc import Callable, Coroutine
from threading import Thread
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.concurrency import run_in_threadpool

from agent_platform_api.analyst.domain import AnalystError
from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessConflictError, AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.errors import RevisionConflict
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_approvals.service import ModelApprovalService
from agent_platform_api.model_governance.domain import MetadataRecord
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.provider_execution.configured_model import (
    ConfiguredModelRuntime,
    ModelQualification,
)
from agent_platform_api.provider_execution.diagnostics import report_background_failure
from agent_platform_api.provider_execution.domain import ExecutionError
from agent_platform_api.provider_execution.manual_probe import ManualConnectionProbe
from agent_platform_api.provider_execution.probe_confirmation import (
    ConfirmConnectionProbe,
    ConnectionProbeQuote,
)
from agent_platform_api.provider_execution.readiness import (
    ProbeDiagnostics,
    ProbeReadiness,
    ProbeSetupInput,
    ProbeSetupPreview,
)

from .configuration import ModelConfigurationService, SaveConfiguration
from .domain import (
    ConnectionTest,
    CredentialError,
    CredentialRevealStatus,
    CredentialState,
    ProvisionCredential,
    RequestConnectionTest,
    RevealCredential,
    RevokeCredential,
)
from .service import ModelCredentialService

MAX_REQUEST_BYTES = 16_384
_PRIVATE_HEADERS = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


class CredentialApiError(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str


class _InputError(Exception):
    def __init__(self, status: int, code: str) -> None:
        self.status = status
        self.code = code


def _error(status: int, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": code}, headers=_PRIVATE_HEADERS)


def _content_length(request: Request) -> int | None:
    values = request.headers.getlist("content-length")
    if not values:
        return None
    if (
        len(values) != 1
        or len(values[0]) > 6
        or not values[0].isascii()
        or not values[0].isdecimal()
    ):
        raise _InputError(422, "invalid_credential_input")
    length = int(values[0])
    if length > MAX_REQUEST_BYTES:
        raise _InputError(413, "credential_request_too_large")
    return length


def _headers(request: Request) -> None:
    # ASGI scheme is supplied by the trusted server/ingress, never a forwarded header here.
    # This is an accidental-cleartext guard, not certificate or proxy-trust verification.
    if request.scope.get("scheme") != "https":
        raise _InputError(400, "credential_https_required")
    # Inspect raw presence: never parse or echo arbitrary query keys or values.
    if request.scope.get("query_string", b""):
        raise _InputError(422, "unknown_credential_query")
    _content_length(request)
    if request.headers.getlist("content-encoding"):
        raise _InputError(415, "unsupported_credential_content_type")
    if request.method == "POST":
        values = request.headers.getlist("content-type")
        if len(values) != 1 or len(values[0]) > 128:
            raise _InputError(415, "unsupported_credential_content_type")
        parts = [part.strip().lower() for part in values[0].split(";")]
        if parts not in (["application/json"], ["application/json", "charset=utf-8"]):
            raise _InputError(415, "unsupported_credential_content_type")


async def _body(request: Request) -> bytes:
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > MAX_REQUEST_BYTES:
            raise _InputError(413, "credential_request_too_large")
        body.extend(part)
    declared = _content_length(request)
    if declared is not None and declared != len(body):
        raise _InputError(422, "invalid_credential_input")
    return bytes(body)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("nonfinite_json_number")
    return parsed


def _reject_constant(_value: str) -> None:
    raise ValueError("nonstandard_json_constant")


async def _command[T: BaseModel](request: Request, model: type[T]) -> T:
    raw = await _body(request)
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
        if not isinstance(value, dict):
            raise ValueError("object_required")
        return model.model_validate(value)
    except (ValueError, RecursionError):
        # ValidationError subclasses ValueError. Never expose errors(), input or exception text.
        raise _InputError(422, "invalid_credential_input") from None


logger = logging.getLogger(__name__)


class CredentialRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                _headers(request)
                if request.method == "GET" and await _body(request):
                    raise _InputError(422, "invalid_credential_input")
                response = await original(request)
            except _InputError as error:
                response = _error(error.status, error.code)
            except AuthenticationError:
                response = _error(401, "authentication_required")
            except AccessDeniedError:
                response = _error(403, "access_denied")
            except AccessConflictError:
                response = _error(409, "access_conflict")
            except CredentialError as error:
                status = 409
                if error.code.endswith("_not_found"):
                    status = 404
                elif error.code.endswith("_denied"):
                    status = 403
                elif error.code.endswith("_unconfigured"):
                    status = 503
                response = _error(status, error.code)
            except RequestValidationError:
                response = _error(422, "invalid_credential_input")
            except HTTPException as error:
                # Headers/detail are not trusted safe output from a downstream dependency.
                codes = {401: "authentication_required", 403: "access_denied", 404: "not_found"}
                status = error.status_code if error.status_code in codes else 503
                response = _error(status, codes.get(status, "credential_service_unavailable"))
            except (ResponseValidationError, ValidationError):
                response = _error(503, "credential_service_unavailable")
            except Exception:
                # Adapter/storage errors must not reach generic traceback or request-body handlers.
                response = _error(503, "credential_service_unavailable")
            response.headers.update(_PRIVATE_HEADERS)
            return response

        return handler


router = APIRouter(
    prefix="/v1/model-registry",
    tags=["model-credentials-test"],
    route_class=CredentialRoute,
    responses={
        status: {"model": CredentialApiError}
        for status in (400, 401, 403, 404, 409, 413, 415, 422, 503)
    },
)


def get_subject(access: Annotated[AccessApplication, Depends(get_access)]) -> Subject:
    return access.current_subject()


Actor = Annotated[Subject, Depends(get_subject)]


def get_service(request: Request, _actor: Actor) -> ModelCredentialService:
    service = getattr(request.app.state, "model_credentials", None)
    if not isinstance(service, ModelCredentialService):
        raise HTTPException(503)
    return service


Service = Annotated[ModelCredentialService, Depends(get_service)]


def configuration_service(
    request: Request, credentials: ModelCredentialService
) -> ModelConfigurationService:
    metadata = getattr(request.app.state, "model_governance", None)
    if not isinstance(metadata, ModelGovernanceService):
        raise HTTPException(503)
    return ModelConfigurationService(metadata, credentials)


def _approve(
    request: Request, registry_id: UUID, actor: Subject, command: SaveConfiguration | None
) -> None:
    """Saving a model is its approval; a failure never fails the save (never raises)."""
    approvals = getattr(request.app.state, "model_approvals", None)
    if isinstance(approvals, ModelApprovalService):
        approvals.ensure_saved(registry_id, actor, uuid4(), command.pricing if command else None)


def _save_and_approve(
    request: Request,
    service: ModelCredentialService,
    identity: UUID | None,
    command: SaveConfiguration,
    actor: Subject,
) -> MetadataRecord:
    result = configuration_service(request, service).save(identity, command, actor, uuid4())
    _approve(request, result.id, actor, command)
    return result


@router.post(
    "/configuration",
    response_model=MetadataRecord,
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": SaveConfiguration.model_json_schema()}},
        }
    },
)
async def create_configuration(request: Request, actor: Actor, service: Service) -> MetadataRecord:
    command = await _command(request, SaveConfiguration)
    return await run_in_threadpool(_save_and_approve, request, service, None, command, actor)


@router.post(
    "/{identity}/configuration",
    response_model=MetadataRecord,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": SaveConfiguration.model_json_schema()}},
        }
    },
)
async def update_configuration(
    identity: UUID, request: Request, actor: Actor, service: Service
) -> MetadataRecord:
    command = await _command(request, SaveConfiguration)
    return await run_in_threadpool(_save_and_approve, request, service, identity, command, actor)


def get_probe_diagnostics(request: Request, service: Service) -> ProbeDiagnostics:
    from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

    from .repository import PostgresCredentialRepository

    repository = service.repository
    if not isinstance(repository, PostgresCredentialRepository):
        raise HTTPException(503, "diagnostics unavailable")
    probe = getattr(request.app.state, "manual_connection_probe", None)
    return ProbeDiagnostics(
        service,
        repository.models,
        PostgresEgressRepository(repository.dsn),
        probe if isinstance(probe, ManualConnectionProbe) else None,
    )


Diagnostics = Annotated[ProbeDiagnostics, Depends(get_probe_diagnostics)]


def _request_schema(model: type[BaseModel]) -> dict[str, Any]:
    return {
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": model.model_json_schema()}},
        }
    }


@router.get("/{identity}/credential", response_model=CredentialState)
async def credential(identity: UUID, actor: Actor, service: Service) -> CredentialState:
    return await run_in_threadpool(service.state, identity, actor, uuid4())


@router.get("/{identity}/credential/reveal-status", response_model=CredentialRevealStatus)
async def credential_reveal_status(
    identity: UUID, actor: Actor, service: Service
) -> CredentialRevealStatus:
    return await run_in_threadpool(service.reveal_status, identity, actor, uuid4())


@router.post("/{identity}/credential/reveal", openapi_extra=_request_schema(RevealCredential))
async def reveal_credential(
    identity: UUID, request: Request, actor: Actor, service: Service
) -> JSONResponse:
    command = await _command(request, RevealCredential)
    result = await run_in_threadpool(service.reveal, identity, command, actor, uuid4())
    # The only explicit plaintext serialization boundary; generic DTO dumps exclude it.
    return JSONResponse(
        content=result.model_dump(mode="json") | {"secret": result.secret.get_secret_value()},
        headers=_PRIVATE_HEADERS,
    )


@router.post(
    "/{identity}/credential",
    response_model=CredentialState,
    status_code=201,
    openapi_extra=_request_schema(ProvisionCredential),
)
async def provision(
    identity: UUID, request: Request, actor: Actor, service: Service
) -> CredentialState:
    command = await _command(request, ProvisionCredential)
    return await run_in_threadpool(service.provision, identity, command, actor, uuid4())


@router.post(
    "/{identity}/credential/revoke",
    response_model=CredentialState,
    openapi_extra=_request_schema(RevokeCredential),
)
async def revoke(
    identity: UUID, request: Request, actor: Actor, service: Service
) -> CredentialState:
    command = await _command(request, RevokeCredential)
    return await run_in_threadpool(service.revoke, identity, command, actor, uuid4())


@router.post(
    "/{identity}/connection-tests",
    response_model=ConnectionTest,
    status_code=202,
    openapi_extra=_request_schema(RequestConnectionTest),
)
async def request_connection_test(
    identity: UUID, request: Request, actor: Actor, service: Service
) -> ConnectionTest:
    command = await _command(request, RequestConnectionTest)
    return await run_in_threadpool(service.accept_test, identity, command, actor, uuid4())


@router.get("/{identity}/connection-tests/offer", response_model=ConnectionProbeQuote)
async def connection_probe_offer(
    identity: UUID, request: Request, actor: Actor, service: Service
) -> ConnectionProbeQuote:
    # Always apply the credential read/test authorization boundary, even when not configured.
    await run_in_threadpool(service.state, identity, actor, uuid4())
    probe = getattr(request.app.state, "manual_connection_probe", None)
    if not isinstance(probe, ManualConnectionProbe):
        raise CredentialError("connection_test_unconfigured")
    await run_in_threadpool(_approve, request, identity, actor, None)
    offer = await run_in_threadpool(probe.offer, identity, actor, uuid4())
    return ConnectionProbeQuote(
        offer=offer, offer_hash=snapshot_hash(offer.model_dump(mode="json"))
    )


@router.get("/{identity}/connection-tests/qualification", response_model=ModelQualification)
async def model_qualification(
    identity: UUID, request: Request, actor: Actor, service: Service
) -> ModelQualification:
    probe = getattr(request.app.state, "manual_connection_probe", None)
    if isinstance(probe, ConfiguredModelRuntime):
        return await run_in_threadpool(probe.qualification, identity, actor, uuid4())
    state = await run_in_threadpool(service.state, identity, actor, uuid4())
    return ModelQualification(
        registry_id=identity, registry_revision=state.registry_revision, credential=state
    )


def _log_refusal(stage: str, error: Exception) -> None:
    """Finite facts only (no ids of people or text): which check refused a model invocation."""
    decision = getattr(error, "decision", None)
    egress = getattr(error, "egress_code", None)
    detail = (
        f"{decision.action}:{decision.resource_type}:{decision.decision_code}"
        if decision is not None
        else (str(error)[:80] or type(error).__name__) + (f" egress={egress}" if egress else "")
    )
    logger.warning(
        "analyst_invoke_refused stage=%s kind=%s detail=%s", stage, type(error).__name__, detail
    )


class InvokeConfiguredModel(Definition):
    conversation_id: UUID
    turn_id: UUID


@router.post("/{identity}/connection-tests/invoke", status_code=202)
async def invoke_configured_model(
    identity: UUID, request: Request, actor: Actor, service: Service
) -> dict[str, str]:
    """Select exactly one existing accepted turn; never discover or scan historical work."""
    from contextvars import Context

    from agent_platform_api.analyst.application import AnalystApplication
    from agent_platform_api.analyst.provider_service import ProviderAnalystService

    command = await _command(request, InvokeConfiguredModel)
    probe = getattr(request.app.state, "manual_connection_probe", None)
    analyst = getattr(request.app.state, "analyst_application", None)
    if not isinstance(probe, ConfiguredModelRuntime) or not isinstance(analyst, AnalystApplication):
        raise CredentialError("connection_test_unconfigured")
    # Current API read enforces conversation owner and Business authority before acceptance.
    try:
        await run_in_threadpool(analyst.get_turn, command.conversation_id, command.turn_id)
    except (AnalystError, RevisionConflict):
        raise AccessConflictError() from None
    except AccessDeniedError as error:
        _log_refusal("read_turn", error)
        raise
    if not probe.slot.acquire(blocking=False):
        raise CredentialError("connection_test_busy")
    handed_off = False
    try:
        provider_analyst = ProviderAnalystService(analyst.service, probe.repository)
        trace = uuid4()
        try:
            await run_in_threadpool(
                probe.preflight_analyst,
                identity,
                command.conversation_id,
                command.turn_id,
                actor,
                trace,
                provider_analyst,
            )
        except (AnalystError, RevisionConflict):
            raise AccessConflictError() from None
        except AccessDeniedError as error:
            _log_refusal("preflight", error)
            raise
        except ExecutionError as error:
            _log_refusal("preflight", error)
            if str(error) == "provider_egress_denied":
                # Still a 403, with its own finite code so the page can say why.
                raise CredentialError("provider_egress_denied") from None
            raise AccessConflictError() from None

        def dispatch() -> None:
            try:
                probe.run_analyst(
                    identity,
                    command.conversation_id,
                    command.turn_id,
                    actor,
                    trace,
                    provider_analyst,
                    slot_owned=True,
                )
            except Exception as error:
                # Retained turn/accounting facts remain authoritative; never retry or log payloads.
                report_background_failure(error)

        previous_thread = probe.thread
        probe.thread = Thread(
            target=lambda: Context().run(dispatch), name="explicit-configured-model", daemon=True
        )
        try:
            probe.thread.start()
        except BaseException:
            probe.thread = previous_thread
            raise
        handed_off = True
    finally:
        if not handed_off:
            probe.slot.release()
    return {"conversation_id": str(command.conversation_id), "turn_id": str(command.turn_id)}


@router.post(
    "/{identity}/connection-tests/confirm",
    response_model=ConnectionTest,
    status_code=202,
    openapi_extra=_request_schema(ConfirmConnectionProbe),
)
async def confirm_connection_probe(
    identity: UUID, request: Request, actor: Actor, service: Service
) -> ConnectionTest:
    await run_in_threadpool(service.state, identity, actor, uuid4())
    command = await _command(request, ConfirmConnectionProbe)
    await run_in_threadpool(_approve, request, identity, actor, None)
    probe = getattr(request.app.state, "manual_connection_probe", None)
    if not isinstance(probe, ManualConnectionProbe):
        raise CredentialError("connection_test_unconfigured")
    return await run_in_threadpool(probe.confirm, identity, command, actor, uuid4())


@router.get("/{identity}/connection-tests/readiness", response_model=ProbeReadiness)
async def connection_probe_readiness(
    identity: UUID, actor: Actor, diagnostics: Diagnostics
) -> ProbeReadiness:
    return await run_in_threadpool(diagnostics.read, identity, actor)


@router.post(
    "/{identity}/connection-tests/setup-preview",
    response_model=ProbeSetupPreview,
    openapi_extra=_request_schema(ProbeSetupInput),
)
async def connection_probe_setup_preview(
    identity: UUID,
    request: Request,
    actor: Actor,
    diagnostics: Diagnostics,
    access: Annotated[AccessApplication, Depends(get_access)],
) -> ProbeSetupPreview:
    access.require(Operation("access", "installation_admin"))
    command = await _command(request, ProbeSetupInput)
    return await run_in_threadpool(diagnostics.preview, identity, command, actor)


@router.get("/{identity}/connection-tests/{test_id}", response_model=ConnectionTest)
async def connection_test(
    identity: UUID, test_id: UUID, actor: Actor, service: Service
) -> ConnectionTest:
    return await run_in_threadpool(service.get_test, identity, test_id, actor, uuid4())
