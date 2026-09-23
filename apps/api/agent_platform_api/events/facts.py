from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import JsonValue

from agent_platform_api.capability.models import ContractModel


class FactEvent(ContractModel):
    id: UUID
    sequence: int
    schema_version: Literal[1]
    aggregate_id: UUID
    aggregate_type: str
    operation: Literal["insert", "update", "delete"]
    actor_id: UUID | None
    actor_kind: Literal["human", "service", "unattributed"]
    trace_id: UUID
    transaction_id: str
    occurred_at: datetime
    facts: dict[str, JsonValue]
