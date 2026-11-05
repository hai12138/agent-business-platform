"""Explicit current TEST notification consumer over the existing workflow graph."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
from agent_platform_api.persistence.notification_runtime import PostgresNotificationRuntime

from .api import notification_error, router
from .authority import NotificationAuthority
from .domain import PluginRuntimeError
from .qualification import NotificationQualification, NotificationQualificationError
from .service import NotificationRuntimeService
from .worker import NotificationWorker


def install_notifications(app: FastAPI, dsn: str, access: AccessApplication | None) -> None:
    workflow = getattr(app.state, "workflow_runtime", None)
    if (
        access is None
        or access.environment != "TEST"
        or workflow is None
        or workflow.config.dsn != dsn
        or workflow.access is not access
        or getattr(access.repository, "_dsn", None) != dsn
        or hasattr(app.state, "notification_runtime")
    ):
        raise ValueError("notifications_require_current_test_workflow")
    qualifier = NotificationQualification(
        dsn, capabilities=getattr(workflow, "capabilities", None) is not None
    )
    service = NotificationRuntimeService(
        PostgresNotificationRuntime(dsn),
        app.state.runtime_service,
        app.state.task_action_service,
        NotificationAuthority(access, app.state.task_action_service),
        qualifier,
        PostgresDeliveryRepository(dsn),
    )
    app.state.modeling_service.plugin_qualification = qualifier
    app.state.runtime_service.plugin_qualification = qualifier
    app.state.runtime_service.plugin_admission = service
    app.state.publication_services.actions.plugin_admission = service
    agent = getattr(app.state, "agent_runtime_services", None)
    if agent is not None:
        agent.execution.plugin_admission = service
    workflow.dispatcher.plugin_admission = service
    app.state.notification_runtime = service
    worker = NotificationWorker(service)
    app.state.notification_worker = worker
    app.include_router(router)
    app.add_exception_handler(PluginRuntimeError, notification_error)
    app.add_exception_handler(NotificationQualificationError, notification_error)
    previous = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        async with previous(application):
            # Check the installed store before accepting traffic; construction grants nothing.
            service.repository.subscriptions()
            worker.start()
            try:
                yield
            finally:
                worker.stop()

    app.router.lifespan_context = lifespan
