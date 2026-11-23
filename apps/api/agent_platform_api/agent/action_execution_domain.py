from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition

from .action_confirmation_domain import ConfirmedActionInvocation


class ActionTestAdmission(Protocol):
    def require(self, claim_id: UUID, invocation: ConfirmedActionInvocation) -> None: ...


class ConversationActionExecutionLink(Definition):
    """An immutable reference to the original S3 command, not a copy of its mutable outcome."""

    id: UUID
    invocation_id: UUID
    invocation_hash: str = Field(pattern="^[a-f0-9]{64}$")
    offer_id: UUID
    owner_id: UUID
    command_id: UUID
    command_hash: str = Field(pattern="^[a-f0-9]{64}$")
    instance_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class EnterpriseActionExecutionLink(Definition):
    """An immutable reference to the capability invocation that carries the external write."""

    id: UUID
    invocation_id: UUID
    offer_id: UUID
    owner_id: UUID
    capability_invocation_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class ActionCommandResult(Definition):
    kind: Literal["action", "enterprise_action"] = "action"
    command_ref: UUID
    state: Literal["pending", "dispatching", "succeeded", "failed", "outcome_unknown"]


class ConversationActionReceipt(Definition):
    contract: Literal["platform-agent-invocation/1"] = "platform-agent-invocation/1"
    invocation_ref: UUID
    execution_id: UUID
    trace_id: UUID
    mode: Literal["action"] = "action"
    result_ref: UUID
    result: ActionCommandResult


class ActionExecutionEvent(Definition):
    id: UUID
    link_id: UUID
    invocation_id: UUID
    command_id: UUID
    actor_id: UUID
    trace_id: UUID
    operation: Literal["conversation_action.enqueued"] = "conversation_action.enqueued"
    occurred_at: datetime


class ActionExecutionRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def test_claim(self, invocation_id: UUID) -> UUID | None: ...
    def get(self, invocation_id: UUID) -> ConversationActionExecutionLink: ...
    def find(self, invocation_id: UUID) -> ConversationActionExecutionLink | None: ...
    def add(self, link: ConversationActionExecutionLink) -> None: ...
    def find_enterprise(self, invocation_id: UUID) -> EnterpriseActionExecutionLink | None: ...
    def add_enterprise(self, link: EnterpriseActionExecutionLink) -> None: ...
    def events(self, invocation_id: UUID) -> tuple[ActionExecutionEvent, ...]: ...
