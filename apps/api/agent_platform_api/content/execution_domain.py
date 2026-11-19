"""Normal knowledge execution values; independent of retained one-shot qualifications."""

from datetime import timedelta
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from agent_platform_api.capability.egress import Classification

from .configuration import ExactConfigurationReference
from .domain import digest

Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Positive = Annotated[int, Field(strict=True, ge=1, le=10**12)]
Status = Literal["queued", "running", "waiting_engine", "unknown", "completed", "failed"]
Kind = Literal["process", "retrieve"]


class ExecutionError(Exception):
    def __init__(self, code: str = "knowledge_execution_conflict") -> None:
        self.code = code
        super().__init__(code)


class Value(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
        str_strip_whitespace=False,
    )


class SpendLimit(Value):
    max_requests: int = Field(strict=True, ge=1, le=1000)
    max_input_bytes: int = Field(strict=True, ge=1, le=20 * 1024 * 1024)
    max_tokens: Positive
    max_cost_minor: Positive
    request_max_tokens: Positive

    @model_validator(mode="after")
    def request_fits(self) -> Self:
        if self.request_max_tokens > self.max_tokens:
            raise ValueError("request_exceeds_total")
        return self

    def within(self, ceiling: "SpendLimit") -> bool:
        return all(getattr(self, key) <= getattr(ceiling, key) for key in type(self).model_fields)


class EmbeddingConfiguration(Value):
    """Trusted installed model configuration; neither an HTTP credential nor qualification."""

    model: ExactConfigurationReference
    credential_generation: UUID
    owner_id: UUID
    provider: str = Field(min_length=1, max_length=100)
    upstream_model: str = Field(min_length=1, max_length=200)
    endpoint: str = Field(min_length=1, max_length=1000)
    allowed_addresses: tuple[str, ...] = Field(min_length=1, max_length=16)
    dimensions: int = Field(strict=True, ge=1, le=65536)
    rate_numerator: Positive
    rate_denominator: Positive
    currency: Literal["CNY", "USD"]
    deadline_seconds: int = Field(strict=True, ge=1, le=30, default=30)

    def cost(self, tokens: int) -> int:
        if type(tokens) is not int or tokens < 0:
            raise ValueError("invalid_embedding_usage")
        return (tokens * self.rate_numerator + self.rate_denominator - 1) // self.rate_denominator


class ExecutionBudget(Value):
    id: UUID
    owner_id: UUID
    generation_id: UUID
    configuration_digest: Hash
    kind: Kind
    audience: Literal["owner", "authorized_knowledge_readers"] = "owner"
    model: EmbeddingConfiguration
    limit: SpendLimit
    classification: Classification = "Internal"
    created_at: AwareDatetime
    expires_at: AwareDatetime
    idempotency_key: UUID
    trace_id: UUID

    @model_validator(mode="after")
    def bounded_delegate(self) -> Self:
        if not timedelta(0) < self.expires_at - self.created_at <= timedelta(days=90):
            raise ValueError("invalid_budget_lifetime")
        if self.owner_id != self.model.owner_id:
            raise ValueError("budget_credential_owner_mismatch")
        if self.kind != "retrieve" and self.audience != "owner":
            raise ValueError("processing_budget_cannot_delegate")
        if self.model.cost(self.limit.request_max_tokens) > self.limit.max_cost_minor:
            raise ValueError("request_exceeds_cost_limit")
        return self

    def fingerprint(self) -> str:
        return digest(self.model_dump(mode="json"))


