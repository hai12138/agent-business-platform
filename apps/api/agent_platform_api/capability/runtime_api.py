from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from agent_platform_api.authorization.api import get_access
from agent_platform_api.runtime.api import RuntimeDependency as InstanceDependency

from .callback_types import CallbackEvent, CallbackReceipt
from .callbacks import CallbackReceiptService
from .invocation import Invocation
from .models import ContractModel
from .operations import CapabilityOperation, CapabilityOperations
from .runtime import CapabilityRuntime
from .runtime_application import CapabilityExecution, CapabilityRuntimeApplication
from .workflow import WorkflowCapabilityService

router = APIRouter(prefix="/v1/capability-invocations", tags=["capability-runtime"])


def get_capability_runtime(request: Request) -> CapabilityRuntimeApplication:
    access = get_access(request)
    runtime = getattr(request.app.state, "capability_runtime", None)
    callbacks = getattr(request.app.state, "capability_callbacks", None)
    if not isinstance(runtime, CapabilityRuntime) or not isinstance(
        callbacks, CallbackReceiptService
    ):
        raise HTTPException(503, "capability runtime is not configured")
    operations = getattr(request.app.state, "capability_operations", None)
    workflow = getattr(getattr(request.app.state, "workflow_runtime", None), "capabilities", None)
    return CapabilityRuntimeApplication(
        access,
        runtime,
        callbacks,
        operations if isinstance(operations, CapabilityOperations) else None,
        workflow if isinstance(workflow, WorkflowCapabilityService) else None,
    )


RuntimeDependency = Annotated[CapabilityRuntimeApplication, Depends(get_capability_runtime)]


class OperationRequest(ContractModel):
    request_id: UUID
    expected_revision: int = Field(ge=1)


@router.get("/by-instance/{instance_id}", response_model=tuple[CapabilityExecution, ...])
def executions(
    instance_id: UUID, app: RuntimeDependency, instances: InstanceDependency
) -> tuple[CapabilityExecution, ...]:
    return app.executions(instances.instance(instance_id))


@router.get("/{invocation_id}/operation-requests/{request_id}", response_model=CapabilityOperation)
def operation_request(
    invocation_id: UUID, request_id: UUID, app: RuntimeDependency
) -> CapabilityOperation:
    return app.operation_request(invocation_id, request_id)


@router.post("/{invocation_id}/reconcile", status_code=202, response_model=CapabilityOperation)
def reconcile(
    invocation_id: UUID, request: OperationRequest, app: RuntimeDependency
) -> CapabilityOperation:
    return app.prepare_operation(
        invocation_id,
        kind="reconcile",
        expected_revision=request.expected_revision,
        request_id=request.request_id,
    )


@router.post("/{invocation_id}/compensate", status_code=202, response_model=CapabilityOperation)
def compensate(
    invocation_id: UUID, request: OperationRequest, app: RuntimeDependency
) -> CapabilityOperation:
    return app.prepare_operation(
        invocation_id,
        kind="compensate",
        expected_revision=request.expected_revision,
        request_id=request.request_id,
    )


@router.get("/{invocation_id}/operations/{operation_id}", response_model=CapabilityOperation)
def operation(
    invocation_id: UUID, operation_id: UUID, app: RuntimeDependency
) -> CapabilityOperation:
    return app.operation(invocation_id, operation_id)


@router.get("/{invocation_id}", response_model=Invocation)
def get_invocation(invocation_id: UUID, app: RuntimeDependency) -> Invocation:
    return app.invocation(invocation_id)


@router.post("/{invocation_id}/callbacks", status_code=202, response_model=CallbackReceipt)
async def receive_callback(
    invocation_id: UUID,
    request: Request,
    payload: CallbackEvent,
    app: RuntimeDependency,
    x_event_timestamp: Annotated[str, Header(pattern="^[0-9]{10,12}$")],
    x_event_signature: Annotated[str, Header(pattern="^[a-f0-9]{64}$")],
) -> CallbackReceipt:
    # 202 acknowledges a durable receipt; its state separately distinguishes accepted/quarantined.
    # Do not return an HTTP error that would roll back a quarantined receipt in the S1 transaction.
    body = await request.body()
    return await run_in_threadpool(
        app.receive, invocation_id, body, x_event_timestamp, x_event_signature
    )
