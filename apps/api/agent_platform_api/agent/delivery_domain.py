"""Internal delivery facts, never an execution grant or Gateway/Business success."""

from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition
from agent_platform_api.dsh.profile import ForwardingPayload

from .action_confirmation_domain import ConfirmedActionInvocation
from .invocation_domain import AgentInvocation

DeliverySource = AgentInvocation | ConfirmedActionInvocation
DeliveryKind = Literal["query", "action"]
DeliveryStatus = Literal["outcome_unknown", "platform_receipted", "denied"]


class DeliveryRegistration(Protocol):
    def register(self, source: DeliverySource) -> None: ...


class DeliveryIntent(Definition):
    id: UUID
    kind: DeliveryKind
    invocation_id: UUID
    conversation_id: UUID
    owner_id: UUID
    execution_id: UUID
    trace_id: UUID
    source_hash: str = Field(pattern="^[a-f0-9]{64}$")
    gateway_payload_sha256: ForwardingPayload
    created_at: datetime


class DeliveryAttempt(Definition):
    id: UUID
    intent_id: UUID
    created_at: datetime


class DeliveryObservation(Definition):
    id: UUID
    attempt_id: UUID
    status: DeliveryStatus
    receipt_id: UUID | None = None
    created_at: datetime
