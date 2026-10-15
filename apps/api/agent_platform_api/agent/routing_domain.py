from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability
from .router import RoutingDecision


class RoutingClaim(Definition):
    id: UUID
    turn_id: UUID
    turn_revision: Literal[2] = 2
    conversation_id: UUID
    owner_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    message_id: UUID
    input_hash: str = Field(pattern="^[a-f0-9]{64}$")
    context_hash: str = Field(pattern="^[a-f0-9]{64}$")
    allowed: tuple[AssembledCapability, ...]
    evidence_kind: Literal["test_adapter", "real_provider"]
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AssistantResponse(Definition):
    id: UUID
    claim_id: UUID
    turn_id: UUID
    turn_revision: Literal[3] = 3
    conversation_id: UUID
    owner_id: UUID
    role: Literal["assistant"] = "assistant"
    decision: RoutingDecision
    text: str = Field(min_length=1, max_length=16000)
    text_trust: Literal["untrusted"] = "untrusted"
    evidence_kind: Literal["test_adapter", "real_provider"]
    business_effect: Literal["none"] = "none"
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class RoutingRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def claim_for_turn(self, turn_id: UUID) -> RoutingClaim | None: ...
    def add_claim(self, claim: RoutingClaim) -> None: ...
    def response(self, turn_id: UUID) -> AssistantResponse | None: ...
    def add_response(self, response: AssistantResponse) -> None: ...
