from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from pydantic import Field

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError

from .errors import CapabilityConflict, CapabilityError
from .invocation import Invocation, InvocationState
from .models import ContractModel
from .runtime import CapabilityRuntime


class CapabilityOperation(ContractModel):
    """An operator attempt, not the outcome or permission of its Business invocation."""

    id: UUID
    request_id: UUID
    kind: Literal["reconcile", "compensate"]
    invocation_id: UUID
    expected_revision: int = Field(ge=1)
    actor: Subject
    trace_id: UUID
    revision: int = Field(default=1, ge=1)
    state: Literal["queued", "running", "completed", "unknown", "rejected"] = "queued"
    created_at: datetime
    updated_at: datetime
    result_invocation_id: UUID | None = None
    result_state: InvocationState | None = None


class CapabilityOperationRepository(Protocol):
    def require_dispatch_boundary(self) -> None: ...
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, operation_id: UUID) -> CapabilityOperation: ...
    def find(self, request_id: UUID) -> CapabilityOperation | None: ...
    def pending(
        self, limit: int = 100, *, invocation_ids: tuple[UUID, ...] | None = None
    ) -> tuple[CapabilityOperation, ...]: ...
    def save(self, value: CapabilityOperation, expected: int | None) -> CapabilityOperation: ...
    def events(self, operation_id: UUID) -> tuple[CapabilityOperation, ...]: ...


class CapabilityOperations:
    def __init__(
        self, repository: CapabilityOperationRepository, runtime: CapabilityRuntime
    ) -> None:
        self.repository, self.runtime = repository, runtime

    def prepare(
        self,
        invocation_id: UUID,
        *,
        kind: Literal["reconcile", "compensate"],
        actor: Subject,
        expected_revision: int,
        request_id: UUID,
        trace_id: UUID,
    ) -> CapabilityOperation:
        now = datetime.now(UTC)
        value = CapabilityOperation(
            id=uuid4(),
            request_id=request_id,
            kind=kind,
            invocation_id=invocation_id,
            expected_revision=expected_revision,
            actor=actor,
            trace_id=trace_id,
            created_at=now,
            updated_at=now,
        )
        error: CapabilityError | AccessDeniedError | None = None
        with self.repository.transaction():
            try:
                current = self.runtime.ledger.get(invocation_id)
                self.runtime.authority.require_operation(current, actor, kind, trace_id)
                previous = self.repository.find(request_id)
                if previous is not None:
                    if (
                        previous.kind,
                        previous.invocation_id,
                        previous.actor,
                        previous.expected_revision,
                    ) != (kind, invocation_id, actor, expected_revision):
                        raise CapabilityConflict("operation_idempotency_conflict")
                    return previous
                self._admit(value)
                value = self.repository.save(value, None)
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        return value

    def get(self, operation_id: UUID, *, actor: Subject, trace_id: UUID) -> CapabilityOperation:
        value = self.repository.get(operation_id)
        invocation = self.runtime.ledger.get(value.invocation_id)
        self.runtime.authority.require_operation(invocation, actor, "read", trace_id)
        return value

    def _admit(self, value: CapabilityOperation) -> None:
        current = self.runtime.ledger.get(value.invocation_id)
        self.runtime.authority.require_operation(current, value.actor, value.kind, value.trace_id)
        self.runtime.require_current(current.id)
        if current.revision != value.expected_revision:
            raise CapabilityConflict("operation_invocation_revision_conflict")
        if value.kind == "reconcile":
            predicate = current.command.contract.verification
            if (
                current.state not in ("result_unknown", "awaiting_event")
                or predicate is None
                or predicate.query is None
            ):
                raise CapabilityConflict("verification_query_unavailable")
        elif current.state != "verified" or current.command.contract.compensation is None:
            raise CapabilityConflict("compensation_unavailable")

    def dispatch(self, operation_id: UUID) -> CapabilityOperation:
        self.repository.require_dispatch_boundary()
        with self.repository.transaction():
            current = self.repository.get(operation_id)
            if current.state != "queued":
                return current
            try:
                self._admit(current)
            except (CapabilityError, AccessDeniedError):
                return self._transition(current, "rejected")
            claimed = self._transition(current, "running")
        # Durable claim is visible before the existing service performs external I/O.
        result: Invocation | None = None
        state: Literal["completed", "unknown", "rejected"] = "completed"
        try:
            if claimed.kind == "reconcile":
                result = self.runtime.reconcile(
                    claimed.invocation_id,
                    actor=claimed.actor,
                    expected_revision=claimed.expected_revision,
                    attempt_id=claimed.id,
                    trace_id=claimed.trace_id,
                )
            else:
                result = self.runtime.compensate(
                    claimed.invocation_id,
                    actor=claimed.actor,
                    expected_revision=claimed.expected_revision,
                    trace_id=claimed.trace_id,
                )
        except (CapabilityError, AccessDeniedError):
            state = "rejected"
        except Exception:
            state = "unknown"
        with self.repository.transaction():
            current = self.repository.get(operation_id)
            if current.state != "running" or current.revision != claimed.revision:
                return current
            return self._transition(current, state, result)

    def run_once(self, limit: int = 100) -> tuple[CapabilityOperation, ...]:
        return tuple(self.dispatch(value.id) for value in self.repository.pending(limit))

    def _transition(
        self,
        value: CapabilityOperation,
        state: Literal["running", "completed", "unknown", "rejected"],
        result: Invocation | None = None,
    ) -> CapabilityOperation:
        return self.repository.save(
            value.model_copy(
                update={
                    "revision": value.revision + 1,
                    "state": state,
                    "updated_at": datetime.now(UTC),
                    "result_invocation_id": result.id if result else None,
                    "result_state": result.state if result else None,
                }
            ),
            value.revision,
        )
