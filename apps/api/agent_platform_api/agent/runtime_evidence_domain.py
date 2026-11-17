"""Immutable TEST requests and execution evidence; never automatic runtime deployment."""

from contextlib import AbstractContextManager
from datetime import datetime
from typing import Annotated, Literal, Protocol, Self
from uuid import UUID

from pydantic import ConfigDict, Field, StringConstraints, model_validator

from agent_platform_api.business.domain import Definition
from agent_platform_api.dsh.profile import ForwardingPayload

from .domain import AssembledCapability
from .model_policy import AgentTestModelEvidence


class AgentRuntimeTestRequest(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    expected_configuration_revision: int = Field(ge=1)
    channel: Literal["web", "h5"]
    # Use Conversation's canonical text before a claim is pinned; never rewrite stored claims.
    user_input: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=16000, pattern=r"[^\s]"),
    ]
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")


class AgentRuntimeTestClaim(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    id: UUID
    configuration_id: UUID
    configuration_revision: int = Field(ge=1)
    configuration_digest: str = Field(pattern="^[a-f0-9]{64}$")
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    capabilities: tuple[AssembledCapability, ...] = Field(min_length=1, max_length=100)
    model_evidence: AgentTestModelEvidence
    model_evidence_hash: str = Field(pattern="^[a-f0-9]{64}$")
    environment: Literal["TEST"] = "TEST"
    channel: Literal["web", "h5"]
    user_input: str = Field(min_length=1, max_length=16000)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRuntimeTestAttempt(Definition):
    id: UUID
    claim_id: UUID
    claim_hash: str = Field(pattern="^[a-f0-9]{64}$")
    conversation_id: UUID
    turn_id: UUID
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRuntimeTestDispatch(Definition):
    claim_id: UUID
    attempt_id: UUID
    invocation_id: UUID
    invocation_hash: str = Field(pattern="^[a-f0-9]{64}$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRuntimeQueryCoverage(Definition):
    """One selected Query scenario, never a claim that every assembled Action was executed."""

    kind: Literal["selected_query"] = "selected_query"
    capability: AssembledCapability
    channel: Literal["web", "h5"]


class AgentRuntimeTestResult(Definition):
    """Passing observation produced by the trusted worker, not a caller-submitted result."""

    id: UUID
    claim_id: UUID
    claim_hash: str = Field(pattern="^[a-f0-9]{64}$")
    attempt_id: UUID
    conversation_id: UUID
    turn_id: UUID
    response_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    response_hash: str | None = Field(
        default=None, pattern="^[a-f0-9]{64}$", exclude_if=lambda value: value is None
    )
    tool_call_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    invocation_id: UUID
    invocation_hash: str = Field(pattern="^[a-f0-9]{64}$")
    execution_id: UUID
    receipt_ref: UUID
    receipt_hash: str = Field(pattern="^[a-f0-9]{64}$")
    model_evidence_hash: str = Field(pattern="^[a-f0-9]{64}$")
    gateway_version: Literal["1.1.0"] = "1.1.0"
    gateway_payload_sha256: ForwardingPayload = (
        "fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05"
    )
    gateway_result_hash: str = Field(pattern="^[a-f0-9]{64}$")
    coverage: AgentRuntimeQueryCoverage
    state: Literal["passed"] = "passed"
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def exactly_one_source(self) -> Self:
        routed = self.response_id is not None and self.response_hash is not None
        if routed == (self.tool_call_id is not None) or (
            (self.response_id is None) != (self.response_hash is None)
        ):
            raise ValueError("agent_runtime_test_source_invalid")
        return self


type AgentRuntimeEvidenceOperation = Literal[
    "runtime.test_requested", "runtime.test_started", "runtime.test_prepared", "runtime.test_passed"
]


class AgentRuntimeEvidenceEvent(Definition):
    id: UUID
    claim_id: UUID
    operation: AgentRuntimeEvidenceOperation = "runtime.test_requested"
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class AgentRuntimeEvidenceRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def claim(self, identifier: UUID) -> AgentRuntimeTestClaim: ...
    def existing(
        self, configuration_id: UUID, actor_id: UUID, key: str
    ) -> AgentRuntimeTestClaim | None: ...
    def add_claim(self, claim: AgentRuntimeTestClaim) -> None: ...
    def latest_claims(
        self, configuration_id: UUID, actor_id: UUID, limit: int
    ) -> tuple[AgentRuntimeTestClaim, ...]: ...
    def attempt(self, identifier: UUID) -> AgentRuntimeTestAttempt | None: ...
    def add_attempt(self, attempt: AgentRuntimeTestAttempt) -> None: ...
    def dispatch(self, identifier: UUID) -> AgentRuntimeTestDispatch | None: ...
    def add_dispatch(self, dispatch: AgentRuntimeTestDispatch) -> None: ...
    def result(self, identifier: UUID) -> AgentRuntimeTestResult | None: ...
    def result_by_id(self, identifier: UUID) -> AgentRuntimeTestResult: ...
    def add_result(self, result: AgentRuntimeTestResult) -> None: ...
    def events(self, identifier: UUID) -> tuple[AgentRuntimeEvidenceEvent, ...]: ...
