import hashlib
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError

from .authorization import CapabilityAuthorization
from .callback_types import CallbackEvent, CallbackReceipt
from .contracts import CapabilityContract, CapabilityReference
from .errors import CapabilityConflict, CapabilityError
from .invocation import Invocation, InvocationLedger
from .runtime import ProviderFactory
from .service import CapabilityRegistry


class CallbackVerifierPort(Protocol):
    def verify(
        self,
        *,
        reference: CapabilityReference,
        contract: CapabilityContract,
        body: bytes,
        timestamp: str,
        signature: str,
        actor: Subject,
        now_epoch: int,
    ) -> CallbackEvent: ...


class CallbackFactory(ProviderFactory, Protocol):
    def callback(self, contract: CapabilityContract) -> CallbackVerifierPort: ...


class CallbackRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def find(self, source_id: UUID, event_id: UUID) -> CallbackReceipt | None: ...
    def save(self, receipt: CallbackReceipt) -> CallbackReceipt: ...


class CallbackReceiptService:
    def __init__(
        self,
        repository: CallbackRepository,
        ledger: InvocationLedger,
        registry: CapabilityRegistry,
        authority: CapabilityAuthorization,
        providers: CallbackFactory,
    ) -> None:
        self.repository, self.ledger, self.registry = repository, ledger, registry
        self.authority, self.providers = authority, providers

    def receive(
        self,
        invocation_id: UUID,
        *,
        body: bytes,
        timestamp: str,
        signature: str,
        actor: Subject,
        trace_id: UUID,
        now_epoch: int,
    ) -> CallbackReceipt:
        """Actor is verified by the entry facade; body cannot supply authority or Business IDs."""
        with self.repository.transaction():
            current: Invocation | None = None
            verified: CallbackEvent | None = None
            try:
                current = self.ledger.get(invocation_id)
                command = current.command
                value = self.registry.resolve(
                    command.capability.capability_id, command.capability.version
                )
                if value.contract is None or value.contract.digest() != command.contract.digest():
                    raise CapabilityConflict("published_contract_mismatch")
                self.authority.require_operation(current, actor, "receive_event", trace_id)
                self.authority.require_execution(command)
                self.providers.resolve(command.contract)
                verified = self.providers.callback(command.contract).verify(
                    reference=command.capability,
                    contract=command.contract,
                    body=body,
                    timestamp=timestamp,
                    signature=signature,
                    actor=actor,
                    now_epoch=now_epoch,
                )
                if verified.invocation_id != current.id:
                    verified = None  # Invalid association must not reserve the real event's key.
                    raise CapabilityConflict("callback_correlation_mismatch")
                previous = self.repository.find(verified.provider.source_id, verified.event_id)
                if previous is not None:
                    if previous.fingerprint == verified.fingerprint():
                        return previous
                    verified = None  # Do not overwrite the source/event's first durable receipt.
                    raise CapabilityConflict("callback_idempotency_conflict")
                if current.state != "awaiting_event":
                    raise CapabilityConflict("callback_out_of_order")
                receipt = CallbackReceipt(
                    id=uuid4(),
                    invocation_id=current.id,
                    known_invocation_id=current.id,
                    event_id=verified.event_id,
                    source_id=verified.provider.source_id,
                    fingerprint=verified.fingerprint(),
                    actor=actor,
                    trace_id=trace_id,
                    state="accepted",
                    code="callback_verified",
                    created_at=datetime.now(UTC),
                )
                self.ledger.accept_event(current.id, verified.output, receipt_id=receipt.id)
                return self.repository.save(receipt)
            except (CapabilityError, AccessDeniedError) as error:
                receipt = CallbackReceipt(
                    id=uuid4(),
                    invocation_id=invocation_id,
                    known_invocation_id=current.id if current else None,
                    event_id=verified.event_id if verified else None,
                    source_id=verified.provider.source_id if verified else None,
                    fingerprint=verified.fingerprint()
                    if verified
                    else hashlib.sha256(body).hexdigest(),
                    actor=actor,
                    trace_id=trace_id,
                    state="quarantined",
                    code="callback_access_denied"
                    if isinstance(error, AccessDeniedError)
                    else str(error),
                    created_at=datetime.now(UTC),
                )
                if verified is not None and current is not None:
                    self.ledger.retain_callback(current.id, verified.output, receipt_id=receipt.id)
                return self.repository.save(receipt)
