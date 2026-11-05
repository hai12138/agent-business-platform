"""Explicit TEST activation/control and the current Human's local sla inbox."""

import re
from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import Field

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition, PluginRuntimeConfiguration
from agent_platform_api.content.api import Actor
from agent_platform_api.plugin_runtime.domain import ActivateNotificationRuntime
from agent_platform_api.plugin_runtime.records import ChangeRuntimeControl, RuntimeControl
from agent_platform_api.plugins.domain import digest

from .domain import SlaActivation, SlaOccurrence, SlaRead
from .service import SlaInboxItem, SlaRuntimeService, SlaRuntimeView
from .timers import TimerState


class SlaExecution(Definition):
    occurrence: SlaOccurrence
    timer: TimerState
    notice_id: UUID | None
    notice_state: str | None


def is_sla_route(method: str, path: str) -> bool:
    if method == "GET":
        return (
            re.fullmatch(
                r"/v1/(?:sla-activations/[^/]+|sla-(?:activation|control)-receipts/[^/]+"
                r"|sla-inbox(?:/[^/]+)?|workflow-deployments/[^/]+/slas)",
                path,
            )
            is not None
        )
    return (
        method == "POST"
        and re.fullmatch(
            r"/v1/(?:businesses/[^/]+/sla-activations|sla-activations/[^/]+/control"
            r"|sla-inbox/[^/]+/read)",
            path,
        )
        is not None
    )


class SlaRoute(APIRoute):
    error_prefix = "sla"

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            allowed = (
                {"limit", "after_id"}
                if request.method == "GET" and request.url.path == "/v1/sla-inbox"
                else set()
            )
            if set(request.query_params) - allowed or any(
                len(request.query_params.getlist(key)) != 1 for key in request.query_params
            ):
                response: Response = JSONResponse(
                    status_code=422, content={"code": f"invalid_{self.error_prefix}_query"}
                )
            else:
                try:
                    response = await original(request)
                except RequestValidationError:
                    response = JSONResponse(
                        status_code=422, content={"code": f"invalid_{self.error_prefix}_input"}
                    )
            response.headers["Cache-Control"] = "no-store"
            return response

        return handler


async def sla_error(_request: Request, error: Exception) -> JSONResponse:
    code = str(error)
    return JSONResponse(
        status_code=404 if code.endswith("_not_found") else 409,
        content={"code": code},
        headers={"Cache-Control": "no-store"},
    )


router = APIRouter(prefix="/v1", tags=["local-slas"], route_class=SlaRoute)


def get_service(request: Request) -> SlaRuntimeService:
    service = getattr(request.app.state, "sla_runtime", None)
    if not isinstance(service, SlaRuntimeService):
        raise HTTPException(503, "local slas are not configured")
    return service


Service = Annotated[SlaRuntimeService, Depends(get_service)]


class InboxPage(Definition):
    items: tuple[SlaInboxItem, ...]
    next_id: UUID | None


class MarkRead(Definition):
    idempotency_key: UUID


class DeploymentSlas(Definition):
    deployment_id: UUID
    business_id: UUID
    version_id: UUID
    snapshot_hash: str
    configuration: PluginRuntimeConfiguration | None
    configuration_digest: str | None
    runtime: SlaRuntimeView | None
    recent: tuple[SlaExecution, ...]


@router.get("/workflow-deployments/{identity}/slas")
def deployment_slas(identity: UUID, service: Service, actor: Actor) -> DeploymentSlas:
    with service.repository.transaction():
        deployment = service.runtime.repository.deployment(identity)
        service.authority.require(actor, "read", deployment, uuid4())
        version = service.runtime.versions.version(deployment.business_id, deployment.version_id)
        configuration = version.blueprint.plugin_runtime
        activation = service.repository.for_deployment(identity)
        return DeploymentSlas(
            deployment_id=identity,
            business_id=deployment.business_id,
            version_id=deployment.version_id,
            snapshot_hash=deployment.snapshot_hash,
            configuration=configuration,
            configuration_digest=digest(configuration) if configuration else None,
            runtime=SlaRuntimeView(
                activation=activation, control=service.repository.control(activation.id)
            )
            if activation
            else None,
            recent=tuple(
                SlaExecution(
                    occurrence=o,
                    timer=service.repository.state(o.id),
                    notice_id=n.id if (n := service.repository.notice_for(o.id)) else None,
                    notice_state=n.state if n else None,
                )
                for o in service.repository.recent(activation.id)
            )
            if activation
            else (),
        )


@router.post("/businesses/{business_id}/sla-activations", status_code=201)
def activate(
    business_id: UUID, body: ActivateNotificationRuntime, service: Service, actor: Actor
) -> SlaRuntimeView:
    return service.activate(business_id, body, actor, uuid4())


@router.get("/sla-activations/{identity}")
def activation(identity: UUID, service: Service, actor: Actor) -> SlaRuntimeView:
    return service.get(identity, actor, uuid4())


@router.post("/sla-activations/{identity}/control")
def control(
    identity: UUID, body: ChangeRuntimeControl, service: Service, actor: Actor
) -> SlaRuntimeView:
    return service.change(identity, body, actor, uuid4())


@router.get("/sla-activation-receipts/{key}")
def activation_receipt(key: UUID, service: Service, actor: Actor) -> SlaActivation:
    with service.repository.transaction():
        value = service.repository.receipt(actor.id, key)
        if not isinstance(value, SlaActivation):
            raise HTTPException(404, "sla activation receipt not found")
        service.authority.require(
            actor, "activate", service.runtime.repository.deployment(value.deployment_id), uuid4()
        )
        return value


@router.get("/sla-control-receipts/{key}")
def control_receipt(key: UUID, service: Service, actor: Actor) -> RuntimeControl:
    with service.repository.transaction():
        value = service.repository.receipt(actor.id, key, control=True)
        if not isinstance(value, RuntimeControl):
            raise HTTPException(404, "sla control receipt not found")
        activation = service.repository.activation(value.activation_id)
        service.authority.require(
            actor,
            "resume" if value.enabled else "suspend",
            service.runtime.repository.deployment(activation.deployment_id),
            uuid4(),
            owner=activation.actor_id,
        )
        return value


@router.get("/sla-inbox")
def inbox(
    service: Service,
    actor: Actor,
    after_id: UUID | None = None,
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
) -> InboxPage:
    with service.repository.transaction():
        rows = service.repository.notices(actor.id, after_id, limit + 1)
        items = []
        for value in rows[:limit]:
            try:
                items.append(service.inbox_item(value.id, actor, uuid4()))
            except AccessDeniedError:
                continue
        return InboxPage(
            items=tuple(items), next_id=rows[limit - 1].id if len(rows) > limit else None
        )


@router.get("/sla-inbox/{identity}")
def sla(identity: UUID, service: Service, actor: Actor) -> SlaInboxItem:
    return service.inbox_item(identity, actor, uuid4())


@router.post("/sla-inbox/{identity}/read")
def mark_read(identity: UUID, body: MarkRead, service: Service, actor: Actor) -> SlaRead:
    return service.mark_read(identity, body.idempotency_key, actor, uuid4())
