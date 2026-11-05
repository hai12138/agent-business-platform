"""Opt-in current-local trigger composition after SLA; old admissions remain effective."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.trigger_runtime import PostgresTriggerRuntime
from agent_platform_api.runtime.admission import DispatchAdmission, DispatchAdmissionPort
from agent_platform_api.runtime.domain import CommandReceipt
from agent_platform_api.runtime.local_runtime import WorkflowRuntime

from .service import SlaRuntimeService
from .timers import TimerEngine
from .trigger_api import router
from .trigger_qualification import LocalTriggerQualification
from .trigger_service import TriggerRuntimeService
from .trigger_worker import TriggerWorker


class TriggerAdmission:
    def __init__(self, service: TriggerRuntimeService, previous: DispatchAdmissionPort | None):
        self.service, self.previous = service, previous

    def require(self, admission: DispatchAdmission, receipt: CommandReceipt) -> None:
        if admission.authority == "business_trigger":
            try:
                self.service.require(admission, receipt)
            except ValueError as error:
                raise AccessDeniedError() from error
        elif self.previous is not None:
            self.previous.require(admission, receipt)
        else:
            raise AccessDeniedError()


def install_triggers(app: FastAPI) -> None:
    workflow = getattr(app.state, "workflow_runtime", None)
    sla = getattr(app.state, "sla_runtime", None)
    if (
        not isinstance(workflow, WorkflowRuntime)
        or not isinstance(sla, SlaRuntimeService)
        or workflow.access.environment != "TEST"
        or hasattr(app.state, "trigger_runtime")
        or workflow.config.dsn != sla.repository.dsn
    ):
        raise ValueError("triggers_require_current_test_sla_runtime")
    qualifier = LocalTriggerQualification(
        workflow.config.dsn,
        sla.qualification.calendar,
        capabilities=workflow.capabilities is not None,
    )
    app.state.notification_runtime.qualification = qualifier
    sla.qualification = qualifier
    app.state.modeling_service.plugin_qualification = qualifier
    app.state.runtime_service.plugin_qualification = qualifier
    service = TriggerRuntimeService(PostgresTriggerRuntime(workflow.config.dsn), sla, qualifier)
    workflow.dispatcher.admission = TriggerAdmission(service, workflow.dispatcher.admission)
    worker = TriggerWorker(service, cast(TimerEngine, workflow.config.workflow))
    app.state.trigger_runtime, app.state.trigger_worker = service, worker
    app.include_router(router)
    previous = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        async with previous(application):
            service.repository.subscriptions()
            worker.start()
            try:
                yield
            finally:
                worker.stop()

    app.router.lifespan_context = lifespan
