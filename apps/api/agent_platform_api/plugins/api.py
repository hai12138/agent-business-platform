from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject

from .calendar_adapter import CalendarError
from .calendar_domain import CalendarCalculation, CalendarResult
from .domain import (
    CreateManifest,
    DisableManifest,
    ManifestPage,
    ManifestReceipt,
    ManifestRecord,
    Operation,
    PluginError,
    PublishedManifest,
    PublishManifest,
    UpdateManifest,
)
from .service import PluginService


class PluginRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            allowed = (
                {"limit", "offset"}
                if request.method == "GET"
                and (
                    request.url.path == "/v1/plugin-manifests"
                    or request.url.path.endswith("/revisions")
                )
                else set()
            )
            if set(request.query_params) - allowed or any(
                len(request.query_params.getlist(key)) != 1 for key in request.query_params
            ):
                return JSONResponse(status_code=422, content={"code": "invalid_plugin_query"})
            try:
                return await original(request)
            except RequestValidationError:
                return JSONResponse(status_code=422, content={"code": "invalid_plugin_input"})

        return handler


router = APIRouter(tags=["generic-plugins"], route_class=PluginRoute)


def get_service(request: Request) -> PluginService:
    get_access(request)
    service = getattr(request.app.state, "plugin_service", None)
    if not isinstance(service, PluginService):
        raise HTTPException(503, "plugin service is not configured")
    return service


def get_subject(request: Request) -> Subject:
    return get_access(request).current_subject()


Service = Annotated[PluginService, Depends(get_service)]
Actor = Annotated[Subject, Depends(get_subject)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=10000)]
Version = Annotated[str, Path(pattern=r"^(?:[1-9][0-9]{0,8}|1000000000)$")]


@router.get("/v1/plugin-manifests", response_model=ManifestPage)
def manifests(
    service: Service, actor: Actor, limit: Limit = 50, offset: Offset = 0
) -> ManifestPage:
    return service.page(actor, uuid4(), limit, offset)


@router.post("/v1/plugin-manifests", response_model=ManifestReceipt, status_code=201)
def create(body: CreateManifest, service: Service, actor: Actor) -> ManifestReceipt:
    return service.command("create", body, actor, uuid4())


@router.get("/v1/plugin-manifests/{identity}", response_model=ManifestRecord)
def manifest(identity: UUID, service: Service, actor: Actor) -> ManifestRecord:
    return service.get(identity, actor, uuid4())


@router.get("/v1/plugin-manifests/{identity}/revisions", response_model=ManifestPage)
def history(
    identity: UUID, service: Service, actor: Actor, limit: Limit = 50, offset: Offset = 0
) -> ManifestPage:
    return service.page(actor, uuid4(), limit, offset, identity)


@router.get("/v1/plugin-manifests/{identity}/revisions/{revision}", response_model=ManifestRecord)
def historical(identity: UUID, revision: Version, service: Service, actor: Actor) -> ManifestRecord:
    return service.get(identity, actor, uuid4(), int(revision))


@router.post("/v1/plugin-manifests/{identity}/revisions", response_model=ManifestReceipt)
def update(identity: UUID, body: UpdateManifest, service: Service, actor: Actor) -> ManifestReceipt:
    return service.command("update", body, actor, uuid4(), identity)


@router.post("/v1/plugin-manifests/{identity}/versions", response_model=ManifestReceipt)
def publish(
    identity: UUID, body: PublishManifest, service: Service, actor: Actor
) -> ManifestReceipt:
    return service.command("publish", body, actor, uuid4(), identity)


@router.get("/v1/plugin-manifests/{identity}/versions/{version}", response_model=PublishedManifest)
def published(
    identity: UUID, version: Version, service: Service, actor: Actor
) -> PublishedManifest:
    return service.published(identity, int(version), actor, uuid4())


@router.post("/v1/plugin-manifests/{identity}/availability", response_model=ManifestReceipt)
def disable(
    identity: UUID, body: DisableManifest, service: Service, actor: Actor
) -> ManifestReceipt:
    return service.command("disable", body, actor, uuid4(), identity)


@router.get(
    "/v1/plugin-manifests/{identity}/receipts/{operation}/{key}", response_model=ManifestReceipt
)
def receipt(
    identity: UUID, operation: Operation, key: UUID, service: Service, actor: Actor
) -> ManifestReceipt:
    return service.receipt(identity, operation, key, actor, uuid4())


async def plugin_error(_request: Request, error: Exception) -> JSONResponse:
    code = str(error) if isinstance(error, PluginError) else "plugin_unavailable"
    return JSONResponse(
        status_code=404 if code.endswith("_not_found") else 409, content={"code": code}
    )


@router.get("/v1/calendar-runtime")
def calendar_runtime(service: Service, actor: Actor) -> dict[str, object]:
    with service.repository.transaction():
        service.require(actor, "read", None, uuid4())
        if service.calendar is None:
            raise HTTPException(503, "calendar adapter is not configured")
        return {
            "profile": "opening-hours-working-time.v1",
            "timezone_snapshot": "pytz-2026.5",
            "timezones": sorted(service.calendar.timezone_files),
        }


@router.post(
    "/v1/plugin-manifests/{identity}/revisions/{revision}/calendar-preview",
    response_model=CalendarResult,
)
def calendar_preview(
    identity: UUID, revision: Version, body: CalendarCalculation, service: Service, actor: Actor,
) -> CalendarResult:
    with service.repository.transaction():
        record = service.get(identity, actor, uuid4(), int(revision))
        if record.disabled or record.configuration.calendar is None:
            raise HTTPException(409, "calendar is unavailable")
        if service.calendar is None:
            raise HTTPException(503, "calendar adapter is not configured")
        try:
            return service.calendar.calculate(record.configuration.calendar, body)
        except CalendarError as error:
            raise PluginError(str(error)) from error


@router.get("/v1/plugin-manifest-creation-receipts/{key}")
def creation_receipt(key: UUID, service: Service, actor: Actor) -> ManifestReceipt:
    with service.repository.transaction():
        service.require(actor, "create", None, uuid4())
        found = service.repository.receipt(actor.id, "create", key)
        if found is None:
            raise HTTPException(404, "creation receipt not found")
        return service.receipt(found[1].manifest_id, "create", key, actor, uuid4())
