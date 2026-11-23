from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import JsonValue

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.runtime.domain import BusinessInstance

from .callback_types import CallbackReceipt
from .callbacks import CallbackReceiptService
from .errors import CapabilityConflict, CapabilityNotFound, CapabilityUnavailable
from .invocation import Invocation, InvocationState
from .models import ContractModel
from .operations import CapabilityOperation, CapabilityOperations
from .runtime import CapabilityRuntime
from .workflow import WorkflowCapabilityService


class CapabilityExecution(ContractModel):
    id: UUID
    revision: int
    node_id: str
    capability_id: UUID
    capability_version: int
    state: InvocationState
    continuation: Literal["waiting", "resuming", "unknown", "resumed"]
    output: dict[str, JsonValue]
    updated_at: datetime
    can_reconcile: bool


class CapabilityRuntimeApplication:
    """Read, inbound receipts and durable intents; never performs external I/O."""

    def __init__(
        self,
        access: AccessApplication,
        runtime: CapabilityRuntime,
        callbacks: CallbackReceiptService,
        operations: CapabilityOperations | None = None,
        workflow: WorkflowCapabilityService | None = None,
    ) -> None:
        self.access, self.runtime, self.callbacks = access, runtime, callbacks
        self.operations = operations
        self.workflow = workflow

    def executions(self, instance: BusinessInstance) -> tuple[CapabilityExecution, ...]:
        """Instance access is checked by the route; each output also needs invocation read."""
        if self.workflow is None:
            raise CapabilityUnavailable("capability_workflow_unavailable")
        actor, trace = self.access.current_subject(), uuid4()
        result = []
        for occurrence in self.workflow.repository.list(instance.id):
            value = self.runtime.ledger.get(occurrence.invocation_id)
            command = value.command
            if (
                command.instance_id,
                command.business_id,
                command.business_version_id,
                command.deployment_id,
                command.node_id,
            ) != (
                instance.id,
                instance.business_id,
                instance.version_id,
                instance.deployment_id,
                occurrence.node_id,
            ):
                raise CapabilityConflict("workflow_invocation_association")
            try:
                self.runtime.authority.require_operation(value, actor, "read", trace)
            except AccessDeniedError:
                continue
            predicate = command.contract.verification
            can_reconcile = bool(
                self.operations is not None
                and predicate
                and predicate.query
                and value.state in ("result_unknown", "awaiting_event")
            )
            if can_reconcile:
                try:
                    self.runtime.authority.require_operation(value, actor, "reconcile", trace)
                except AccessDeniedError:
                    can_reconcile = False
            result.append(
                CapabilityExecution(
                    id=value.id,
                    revision=value.revision,
                    node_id=command.node_id or occurrence.node_id,
                    capability_id=command.capability.capability_id,
                    capability_version=command.capability.version,
                    state=value.state,
                    continuation=occurrence.state,
                    output=value.output,
                    updated_at=value.updated_at,
                    can_reconcile=can_reconcile,
                )
            )
        return tuple(result)

    def operation_request(self, invocation_id: UUID, request_id: UUID) -> CapabilityOperation:
        self.invocation(invocation_id)
        if self.operations is None:
            raise CapabilityUnavailable("capability_operations_unavailable")
        value = self.operations.repository.find(request_id)
        if (
            value is None
            or value.invocation_id != invocation_id
            or value.actor != self.access.current_subject()
        ):
            raise CapabilityNotFound("capability_operation_not_found")
        return value

    def prepare_operation(
        self,
        invocation_id: UUID,
        *,
        kind: Literal["reconcile", "compensate"],
        expected_revision: int,
        request_id: UUID,
    ) -> CapabilityOperation:
        if self.operations is None:
            raise CapabilityUnavailable("capability_operations_unavailable")
        return self.operations.prepare(
            invocation_id,
            kind=kind,
            actor=self.access.current_subject(),
            expected_revision=expected_revision,
            request_id=request_id,
            trace_id=uuid4(),
        )

    def operation(self, invocation_id: UUID, operation_id: UUID) -> CapabilityOperation:
        self.invocation(invocation_id)
        if self.operations is None:
            raise CapabilityUnavailable("capability_operations_unavailable")
        value = self.operations.get(
            operation_id, actor=self.access.current_subject(), trace_id=uuid4()
        )
        if value.invocation_id != invocation_id:
            raise CapabilityConflict("operation_invocation_mismatch")
        return value

    def invocation(self, invocation_id: UUID) -> Invocation:
        current = self.runtime.ledger.get(invocation_id)
        self.runtime.authority.require_operation(
            current, self.access.current_subject(), "read", uuid4()
        )
        return current

    def receive(
        self,
        invocation_id: UUID,
        body: bytes,
        timestamp: str,
        signature: str,
    ) -> CallbackReceipt:
        return self.callbacks.receive(
            invocation_id,
            body=body,
            timestamp=timestamp,
            signature=signature,
            actor=self.access.current_subject(),
            trace_id=uuid4(),
            now_epoch=int(datetime.now(UTC).timestamp()),
        )
