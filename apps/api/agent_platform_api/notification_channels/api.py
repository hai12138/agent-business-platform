from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject

from .domain import (
    ChannelError,
    ChannelPage,
    ChannelReceipt,
    ChannelRecord,
    CreateChannel,
    DisableChannel,
    Operation,
    PublishChannel,
    PublishedChannel,
    UpdateChannel,
)
from .service import ChannelService


class ChannelRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            allowed = (
                {"limit", "offset"}
                if request.method == "GET"
                and (
                    request.url.path == "/v1/notification-channels"
                    or request.url.path.endswith("/revisions")
                )
                else set()
            )
            if set(request.query_params) - allowed or any(
                len(request.query_params.getlist(key)) != 1 for key in request.query_params
            ):
                return JSONResponse(status_code=422, content={"code": "invalid_channel_query"})
            try:
                return await original(request)
            except RequestValidationError:
                return JSONResponse(status_code=422, content={"code": "invalid_channel_input"})

        return handler


router = APIRouter(tags=["notification-channels"], route_class=ChannelRoute)


def get_service(request: Request) -> ChannelService:
    get_access(request)
    service = getattr(request.app.state, "channel_service", None)
    if not isinstance(service, ChannelService):
        raise HTTPException(503, "channel service is not configured")
    return service


def get_subject(request: Request) -> Subject:
    return get_access(request).current_subject()


Service = Annotated[ChannelService, Depends(get_service)]
Actor = Annotated[Subject, Depends(get_subject)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=10000)]
Version = Annotated[str, Path(pattern=r"^(?:[1-9][0-9]{0,8}|1000000000)$")]


@router.get("/v1/notification-channels", response_model=ChannelPage)
def channels(service: Service, actor: Actor, limit: Limit = 50, offset: Offset = 0) -> ChannelPage:
    return service.page(actor, uuid4(), limit, offset)


@router.post("/v1/notification-channels", response_model=ChannelReceipt, status_code=201)
def create(body: CreateChannel, service: Service, actor: Actor) -> ChannelReceipt:
    return service.command("create", body, actor, uuid4())


@router.get("/v1/notification-channels/{identity}", response_model=ChannelRecord)
def channel(identity: UUID, service: Service, actor: Actor) -> ChannelRecord:
    return service.get(identity, actor, uuid4())


@router.get("/v1/notification-channels/{identity}/revisions", response_model=ChannelPage)
def history(
    identity: UUID, service: Service, actor: Actor, limit: Limit = 50, offset: Offset = 0
) -> ChannelPage:
    return service.page(actor, uuid4(), limit, offset, identity)


@router.get(
    "/v1/notification-channels/{identity}/revisions/{revision}", response_model=ChannelRecord
)
def historical(identity: UUID, revision: Version, service: Service, actor: Actor) -> ChannelRecord:
    return service.get(identity, actor, uuid4(), int(revision))


@router.post("/v1/notification-channels/{identity}/revisions", response_model=ChannelReceipt)
def update(identity: UUID, body: UpdateChannel, service: Service, actor: Actor) -> ChannelReceipt:
    return service.command("update", body, actor, uuid4(), identity)


@router.post("/v1/notification-channels/{identity}/versions", response_model=ChannelReceipt)
def publish(identity: UUID, body: PublishChannel, service: Service, actor: Actor) -> ChannelReceipt:
    return service.command("publish", body, actor, uuid4(), identity)


@router.get(
    "/v1/notification-channels/{identity}/versions/{version}", response_model=PublishedChannel
)
def published(identity: UUID, version: Version, service: Service, actor: Actor) -> PublishedChannel:
    return service.published(identity, int(version), actor, uuid4())


@router.post("/v1/notification-channels/{identity}/availability", response_model=ChannelReceipt)
def disable(identity: UUID, body: DisableChannel, service: Service, actor: Actor) -> ChannelReceipt:
    return service.command("disable", body, actor, uuid4(), identity)


@router.get(
    "/v1/notification-channels/{identity}/receipts/{operation}/{key}", response_model=ChannelReceipt
)
def receipt(
    identity: UUID, operation: Operation, key: UUID, service: Service, actor: Actor
) -> ChannelReceipt:
    return service.receipt(identity, operation, key, actor, uuid4())


async def channel_error(_request: Request, error: Exception) -> JSONResponse:
    code = str(error) if isinstance(error, ChannelError) else "channel_unavailable"
    return JSONResponse(
        status_code=404 if code.endswith("_not_found") else 409, content={"code": code}
    )


@router.get("/v1/notification-channel-creation-receipts/{key}")
def creation_receipt(key: UUID, service: Service, actor: Actor) -> ChannelReceipt:
    with service.repository.transaction():
        service.require(actor, "create", None, uuid4())
        found = service.repository.receipt(actor.id, "create", key)
        if found is None:
            raise HTTPException(404, "creation receipt not found")
        return service.receipt(found[1].channel_id, "create", key, actor, uuid4())
