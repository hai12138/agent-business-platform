"""Conversation-owned Human confirmation, never candidate publication TEST intent."""

from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition
from agent_platform_api.runtime.domain import FieldValue
from agent_platform_api.runtime.query_models import ReturnInfo

from .action_projection import EnterpriseActionTarget, StartTarget, TaskTarget
from .domain import AssembledCapability
from .invocation_domain import SessionToolCall


class StartActionPreparation(Definition):
    publication_id: UUID
    target: StartTarget
    fields: dict[str, FieldValue] = Field(default_factory=dict, max_length=200)
    expected_conversation_revision: int = Field(ge=1)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9.:-]+$")


class TaskActionPreparation(Definition):
    publication_id: UUID
    target: TaskTarget
    expected_task_revision: int = Field(ge=1)
    fields: dict[str, FieldValue] = Field(default_factory=dict, max_length=200)
    target_user_id: UUID | None = None
    comment: str = Field(default="", max_length=500, pattern=r"^[^\x00]*$")
    expected_conversation_revision: int = Field(ge=1)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9.:-]+$")


class EnterpriseActionPreparation(Definition):
    publication_id: UUID
    target: EnterpriseActionTarget
    fields: dict[str, FieldValue] = Field(default_factory=dict, max_length=200)
    expected_conversation_revision: int = Field(ge=1)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9.:-]+$")


type ActionPreparation = (
    StartActionPreparation | TaskActionPreparation | EnterpriseActionPreparation
)


class ActionOffer(Definition):
    id: UUID
    conversation_id: UUID
    conversation_revision: int = Field(ge=1)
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
    request: ActionPreparation
    request_hash: str = Field(pattern="^[a-f0-9]{64}$")
    projection_hash: str = Field(pattern="^[a-f0-9]{64}$")
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def exactly_one_source(self) -> Self:
        routed = self.response_id is not None and self.response_hash is not None
        if routed == (self.tool_call_id is not None) or (
            (self.response_id is None) != (self.response_hash is None)
        ):
            raise ValueError("action_offer_source_invalid")
        return self


class OfferContextField(Definition):
    id: UUID
    label: str
    value: FieldValue
    # `value` is then an attachment id; show `file_name`, never the id
    is_file: bool = False
    file_name: str | None = None


class OfferContext(Definition):
    """The application a task offer acts on, as the current person may see it."""

    applicant_name: str | None = None
    fields: tuple[OfferContextField, ...] = ()
    returned: ReturnInfo | None = Field(default=None, exclude_if=lambda value: value is None)


class ActionConfirmationRequest(Definition):
    offer_hash: str = Field(pattern="^[a-f0-9]{64}$")
    expected_conversation_revision: int = Field(ge=1)
    confirmed: Literal[True]
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9.:-]+$")


class ConfirmedActionInvocation(Definition):
    """A retained explicit Human cause. No command has been enqueued by confirmation."""

    id: UUID
    offer_id: UUID
    offer_hash: str = Field(pattern="^[a-f0-9]{64}$")
    conversation_id: UUID
    turn_id: UUID
    owner_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    capability: AssembledCapability
    mode: Literal["action"] = "action"
    request: ActionConfirmationRequest
    request_hash: str = Field(pattern="^[a-f0-9]{64}$")
    execution_id: UUID
    request_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class ActionConfirmationEvent(Definition):
    id: UUID
    offer_id: UUID
    invocation_id: UUID | None
    operation: Literal["conversation_action.offered", "conversation_action.confirmed"]
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class ActionConfirmationRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def offer(self, identifier: UUID) -> ActionOffer: ...
    def existing_offer(self, conversation_id: UUID, key: str) -> ActionOffer | None: ...
    def add_offer(self, offer: ActionOffer) -> None: ...
    def session_tool_call(self, identifier: UUID) -> SessionToolCall | None: ...
    def get(self, identifier: UUID) -> ConfirmedActionInvocation: ...
    def confirmation(self, offer_id: UUID) -> ConfirmedActionInvocation | None: ...
    def existing(self, conversation_id: UUID, key: str) -> ConfirmedActionInvocation | None: ...
    def add_confirmation(self, invocation: ConfirmedActionInvocation) -> None: ...
    def events(self, offer_id: UUID) -> tuple[ActionConfirmationEvent, ...]: ...


class ExecutedActionAuthority(Protocol):
    """Trusted current-authority read of an existing execution, without dispatch."""

    def authorize_retained(
        self, invocation: ConfirmedActionInvocation, *, subject: Subject, trace_id: UUID
    ) -> bool:
        """Return False only when no execution association exists; otherwise authorize or raise."""
        ...
