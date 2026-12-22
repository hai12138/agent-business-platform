from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition


class ConversationRequest(Definition):
    configuration_id: UUID
    channel: Literal["web", "h5", "wechat"]
    title: str = Field(min_length=1, max_length=200)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")


class Conversation(Definition):
    id: UUID
    owner_id: UUID
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    configuration_id: UUID
    entry_revision: int = Field(ge=1)
    entry_digest: str = Field(pattern="^[a-f0-9]{64}$")
    mode: Literal["candidate_test", "runtime"]
    channel: Literal["web", "h5", "wechat"]
    title: str = Field(min_length=1, max_length=200)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    request_hash: str = Field(pattern="^[a-f0-9]{64}$")
    status: Literal["active", "archived"] = "active"
    revision: int = Field(ge=1)
    trace_id: UUID
    created_at: datetime
    updated_at: datetime


class ConversationEvent(Definition):
    id: UUID
    conversation_id: UUID
    revision: int = Field(ge=1)
    operation: Literal["conversation.created", "conversation.archived"]
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class ConversationRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, identifier: UUID) -> Conversation: ...
    def existing(self, owner_id: UUID, key: str) -> Conversation | None: ...
    def list_owned(
        self,
        owner_id: UUID,
        include_archived: bool,
        limit: int,
        offset: int,
        agent_id: UUID | None = None,
        mode: str | None = None,
        newest: bool = False,
        channels: tuple[str, ...] | None = None,
    ) -> tuple[Conversation, ...]: ...
    def save(self, conversation: Conversation, expected: int) -> None: ...
    def history(self, identifier: UUID) -> tuple[Conversation, ...]: ...
    def events(self, identifier: UUID) -> tuple[ConversationEvent, ...]: ...
