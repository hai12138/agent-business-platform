from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from agent_platform_api.authorization.api import get_access

from .callback_types import CallbackEvent, CallbackReceipt
from .callbacks import CallbackReceiptService
from .invocation import Invocation
from .runtime import CapabilityRuntime
from .runtime_application import CapabilityRuntimeApplication

router = APIRouter(prefix="/v1/capability-invocations", tags=["capability-runtime"])


def get_capability_runtime(request: Request) -> CapabilityRuntimeApplication:
    access = get_access(request)
    runtime = getattr(request.app.state, "capability_runtime", None)
    callbacks = getattr(request.app.state, "capability_callbacks", None)
    if not isinstance(runtime, CapabilityRuntime) or not isinstance(
        callbacks, CallbackReceiptService
    ):
        raise HTTPException(503, "capability runtime is not configured")
    return CapabilityRuntimeApplication(access, runtime, callbacks)


RuntimeDependency = Annotated[CapabilityRuntimeApplication, Depends(get_capability_runtime)]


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
