"""Durable invocation ledger; entry authorization and external dispatch are separate seams."""

import hashlib
import json
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from pydantic import Field, JsonValue

from .contracts import CapabilityContract, CapabilityReference
from .egress import Classification
from .errors import CapabilityConflict, CapabilityError
from .models import ContractModel
from .provider import ProviderResult
from .schema import validate_payload


class InvocationCommand(ContractModel):
    capability: CapabilityReference
    contract: CapabilityContract
    business_id: UUID
    business_version_id: UUID
    deployment_id: UUID
    instance_id: UUID
    node_id: str = Field(min_length=1, max_length=160)
    service_identity_id: UUID
    initiated_by: UUID
    trace_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=200, pattern="^[A-Za-z0-9_.:-]+$")
    input: dict[str, JsonValue]
    classifications: tuple[Classification, ...] = Field(min_length=1, max_length=200)

    def fingerprint(self) -> str:
        payload = self.model_dump(mode="json", exclude={"trace_id"})
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()


InvocationState = Literal[
    "queued", "dispatching", "awaiting_event", "verified", "result_unknown", "failed", "rejected"
]


class Invocation(ContractModel):
    id: UUID
    revision: int = Field(ge=1)
    command: InvocationCommand
    fingerprint: str = Field(pattern="^[a-f0-9]{64}$")
    state: InvocationState
    created_at: datetime
    updated_at: datetime
    output: dict[str, JsonValue] = Field(default_factory=dict)


class InvocationEvent(ContractModel):
    id: UUID
    invocation_id: UUID
    revision: int = Field(ge=1)
    operation: str
    trace_id: UUID
    occurred_at: datetime
    observation: ProviderResult | None = None


class InvocationRepository(Protocol):
    def require_dispatch_boundary(self) -> None: ...
    def transaction(self) -> AbstractContextManager[None]: ...
    def find(self, deployment_id: UUID, key: str) -> Invocation | None: ...
    def get(self, invocation_id: UUID) -> Invocation: ...
    def save(
        self, value: Invocation, event: InvocationEvent, expected: int | None
    ) -> Invocation: ...
    def append(self, event: InvocationEvent) -> None: ...
    def events(self, invocation_id: UUID) -> tuple[InvocationEvent, ...]: ...


class InvocationLedger:
    """Trusted durable commands. This service alone never authorizes or performs provider I/O."""

    def __init__(self, repository: InvocationRepository) -> None:
        self.repository = repository

    def get(self, invocation_id: UUID) -> Invocation:
        return self.repository.get(invocation_id)

    def events(self, invocation_id: UUID) -> tuple[InvocationEvent, ...]:
        self.get(invocation_id)
        return self.repository.events(invocation_id)

    def enqueue(self, command: InvocationCommand) -> Invocation:
        command = InvocationCommand.model_validate(command.model_dump(mode="json"))
        validate_payload(command.contract.input_schema, command.input)
        now = datetime.now(UTC)
        value = Invocation(
            id=uuid4(),
            revision=1,
            command=command,
            fingerprint=command.fingerprint(),
            state="queued",
            created_at=now,
            updated_at=now,
        )
        try:
            with self.repository.transaction():
                previous = self.repository.find(command.deployment_id, command.idempotency_key)
                if previous is not None:
                    return self._same_request(previous, command)
                return self.repository.save(value, self._event(value, "invocation.queued"), None)
        except CapabilityConflict as error:
            if str(error) != "invocation_conflict":
                raise
            previous = self.repository.find(command.deployment_id, command.idempotency_key)
            if previous is None:
                raise
            return self._same_request(previous, command)

    @staticmethod
    def _same_request(previous: Invocation, command: InvocationCommand) -> Invocation:
        if previous.fingerprint != command.fingerprint():
            raise CapabilityConflict("idempotency_conflict")
        return previous

    def begin(self, invocation_id: UUID) -> Invocation | None:
        with self.repository.transaction():
            value = self.get(invocation_id)
            if value.state != "queued":
                return None
            return self._transition(value, "dispatching", "invocation.dispatched")

    def reject(self, invocation_id: UUID) -> Invocation:
        with self.repository.transaction():
            value = self.get(invocation_id)
            if value.state != "queued":
                raise CapabilityConflict("queued_invocation_required")
            return self._transition(value, "rejected", "invocation.rejected")

    def recover(self, invocation_id: UUID, *, observed_revision: int) -> Invocation:
        """Explicit recovery holds uncertain effects; it never resends an external operation."""
        with self.repository.transaction():
            value = self.get(invocation_id)
            if value.revision != observed_revision or value.state != "dispatching":
                raise CapabilityConflict("recovery_conflict")
            return self._transition(value, "result_unknown", "invocation.interrupted")

    def observe(self, invocation_id: UUID, result: ProviderResult) -> Invocation:
        result = ProviderResult.model_validate(result.model_dump(mode="json"))
        with self.repository.transaction():
            value = self.get(invocation_id)
            contract = value.command.contract
            if result.outcome == "response":
                try:
                    validate_payload(contract.output_schema, result.output)
                except CapabilityError:
                    result = ProviderResult(
                        outcome="result_unknown" if contract.kind == "Action" else "failure",
                        code="invalid_output",
                    )
            if value.state != "dispatching":
                # Late evidence cannot authorize progression or replace a previously verified fact.
                self.repository.append(self._event(value, "invocation.late_observation", result))
                return value
            state: InvocationState
            if result.outcome == "response":
                state = "verified" if self._verified(contract, result.output) else "result_unknown"
            elif result.outcome == "pending":
                state = "awaiting_event" if contract.event else "result_unknown"
            elif result.outcome in ("failure", "retryable_failure") and contract.kind != "Action":
                state = "failed"
            else:
                state = "result_unknown"
            return self._transition(value, state, "invocation.observed", result)

    @staticmethod
    def _verified(contract: CapabilityContract, output: dict[str, JsonValue]) -> bool:
        predicate = contract.verification
        if predicate is None:
            return contract.kind == "Query"
        if predicate.query is not None:
            return False  # A declared verification Query must run independently before resolution.
        current: JsonValue = output
        for part in predicate.field_path:
            if not isinstance(current, dict) or part not in current:
                return False
            current = current[part]
        # bool is an int subclass in Python; contract comparisons must not conflate them.
        return type(current) is type(predicate.expected) and current == predicate.expected

    def _transition(
        self,
        value: Invocation,
        state: InvocationState,
        operation: str,
        observation: ProviderResult | None = None,
    ) -> Invocation:
        updated = value.model_copy(
            update={
                "revision": value.revision + 1,
                "state": state,
                "updated_at": datetime.now(UTC),
                "output": observation.output
                if observation and state == "verified"
                else value.output,
            }
        )
        return self.repository.save(
            updated, self._event(updated, operation, observation), value.revision
        )

    @staticmethod
    def _event(
        value: Invocation,
        operation: str,
        observation: ProviderResult | None = None,
    ) -> InvocationEvent:
        return InvocationEvent(
            id=uuid4(),
            invocation_id=value.id,
            revision=value.revision,
            operation=operation,
            trace_id=value.command.trace_id,
            occurred_at=datetime.now(UTC),
            observation=observation,
        )
