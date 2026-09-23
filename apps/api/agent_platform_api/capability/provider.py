from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field, JsonValue

from .contracts import CapabilityContract
from .models import ContractModel


class ProviderRequest(ContractModel):
    invocation_id: UUID
    trace_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=200, pattern="^[A-Za-z0-9_.:-]+$")
    input: dict[str, JsonValue]


class ProviderResult(ContractModel):
    outcome: Literal["response", "pending", "retryable_failure", "failure", "result_unknown"]
    code: str
    output: dict[str, JsonValue] = Field(default_factory=dict)
    external_reference: str | None = None


class ProviderPort(Protocol):
    def execute(self, contract: CapabilityContract, request: ProviderRequest) -> ProviderResult: ...
