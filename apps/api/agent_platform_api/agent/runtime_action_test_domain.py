"""Action TEST Human selection and delivery facts, never passing execution evidence."""

from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition
from agent_platform_api.dsh.profile import ForwardingPayload

from .action_execution_domain import ConversationActionReceipt


class AgentRuntimeActionSelection(Definition):
    claim_id: UUID
    claim_hash: str = Field(pattern="^[a-f0-9]{64}$")
    attempt_id: UUID
    offer_id: UUID
    offer_hash: str = Field(pattern="^[a-f0-9]{64}$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRuntimeActionConfirmation(Definition):
    claim_id: UUID
    selection_hash: str = Field(pattern="^[a-f0-9]{64}$")
    invocation_id: UUID
    invocation_hash: str = Field(pattern="^[a-f0-9]{64}$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRuntimeActionDelivery(Definition):
    claim_id: UUID
    attempt_id: UUID
    confirmation_hash: str = Field(pattern="^[a-f0-9]{64}$")
    invocation_id: UUID
    invocation_hash: str = Field(pattern="^[a-f0-9]{64}$")
    execution_link_id: UUID
    execution_link_hash: str = Field(pattern="^[a-f0-9]{64}$")
    receipt: ConversationActionReceipt
    receipt_hash: str = Field(pattern="^[a-f0-9]{64}$")
    gateway_version: Literal["1.1.0"] = "1.1.0"
    gateway_payload_sha256: ForwardingPayload = (
        "fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05"
    )
    gateway_result_hash: str = Field(pattern="^[a-f0-9]{64}$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


type AgentRuntimeActionTestOperation = Literal[
    "runtime.action_test_offered",
    "runtime.action_test_confirmed",
    "runtime.action_test_delivered",
]


class AgentRuntimeActionTestEvent(Definition):
    id: UUID
    claim_id: UUID
    operation: AgentRuntimeActionTestOperation
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class AgentRuntimeActionTestRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def selection(self, claim_id: UUID) -> AgentRuntimeActionSelection | None: ...
    def add_selection(self, selection: AgentRuntimeActionSelection) -> None: ...
    def confirmation(self, claim_id: UUID) -> AgentRuntimeActionConfirmation | None: ...
    def add_confirmation(self, confirmation: AgentRuntimeActionConfirmation) -> None: ...
    def delivery(self, claim_id: UUID) -> AgentRuntimeActionDelivery | None: ...
    def add_delivery(self, delivery: AgentRuntimeActionDelivery) -> None: ...
    def events(self, claim_id: UUID) -> tuple[AgentRuntimeActionTestEvent, ...]: ...
