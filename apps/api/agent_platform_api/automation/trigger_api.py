"""Explicit trigger consent and exact original receipt reads in current TEST."""

import re
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from agent_platform_api.business.domain import Definition, PluginRuntimeConfiguration, Trigger
from agent_platform_api.content.api import Actor
from agent_platform_api.plugin_runtime.records import ChangeRuntimeControl, RuntimeControl
from agent_platform_api.plugins.domain import digest
from agent_platform_api.runtime.api import CommandView

from .api import SlaRoute
from .timers import TimerState
from .trigger_domain import ActivateTriggers, TriggerActivation, TriggerOccurrence, TriggerStartLink
from .trigger_service import TriggerRuntimeService, TriggerView


def is_trigger_route(method: str, path: str) -> bool:
    if method == "GET":
        return (
            re.fullmatch(
                r"/v1/(?:trigger-activations/[^/]+|trigger-(?:activation|control)-receipts/[^/]+"
                r"|workflow-deployments/[^/]+/triggers)",
                path,
            )
            is not None
        )
    return (
        method == "POST"
        and re.fullmatch(
            r"/v1/(?:businesses/[^/]+/trigger-activations|trigger-activations/[^/]+/control)",
            path,
        )
        is not None
    )


class TriggerRoute(SlaRoute):
    error_prefix = "trigger"


router = APIRouter(prefix="/v1", tags=["local-triggers"], route_class=TriggerRoute)


def get_service(request: Request) -> TriggerRuntimeService:
    service = getattr(request.app.state, "trigger_runtime", None)
    if not isinstance(service, TriggerRuntimeService):
        raise HTTPException(503, "local triggers are not configured")
    return service


Service = Annotated[TriggerRuntimeService, Depends(get_service)]


class TriggerExecution(Definition):
    occurrence: TriggerOccurrence
    timer: TimerState | None
    start: TriggerStartLink | None
    command: CommandView | None


class DeploymentTriggers(Definition):
    deployment_id: UUID
    business_id: UUID
    version_id: UUID
    snapshot_hash: str
    configuration: PluginRuntimeConfiguration | None
    configuration_digest: str | None
    definitions: tuple[Trigger, ...]
    runtime: TriggerView | None
    recent: tuple[TriggerExecution, ...]


@router.get("/workflow-deployments/{identity}/triggers")
def deployment_triggers(identity: UUID, service: Service, actor: Actor) -> DeploymentTriggers:
    with service.repository.transaction():
        deployment = service.runtime.repository.deployment(identity)
        service.authority.require(actor, "read", deployment, uuid4())
        version = service.runtime.versions.version(deployment.business_id, deployment.version_id)
        configuration = version.blueprint.plugin_runtime
        activation = service.repository.for_deployment(identity)
        recent = []
        if activation:
            for occurrence in service.repository.recent(activation.id):
                link = service.repository.start_link(occurrence.id)
                recent.append(
                    TriggerExecution(
                        occurrence=occurrence,
                        timer=service.repository.state(occurrence.id)
                        if occurrence.kind == "schedule"
                        else None,
                        start=link,
                        command=CommandView.from_receipt(
                            service.runtime.repository.receipt(link.command_id)
                        )
                        if link
                        else None,
                    )
                )
        return DeploymentTriggers(
            deployment_id=identity,
            business_id=deployment.business_id,
            version_id=deployment.version_id,
            snapshot_hash=deployment.snapshot_hash,
            configuration=configuration,
            configuration_digest=digest(configuration) if configuration else None,
            definitions=version.blueprint.configuration.triggers,
            runtime=TriggerView(
                activation=activation, control=service.repository.control(activation.id)
            )
            if activation
            else None,
            recent=tuple(recent),
        )


@router.post("/businesses/{business_id}/trigger-activations", status_code=201)
def activate(
    business_id: UUID, body: ActivateTriggers, service: Service, actor: Actor
) -> TriggerView:
    return service.activate(business_id, body, actor, uuid4())


@router.get("/trigger-activations/{identity}")
def activation(identity: UUID, service: Service, actor: Actor) -> TriggerView:
    return service.get(identity, actor, uuid4())


@router.post("/trigger-activations/{identity}/control")
def control(
    identity: UUID, body: ChangeRuntimeControl, service: Service, actor: Actor
) -> TriggerView:
    return service.change(identity, body, actor, uuid4())


@router.get("/trigger-activation-receipts/{key}")
def activation_receipt(key: UUID, service: Service, actor: Actor) -> TriggerActivation:
    with service.repository.transaction():
        value = service.repository.receipt(actor.id, key)
        if not isinstance(value, TriggerActivation):
            raise HTTPException(404, "trigger activation receipt not found")
        service.authority.require(
            actor, "activate", service.runtime.repository.deployment(value.deployment_id), uuid4()
        )
        return value


@router.get("/trigger-control-receipts/{key}")
def control_receipt(key: UUID, service: Service, actor: Actor) -> RuntimeControl:
    with service.repository.transaction():
        value = service.repository.receipt(actor.id, key, control=True)
        if not isinstance(value, RuntimeControl):
            raise HTTPException(404, "trigger control receipt not found")
        activation = service.repository.activation(value.activation_id)
        service.authority.require(
            actor,
            "resume" if value.enabled else "suspend",
            service.runtime.repository.deployment(activation.deployment_id),
            uuid4(),
            owner=activation.actor_id,
        )
        return value
