from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from agent_platform_api.agent.authorization import AgentAuthorization
from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.domain import Definition
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository

from .application import RuntimeApplication
from .compiler import DeploymentNotReady
from .domain import (
    BusinessInstance,
    BusinessStart,
    CommandReceipt,
    RuntimeConflict,
    RuntimeNotFound,
    RuntimeValidationError,
    WorkflowDeployment,
)
from .failures import RuntimeFailure, classify_failure
from .queries import RuntimeQueries
from .query_models import (
    DeploymentPage,
    InstanceDetail,
    InstancePage,
    RuntimeTimeline,
    StartInteraction,
    TaskInteraction,
    TaskPage,
)
from .service import RuntimeService
from .task_action_service import TaskActionService
from .tasks import HumanTask, TaskActionRequest
from .termination import InstanceTermination, TerminateRequest

router = APIRouter(prefix="/v1", tags=["workflow-runtime"])


class DeployRequest(Definition):
    business_id: UUID
    version_id: UUID
    environment: Literal["TEST"]
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")


class CommandView(CommandReceipt):
    failure: RuntimeFailure | None = None

    @classmethod
    def from_receipt(cls, value: CommandReceipt) -> "CommandView":
        failure = None
        if value.state in ("failed", "outcome_unknown", "dispatching"):
            failure = classify_failure(
                value.error_code or "command_pending_verification",
                uncertain_write=value.state != "failed",
            )
        return cls(**value.model_dump(), failure=failure)


class DeploymentView(Definition):
    id: UUID
    business_id: UUID
    version_id: UUID
    environment: Literal["TEST"]
    snapshot_hash: str
    artifact_hash: str
    engine_deployment_id: str | None
    definition_id: str | None

    @classmethod
    def from_deployment(cls, value: WorkflowDeployment) -> "DeploymentView":
        return cls.model_validate(value.model_dump(include=set(cls.model_fields)))


def get_runtime(request: Request) -> RuntimeApplication:
    access = get_access(request)
    service = getattr(request.app.state, "runtime_service", None)
    if not isinstance(service, RuntimeService):
        raise HTTPException(503, "runtime service is not configured")
    tasks = getattr(request.app.state, "task_action_service", None)
    return RuntimeApplication(
        access, service, tasks if isinstance(tasks, TaskActionService) else None
    )


RuntimeDependency = Annotated[RuntimeApplication, Depends(get_runtime)]


def get_queries(request: Request) -> RuntimeQueries:
    from agent_platform_api.capability.runtime_projection import WorkflowIntegrationStatus
    from agent_platform_api.capability.workflow import WorkflowCapabilityService

    app = get_runtime(request)
    if app.tasks is None:
        raise HTTPException(503, "task service is not configured")
    workflow = getattr(getattr(request.app.state, "workflow_runtime", None), "capabilities", None)
    return RuntimeQueries(
        app.tasks,
        getattr(request.app.state, "runtime_diagnostics", None),
        WorkflowIntegrationStatus(workflow.repository, workflow.capabilities.ledger.repository)
        if isinstance(workflow, WorkflowCapabilityService)
        else None,
    )


QueryDependency = Annotated[RuntimeQueries, Depends(get_queries)]


@router.get("/human-tasks", response_model=TaskPage)
def my_work(
    app: RuntimeDependency,
    queries: QueryDependency,
    business_id: UUID | None = None,
    instance_id: UUID | None = None,
    after_id: UUID | None = None,
) -> TaskPage:
    return queries.my_work(
        app.access.current_subject(),
        business_id=business_id,
        instance_id=instance_id,
        after_id=after_id,
        with_summary=True,
    )


@router.get("/human-tasks/{task_id}/interaction", response_model=TaskInteraction)
def interaction(task_id: UUID, app: RuntimeDependency, queries: QueryDependency) -> TaskInteraction:
    return queries.interaction(task_id, app.access.current_subject())


@router.get("/business-instances", response_model=InstancePage)
def instances(
    app: RuntimeDependency,
    queries: QueryDependency,
    business_id: UUID | None = None,
    after_id: UUID | None = None,
) -> InstancePage:
    return queries.instances(
        app.access.current_subject(), business_id=business_id, after_id=after_id
    )


@router.get("/business-instances/{instance_id}/detail", response_model=InstanceDetail)
def instance_detail(
    instance_id: UUID, app: RuntimeDependency, queries: QueryDependency
) -> InstanceDetail:
    return queries.instance_detail(instance_id, app.access.current_subject())


