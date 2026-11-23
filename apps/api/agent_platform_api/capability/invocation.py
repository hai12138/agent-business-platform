"""Durable invocation ledger; entry authorization and external dispatch are separate seams."""

import hashlib
import json
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from pydantic import Field, JsonValue, model_validator

from .contracts import CapabilityContract, CapabilityReference
from .egress import Classification
from .errors import CapabilityConflict, CapabilityError
from .models import ContractModel
from .provider import ProviderResult
from .schema import validate_payload


class InvocationSession(ContractModel):
    conversation_id: UUID
    turn_id: UUID
    tool_call_id: UUID


class InvocationPublicationTest(ContractModel):
    candidate_id: UUID
    request_id: UUID


class InvocationConversationAction(ContractModel):
    conversation_id: UUID
    offer_id: UUID
    confirmation_id: UUID


class InvocationCommand(ContractModel):
    capability: CapabilityReference
    contract: CapabilityContract
    business_id: UUID
    business_version_id: UUID
    deployment_id: UUID
    instance_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    node_id: str | None = Field(
        default=None, min_length=1, max_length=160, exclude_if=lambda value: value is None
    )
    origin: Literal["workflow", "agent_session", "publication_test", "conversation_action"] = Field(
        default="workflow", exclude_if=lambda value: value == "workflow"
    )
    session: InvocationSession | None = Field(default=None, exclude_if=lambda value: value is None)
    publication_test: InvocationPublicationTest | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    conversation_action: InvocationConversationAction | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    service_identity_id: UUID
    initiated_by: UUID
    trace_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=200, pattern="^[A-Za-z0-9_.:-]+$")
    input: dict[str, JsonValue]
    classifications: tuple[Classification, ...] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def origin_matches_its_identity(self) -> "InvocationCommand":
        workflow = self.instance_id is not None and self.node_id is not None
        if self.origin == "workflow":
            valid = (
                workflow
                and self.session is None
                and self.publication_test is None
                and self.conversation_action is None
            )
        elif self.origin == "agent_session":
            valid = (
                self.instance_id is None
                and self.node_id is None
                and self.session is not None
                and self.publication_test is None
                and self.conversation_action is None
            )
        elif self.origin == "conversation_action":
            valid = (
                self.instance_id is None
                and self.node_id is None
                and self.session is None
                and self.publication_test is None
                and self.conversation_action is not None
            )
        else:
            valid = (
                self.instance_id is None
                and self.node_id is None
                and self.session is None
                and self.publication_test is not None
                and self.conversation_action is None
            )
        if not valid:
            raise ValueError("invocation origin does not match its instance, node and session")
        return self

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
    related_invocation_id: UUID | None = Field(default=None, exclude_if=lambda v: v is None)
    callback_receipt_id: UUID | None = Field(default=None, exclude_if=lambda v: v is None)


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

    def accept_event(
        self, invocation_id: UUID, output: dict[str, JsonValue], *, receipt_id: UUID
    ) -> Invocation:
        """Trusted receipt service only; transport proof and current admission precede this seam."""
        with self.repository.transaction():
            value = self.get(invocation_id)
            contract = value.command.contract
            if value.state != "awaiting_event" or contract.event is None:
                raise CapabilityConflict("callback_out_of_order")
            validate_payload(contract.output_schema, output)
            if not (
                contract.kind == "Event" and contract.verification is None
            ) and not self._verified(contract, output):
                raise CapabilityConflict("callback_verification_inconclusive")
            observation = ProviderResult(
                outcome="response", code="callback_verified", output=output
            )
            updated = value.model_copy(
                update={
                    "revision": value.revision + 1,
                    "state": "verified",
                    "updated_at": datetime.now(UTC),
                    "output": output,
                }
            )
            event = self._event(updated, "invocation.callback_verified", observation).model_copy(
                update={"callback_receipt_id": receipt_id}
            )
            return self.repository.save(updated, event, value.revision)

    def retain_callback(
        self, invocation_id: UUID, output: dict[str, JsonValue], *, receipt_id: UUID
    ) -> None:
        """Retain authenticated, correlated late/inconclusive proof without changing state."""
        with self.repository.transaction():
            value = self.get(invocation_id)
            validate_payload(value.command.contract.output_schema, output)
            observation = ProviderResult(outcome="response", code="callback_held", output=output)
            event = self._event(value, "invocation.callback_held", observation).model_copy(
                update={"callback_receipt_id": receipt_id}
            )
            self.repository.append(event)

    def retry_query(self, invocation_id: UUID, observation: ProviderResult) -> bool:
        observation = ProviderResult.model_validate(observation.model_dump(mode="json"))
        with self.repository.transaction():
            value = self.get(invocation_id)
            if (
                value.state != "dispatching"
                or value.command.contract.kind != "Query"
                or observation.outcome != "retryable_failure"
            ):
                return False
            attempts = sum(
                event.operation == "invocation.query_retry" for event in self.events(value.id)
            )
            if attempts >= value.command.contract.max_query_retries:
                return False
            self.repository.append(self._event(value, "invocation.query_retry", observation))
            return True

    def link_compensation(self, invocation_id: UUID, compensation_id: UUID) -> None:
        from .compensation import CompensationPlan

        with self.repository.transaction():
            original, compensation = self.get(invocation_id), self.get(compensation_id)
            expected = CompensationPlan().command(original, compensation.command.contract)
            if (
                expected.fingerprint() != compensation.command.fingerprint()
                or compensation.created_at < original.updated_at
            ):
                raise CapabilityConflict("compensation_mismatch")
            if any(
                event.operation == "invocation.compensation_requested"
                and event.related_invocation_id == compensation_id
                for event in self.events(original.id)
            ):
                return
            self.repository.append(
                self._event(original, "invocation.compensation_requested").model_copy(
                    update={"related_invocation_id": compensation.id}
                )
            )

    def verify(
        self, invocation_id: UUID, query_invocation_id: UUID, *, expected_revision: int
    ) -> Invocation:
        from .verification import VerificationPlan

        with self.repository.transaction():
            value = self.get(invocation_id)
            prior = self.events(invocation_id)
            if any(event.related_invocation_id == query_invocation_id for event in prior):
                return value
            if value.revision != expected_revision:
                raise CapabilityConflict("verification_revision_conflict")
            proof = self.get(query_invocation_id)
            output = VerificationPlan().output(value, proof)
            if output is None:
                self.repository.append(
                    self._event(value, "invocation.verification_inconclusive").model_copy(
                        update={"related_invocation_id": proof.id}
                    )
                )
                return value
            observation = ProviderResult(outcome="response", code="query_verified", output=output)
            updated = value.model_copy(
                update={
                    "revision": value.revision + 1,
                    "state": "verified",
                    "updated_at": datetime.now(UTC),
                    "output": output,
                }
            )
            event = self._event(updated, "invocation.query_verified", observation).model_copy(
                update={"related_invocation_id": proof.id}
            )
            return self.repository.save(updated, event, value.revision)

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
