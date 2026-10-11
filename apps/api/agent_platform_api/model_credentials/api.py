"""Opt-in TEST credential routes; authentication and dispatch remain separate boundaries."""

import json
import math
from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.concurrency import run_in_threadpool

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessConflictError, AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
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

from .domain import (
    ConnectionTest,
    CredentialError,
    CredentialState,
    ProvisionCredential,
    RequestConnectionTest,
    RevokeCredential,
)
from .service import ModelCredentialService

MAX_REQUEST_BYTES = 16_384
_PRIVATE_HEADERS = {"Cache-Control": "no-store", "Pragma": "no-cache"}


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
    # Always apply the credential read/test owner boundary, even when not configured.
    await run_in_threadpool(service.state, identity, actor, uuid4())
    probe = getattr(request.app.state, "manual_connection_probe", None)
    if not isinstance(probe, ManualConnectionProbe):
        raise CredentialError("connection_test_unconfigured")
    offer = await run_in_threadpool(probe.offer, identity, actor, uuid4())
    return ConnectionProbeQuote(
        offer=offer, offer_hash=snapshot_hash(offer.model_dump(mode="json"))
    )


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
