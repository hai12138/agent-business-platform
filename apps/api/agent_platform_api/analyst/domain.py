from contextlib import AbstractContextManager
from datetime import datetime
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Blueprint, Definition
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.proposals import Interview


class AnalystError(ModelingError):
    """The modeling conversation did not change any accepted Business fact."""


class AnalystStart(Definition):
    name: str = Field(min_length=1, max_length=160)
    goal: str = Field(min_length=1, max_length=4000)
    channel: Literal["web", "h5"]
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")


class AnalystMessageRequest(Definition):
    expected_conversation_revision: int = Field(ge=1, strict=True)
    expected_business_revision: int = Field(ge=1, strict=True)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    text: str = Field(min_length=1, max_length=8000, pattern=r"[^\s]")


class AnalystConversation(Definition):
    id: UUID
    owner_id: UUID
    business_id: UUID
    request: AnalystStart
    request_hash: str = Field(pattern="^[a-f0-9]{64}$")
    revision: int = Field(ge=1)
    status: Literal["active", "archived"] = "active"
    trace_id: UUID
    created_at: datetime
    updated_at: datetime


class AnalystMessage(Definition):
    id: UUID
    conversation_id: UUID
    turn_id: UUID
    owner_id: UUID
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=16000, pattern=r"[^\s]")
    created_at: datetime


QuestionText = Annotated[str, Field(min_length=1, max_length=1000, pattern=r"[^\s]")]


class Questions(Definition):
    kind: Literal["questions"] = "questions"
    questions: tuple[QuestionText, ...] = Field(min_length=1, max_length=12)


class StructuredInterview(Definition):
    kind: Literal["interview"] = "interview"
    interview: Interview


AnalystResponse = Annotated[Questions | StructuredInterview, Field(discriminator="kind")]


class AnalystConfirmationRequest(Definition):
    proposal_id: UUID
    expected_conversation_revision: int = Field(ge=1, strict=True)
    expected_business_revision: int = Field(ge=1, strict=True)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")


class AnalystRevisionRequest(Definition):
    expected_conversation_revision: int = Field(ge=1, strict=True)
    expected_business_revision: int = Field(ge=1, strict=True)


class AnalystRejectionRequest(AnalystRevisionRequest):
    proposal_id: UUID


class AnalystCancellationRequest(Definition):
    expected_conversation_revision: int = Field(ge=1, strict=True)
    expected_turn_revision: int = Field(ge=1, strict=True)


class AnalystArchiveRequest(Definition):
    expected_conversation_revision: int = Field(ge=1, strict=True)


class AnalystBindingRequest(AnalystRevisionRequest):
    requirement_id: UUID
    resource_id: UUID
    resource_version: str = Field(min_length=1, max_length=200)


class AnalystConfirmation(Definition):
    id: UUID
    conversation_id: UUID
    turn_id: UUID
    business_id: UUID
    proposal_id: UUID
    actor_id: UUID
    request: AnalystConfirmationRequest
    request_hash: str = Field(pattern="^[a-f0-9]{64}$")
    business_revision: int = Field(ge=2)
    trace_id: UUID
    created_at: datetime


class AnalystEvent(Definition):
    id: UUID
    conversation_id: UUID
    owner_id: UUID
    turn_id: UUID | None
    revision: int | None
    confirmation_id: UUID | None
    operation: Literal[
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
        "analyst.questions",
        "analyst.proposal",
        "analyst.confirmed",
        "analyst.cancelled",
        "analyst.failed",
        "analyst.archived",
    ]
    trace_id: UUID
    occurred_at: datetime


class AnalystGenerationContext(Definition):
    """Authoritative draft is separate from untrusted conversational text."""

    pool_kind: Literal["platform_ai"] = "platform_ai"
    task: Literal["business_modeling"] = "business_modeling"
    model_policy_ref: Literal["s5-platform-modeling-test@1"] = "s5-platform-modeling-test@1"
    evidence_kind: Literal["test_adapter"] = "test_adapter"
    business_id: UUID
    business_revision: int = Field(ge=1)
    authoritative_draft: Blueprint
    message: AnalystMessage
    conversation_history: tuple[AnalystMessage, ...] = Field(max_length=100)


class AnalystGenerationJob(Definition):
    id: UUID
    turn_id: UUID
    context_hash: str = Field(pattern="^[a-f0-9]{64}$")
    context: AnalystGenerationContext


class AnalystGenerationResult(Definition):
    job_id: UUID
    turn_id: UUID
    context_hash: str = Field(pattern="^[a-f0-9]{64}$")
    response: AnalystResponse


class AnalystTurn(Definition):
    id: UUID
    conversation_id: UUID
    owner_id: UUID
    business_id: UUID
    request: AnalystMessageRequest
    input_hash: str = Field(pattern="^[a-f0-9]{64}$")
    message_id: UUID
    revision: int = Field(ge=1)
    status: Literal["accepted", "generating", "questions", "proposal", "cancelled", "failed"] = (
        "accepted"
    )
    evidence_kind: Literal["test_adapter"] = "test_adapter"
    job: AnalystGenerationJob | None = None
    questions: tuple[QuestionText, ...] = ()
    proposal_id: UUID | None = None
    result_hash: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    trace_id: UUID
    created_at: datetime
    updated_at: datetime


class AnalystRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, identifier: UUID) -> AnalystConversation: ...
    def existing(self, owner_id: UUID, key: str) -> AnalystConversation | None: ...
    def create(self, conversation: AnalystConversation) -> None: ...
    def archive(self, conversation: AnalystConversation, expected: int) -> None: ...
    def archive_record(self, conversation_id: UUID) -> AnalystConversation | None: ...
    def turn(self, conversation_id: UUID, identifier: UUID) -> AnalystTurn: ...
    def existing_turn(self, conversation_id: UUID, key: str) -> AnalystTurn | None: ...
    def pending(self, limit: int = 100) -> tuple[AnalystTurn, ...]: ...
    def save_turn(
        self, turn: AnalystTurn, expected: int, message: AnalystMessage | None = None
    ) -> None: ...
    def messages(self, conversation_id: UUID) -> tuple[AnalystMessage, ...]: ...
    def context_messages(
        self, conversation_id: UUID, through_message_id: UUID, limit: int = 100
    ) -> tuple[AnalystMessage, ...]: ...
    def confirmation(self, conversation_id: UUID, key: str) -> AnalystConfirmation | None: ...
    def confirm(self, confirmation: AnalystConfirmation) -> None: ...
    def events(self, conversation_id: UUID) -> tuple[AnalystEvent, ...]: ...