class ExecutionCommand(Value):
    id: UUID
    actor_id: UUID
    asset_id: UUID
    source_revision: int = Field(strict=True, ge=1)
    generation_id: UUID
    source_digest: Hash
    configuration_digest: Hash
    budget_id: UUID
    kind: Kind
    engine_id: UUID
    publication_id: UUID | None = None
    query: str | None = Field(default=None, min_length=1, max_length=500, repr=False)
    limit: int = Field(default=5, strict=True, ge=1, le=20)
    idempotency_key: UUID
    trace_id: UUID
    created_at: AwareDatetime

    @model_validator(mode="after")
    def exact_operation(self) -> Self:
        if self.kind == "process":
            if self.publication_id is not None or self.query is not None:
                raise ValueError("processing_has_no_query")
        elif self.publication_id is None or self.query is None or not self.query.strip():
            raise ValueError("retrieval_requires_published_query")
        return self

    def fingerprint(self) -> str:
        return digest(self.model_dump(mode="json"))


class ExecutionState(Value):
    command_id: UUID
    revision: int = Field(strict=True, ge=1)
    status: Status
    diagnostic_code: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,99}$")
    result: dict[str, object] | None = None
    created_at: AwareDatetime


class DispatchPlan(Value):
    id: UUID
    command_id: UUID
    step: str = Field(pattern=r"^[a-zA-Z0-9_.:-]{1,160}$")
    kind: Literal["engine", "embedding"]
    request_digest: Hash
    input_bytes: int = Field(strict=True, ge=0, le=32768)
    max_tokens: int = Field(strict=True, ge=0, le=10**12)
    max_cost_minor: int = Field(strict=True, ge=0, le=10**12)
    created_at: AwareDatetime

    @model_validator(mode="after")
    def only_embedding_spends(self) -> Self:
        limits = (self.input_bytes, self.max_tokens, self.max_cost_minor)
        if self.kind == "engine" and any(limits):
            raise ValueError("engine_dispatch_cannot_charge_model")
        if self.kind == "embedding" and not all(limits):
            raise ValueError("embedding_requires_reservation")
        return self


class DispatchResult(Value):
    dispatch_id: UUID
    disposition: Literal["succeeded", "acknowledged", "unknown", "cancelled", "failed"]
    response_sha256: Hash | None = None
    actual_tokens: int | None = Field(default=None, strict=True, ge=0, le=10**12)
    actual_cost_minor: int | None = Field(default=None, strict=True, ge=0, le=10**24)
    diagnostic_code: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,99}$")
    created_at: AwareDatetime

    @model_validator(mode="after")
    def usage_and_response(self) -> Self:
        if (self.actual_tokens is None) != (self.actual_cost_minor is None):
            raise ValueError("partial_usage")
        known_response = self.disposition in ("succeeded", "acknowledged")
        if known_response != (self.response_sha256 is not None):
            raise ValueError("response_disposition_mismatch")
        if not known_response and self.actual_tokens is not None:
            raise ValueError("unknown_usage_cannot_release_reservation")
        return self


class BudgetUsage(Value):
    requests: int = Field(strict=True, ge=0)
    input_bytes: int = Field(strict=True, ge=0)
    tokens: int = Field(strict=True, ge=0)
    cost_minor: int = Field(strict=True, ge=0)

    def permits(self, plan: DispatchPlan, budget: ExecutionBudget) -> bool:
        limit = budget.limit
        return (
            plan.kind == "embedding"
            and plan.max_tokens <= limit.request_max_tokens
            and plan.max_cost_minor == budget.model.cost(plan.max_tokens)
            and self.requests + 1 <= limit.max_requests
            and self.input_bytes + plan.input_bytes <= limit.max_input_bytes
            and self.tokens + plan.max_tokens <= limit.max_tokens
            and self.cost_minor + plan.max_cost_minor <= limit.max_cost_minor
        )


def allows_transition(before: Status, after: Status) -> bool:
    return (
        after
        in {
            "queued": ("running", "failed"),
            "running": ("waiting_engine", "unknown", "completed", "failed"),
            "waiting_engine": ("running", "unknown", "completed", "failed"),
            "unknown": ("waiting_engine", "completed", "failed"),
            "completed": (),
            "failed": (),
        }[before]
    )
