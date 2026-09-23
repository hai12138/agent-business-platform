from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.authorization.application import AccessApplication

from .callback_types import CallbackReceipt
from .callbacks import CallbackReceiptService
from .errors import CapabilityConflict, CapabilityUnavailable
from .invocation import Invocation
from .operations import CapabilityOperation, CapabilityOperations
from .runtime import CapabilityRuntime


class CapabilityRuntimeApplication:
    """Read, inbound receipts and durable intents; never performs external I/O."""

    def __init__(
        self,
        access: AccessApplication,
        runtime: CapabilityRuntime,
        callbacks: CallbackReceiptService,
        operations: CapabilityOperations | None = None,
    ) -> None:
        self.access, self.runtime, self.callbacks = access, runtime, callbacks
        self.operations = operations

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
