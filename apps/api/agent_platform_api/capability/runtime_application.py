from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.application import AccessApplication

from .callback_types import CallbackReceipt
from .callbacks import CallbackReceiptService
from .invocation import Invocation
from .runtime import CapabilityRuntime


class CapabilityRuntimeApplication:
    """Read/inbound receipts only; callers cannot replace context or dispatch external writes."""

    def __init__(
        self,
        access: AccessApplication,
        runtime: CapabilityRuntime,
        callbacks: CallbackReceiptService,
    ) -> None:
        self.access, self.runtime, self.callbacks = access, runtime, callbacks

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
