"""Explicit current-local composition after notification/calendar installation."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI

from agent_platform_api.persistence.sla_runtime import PostgresSlaRuntime
from agent_platform_api.plugin_runtime.service import NotificationRuntimeService
from agent_platform_api.plugins.calendar_adapter import CalendarAdapter
from agent_platform_api.runtime.domain import WorkflowDeployment
from agent_platform_api.runtime.local_runtime import WorkflowRuntime

from .api import router
from .qualification import LocalAutomationQualification
from .service import SlaRuntimeService
from .timers import TimerEngine
from .worker import SlaWorker


class AutomationAdmission:
    def __init__(self, notifications: NotificationRuntimeService, sla: SlaRuntimeService):
        self.notifications, self.sla = notifications, sla

    def admit(self, deployment: WorkflowDeployment, *, start: bool) -> None:
        blueprint = self.sla.blueprint(deployment)
        if self.sla.qualification.resolve(blueprint):
            self.notifications.admit(deployment, start=start)
        self.sla.admit(deployment, start=start)


def install_sla(app: FastAPI) -> None:
    workflow = getattr(app.state, "workflow_runtime", None)
    notifications = getattr(app.state, "notification_runtime", None)
    calendar = getattr(getattr(app.state, "plugin_service", None), "calendar", None)
    if (
        not isinstance(workflow, WorkflowRuntime)
        or not isinstance(notifications, NotificationRuntimeService)
        or not isinstance(calendar, CalendarAdapter)
        or hasattr(app.state, "sla_runtime")
        or workflow.access.environment != "TEST"
        or notifications.repository.dsn != workflow.config.dsn
    ):
        raise ValueError("sla_requires_current_test_notifications_and_calendar")
    qualifier = LocalAutomationQualification(
        workflow.config.dsn, calendar, capabilities=workflow.capabilities is not None
    )
    notifications.qualification = qualifier
    service = SlaRuntimeService(
        PostgresSlaRuntime(workflow.config.dsn),
        notifications.runtime,
        notifications.tasks,
        notifications.authority,
        qualifier,
        notifications.delivery,
    )
    admission = AutomationAdmission(notifications, service)
    app.state.modeling_service.plugin_qualification = qualifier
    app.state.runtime_service.plugin_qualification = qualifier
    app.state.runtime_service.plugin_admission = admission
    app.state.publication_services.actions.plugin_admission = admission
    agent = getattr(app.state, "agent_runtime_services", None)
    if agent is not None:
        agent.execution.plugin_admission = admission
    workflow.dispatcher.plugin_admission = admission
    worker = SlaWorker(service, cast(TimerEngine, workflow.config.workflow))
    app.state.sla_runtime, app.state.sla_worker = service, worker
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
