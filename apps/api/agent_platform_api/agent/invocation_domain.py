from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability
from .publication import QueryResult


class QueryInvocationRequest(Definition):
    publication_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9.:-]+$")


class TargetedQueryInvocationRequest(QueryInvocationRequest):
    """An explicit platform target; never inferred from model text or an external engine ID."""

    target_id: UUID


QueryPreparation = TargetedQueryInvocationRequest | QueryInvocationRequest


class AgentInvocation(Definition):
    """A stored admitted request, not an execution result or Business fact."""

    id: UUID
    conversation_id: UUID
    turn_id: UUID
    response_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    response_hash: str | None = Field(
        default=None, pattern="^[a-f0-9]{64}$", exclude_if=lambda value: value is None
    )
    tool_call_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    owner_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    capability: AssembledCapability
    mode: Literal["query"] = "query"
    request: QueryPreparation
    request_hash: str = Field(pattern="^[a-f0-9]{64}$")
    execution_id: UUID
    request_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def exactly_one_source(self) -> Self:
        routed = self.response_id is not None and self.response_hash is not None
        if routed == (self.tool_call_id is not None) or (
            (self.response_id is None) != (self.response_hash is None)
        ):
            raise ValueError("agent_invocation_source_invalid")
        return self


class SessionToolCall(Definition):
    """Platform record of a DSH tool call; the trusted worker is its only writer."""

    id: UUID
    run_id: UUID
    turn_id: UUID
    conversation_id: UUID
    owner_id: UUID
    call_index: int = Field(ge=1)
    seq: int = Field(ge=1)
    dsh_call_id: str = Field(min_length=1, max_length=200)
    tool_name: str = Field(min_length=1, max_length=128)
    capability: AssembledCapability
    kind: Literal["Query", "Action"]
    target_id: UUID | None = None
    input: dict[str, object]
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class QueryReceiptData(Definition):
    kind: Literal["query"] = "query"
    data: QueryResult


class AgentInvocationReceipt(Definition):
    """Exact callback wire; successful delivery is not Business completion."""

    contract: Literal["platform-agent-invocation/1"] = "platform-agent-invocation/1"
    invocation_ref: UUID
    execution_id: UUID
    trace_id: UUID
    mode: Literal["query"] = "query"
    result_ref: UUID
    result: QueryReceiptData


class AgentInvocationRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, identifier: UUID) -> AgentInvocation: ...
    def session_tool_call(self, identifier: UUID) -> SessionToolCall | None: ...
    def existing(self, conversation_id: UUID, key: str) -> AgentInvocation | None: ...
    def save(self, invocation: AgentInvocation) -> None: ...
    def receipt(self, identifier: UUID) -> AgentInvocationReceipt | None: ...
    def save_receipt(self, receipt: AgentInvocationReceipt) -> None: ...
