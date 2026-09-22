from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.domain import Definition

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
from .service import RuntimeService

router = APIRouter(prefix="/v1", tags=["workflow-runtime"])


class DeployRequest(Definition):
    business_id: UUID
    version_id: UUID
    environment: Literal["TEST"]
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")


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
    return RuntimeApplication(access, service)


RuntimeDependency = Annotated[RuntimeApplication, Depends(get_runtime)]


@router.post("/workflow-deployments", status_code=202, response_model=CommandReceipt)
def deploy(body: DeployRequest, app: RuntimeDependency) -> CommandReceipt:
    return app.deploy(body.business_id, body.version_id, body.idempotency_key)


@router.get("/workflow-deployments/{deployment_id}", response_model=DeploymentView)
def deployment(deployment_id: UUID, app: RuntimeDependency) -> DeploymentView:
    return DeploymentView.from_deployment(app.deployment(deployment_id))


@router.get("/runtime-commands/{command_id}", response_model=CommandReceipt)
def receipt(command_id: UUID, app: RuntimeDependency) -> CommandReceipt:
    return app.receipt(command_id)


@router.post("/business-instances", status_code=202, response_model=CommandReceipt)
def start(body: BusinessStart, app: RuntimeDependency) -> CommandReceipt:
    return app.start(body)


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
    return JSONResponse(status_code=status, content={"code": code, "detail": str(error)})


RUNTIME_ERRORS = (RuntimeConflict, RuntimeNotFound, DeploymentNotReady, RuntimeValidationError)