@router.get("/business-instances/{instance_id}/timeline", response_model=RuntimeTimeline)
def timeline(
    instance_id: UUID, app: RuntimeDependency, queries: QueryDependency
) -> RuntimeTimeline:
    return queries.timeline(instance_id, app.access.current_subject())


@router.get("/workflow-deployments", response_model=DeploymentPage)
def deployments(
    app: RuntimeDependency,
    queries: QueryDependency,
    business_id: UUID | None = None,
    after_id: UUID | None = None,
) -> DeploymentPage:
    return queries.deployments(
        app.access.current_subject(), business_id=business_id, after_id=after_id
    )


@router.get(
    "/workflow-deployments/{deployment_id}/start-interaction", response_model=StartInteraction
)
def start_interaction(
    deployment_id: UUID, app: RuntimeDependency, queries: QueryDependency
) -> StartInteraction:
    return queries.start_interaction(deployment_id, app.access.current_subject())


@router.post(
    "/business-instances/{instance_id}/terminate", status_code=202, response_model=CommandView
)
def terminate_instance(
    instance_id: UUID, body: TerminateRequest, app: RuntimeDependency
) -> CommandView:
    if app.tasks is None or not isinstance(app.service.repository, PostgresRuntimeRepository):
        raise HTTPException(503, "task service is not configured")
    access = app.access
    service = InstanceTermination(
        app.service.repository,
        app.tasks.commands,  # type: ignore[arg-type]
        AgentAuthorization(access.repository, access.directory, access.authorization),
    )
    return CommandView.from_receipt(
        service.request(instance_id, body, subject=access.current_subject(), trace_id=uuid4())
    )


@router.post("/human-tasks/{task_id}/actions", status_code=202, response_model=CommandView)
def task_action(task_id: UUID, body: TaskActionRequest, app: RuntimeDependency) -> CommandView:
    if app.tasks is None:
        raise HTTPException(503, "task service is not configured")
    return CommandView.from_receipt(
        app.tasks.submit(task_id, body, subject=app.access.current_subject(), trace_id=uuid4())
    )


@router.get("/human-tasks/{task_id}", response_model=HumanTask)
def human_task(task_id: UUID, app: RuntimeDependency) -> HumanTask:
    if app.tasks is None:
        raise HTTPException(503, "task service is not configured")
    return app.tasks.read(task_id, subject=app.access.current_subject(), trace_id=uuid4())


@router.post("/workflow-deployments", status_code=202, response_model=CommandView)
def deploy(body: DeployRequest, app: RuntimeDependency) -> CommandView:
    return CommandView.from_receipt(
        app.deploy(body.business_id, body.version_id, body.idempotency_key)
    )


@router.get("/workflow-deployments/{deployment_id}", response_model=DeploymentView)
def deployment(deployment_id: UUID, app: RuntimeDependency) -> DeploymentView:
    return DeploymentView.from_deployment(app.deployment(deployment_id))


@router.get("/runtime-commands/{command_id}", response_model=CommandView)
def receipt(command_id: UUID, app: RuntimeDependency) -> CommandView:
    return CommandView.from_receipt(app.receipt(command_id))


@router.post("/business-instances", status_code=202, response_model=CommandView)
def start(body: BusinessStart, app: RuntimeDependency) -> CommandView:
    return CommandView.from_receipt(app.start(body))


@router.get("/business-instances/{instance_id}", response_model=BusinessInstance)
def instance(instance_id: UUID, app: RuntimeDependency) -> BusinessInstance:
    return app.instance(instance_id)


async def runtime_error(_request: Request, error: Exception) -> JSONResponse:
    status, code = (
        (409, "runtime_conflict")
        if isinstance(error, RuntimeConflict)
        else (
            (404, "runtime_not_found")
            if isinstance(error, RuntimeNotFound)
            else (
                422,
                "invalid_runtime_input"
                if isinstance(error, RuntimeValidationError)
                else "deployment_not_ready",
            )
        )
    )
    failure = classify_failure(code if isinstance(error, DeploymentNotReady) else str(error))
    return JSONResponse(
        status_code=status,
        content={"code": code, "detail": str(error), "failure": failure.model_dump(mode="json")},
    )


RUNTIME_ERRORS = (RuntimeConflict, RuntimeNotFound, DeploymentNotReady, RuntimeValidationError)
