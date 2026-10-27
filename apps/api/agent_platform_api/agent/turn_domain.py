from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition

type TurnOperation = Literal[
    "turn.accepted", "turn.routing", "turn.completed", "turn.failed", "turn.cancelled"
]


class MessageRequest(Definition):
    expected_conversation_revision: int = Field(ge=1)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    text: str = Field(min_length=1, max_length=16000, pattern=r"[^\s]")


class ConversationMessage(Definition):
    id: UUID
    conversation_id: UUID
    turn_id: UUID
    owner_id: UUID
    role: Literal["user"] = "user"
    text: str = Field(min_length=1, max_length=16000, pattern=r"[^\s]")
    created_at: datetime


class ConversationTurn(Definition):
    id: UUID
    conversation_id: UUID
    conversation_revision: int = Field(ge=1)
    owner_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    message_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    input_hash: str = Field(pattern="^[a-f0-9]{64}$")
    status: Literal["accepted", "routing", "completed", "failed", "cancelled"] = "accepted"
    revision: int = Field(ge=1)
    trace_id: UUID
    created_at: datetime
    updated_at: datetime


class TurnEvent(Definition):
    id: UUID
    turn_id: UUID
    revision: int = Field(ge=1)
    operation: TurnOperation
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class TurnRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def pending_runtime(
        self, limit: int, after: UUID | None = None
    ) -> tuple[ConversationTurn, ...]: ...
    def get(self, identifier: UUID) -> ConversationTurn: ...
    def message(self, identifier: UUID) -> ConversationMessage: ...
    def existing(self, conversation_id: UUID, key: str) -> ConversationTurn | None: ...
    def accept(self, turn: ConversationTurn, message: ConversationMessage) -> None: ...
    def save(self, turn: ConversationTurn, expected: int) -> None: ...
    def messages(
        self, conversation_id: UUID, limit: int, offset: int
    ) -> tuple[ConversationMessage, ...]: ...
    def history(self, identifier: UUID) -> tuple[ConversationTurn, ...]: ...
    def events(self, identifier: UUID) -> tuple[TurnEvent, ...]: ...
