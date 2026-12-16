"""Immutable model-generated routing test cases (CR-PLATFORM-SIMPLIFY-001 5d-2)."""

from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import ConfigDict, Field, JsonValue, model_validator

from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability

# One model call; a larger test set is generated in several requests, each its own call and claim.
MAX_CASES_PER_CALL = 50
UTTERANCE_MIN, UTTERANCE_MAX = 2, 200

type RoutingCaseOperation = Literal[
    "runtime.routing_case_generation_requested", "runtime.routing_case_generation_completed"
]


class AgentRoutingCaseGenerationRequest(Definition):
    expected_configuration_revision: int = Field(ge=1)
    channel: Literal["web", "h5"]
    positives_per_capability: int = Field(default=3, ge=1, le=5)
    negative_count: int = Field(default=4, ge=0, le=10)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")


class RoutingCaseModel(Definition):
    """Current business_analysis default model with a valid usage approval."""

    registry_id: UUID
    approval_reference: str = Field(min_length=1, max_length=300)
    approved_by: UUID


class AgentRoutingCaseGeneration(Definition):
    id: UUID
    configuration_id: UUID
    configuration_revision: int = Field(ge=1)
    configuration_digest: str = Field(pattern="^[a-f0-9]{64}$")
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    capabilities: tuple[AssembledCapability, ...] = Field(max_length=100)
    data_qa_models: tuple[UUID, ...] = Field(default=(), max_length=20, exclude_if=lambda v: not v)
    environment: Literal["TEST"] = "TEST"
    channel: Literal["web", "h5"]
    positives_per_capability: int = Field(ge=1, le=5)
    negative_count: int = Field(ge=0, le=10)
    model: RoutingCaseModel
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def _some_target(self) -> "AgentRoutingCaseGeneration":
        if not self.capabilities and not self.data_qa_models:
            raise ValueError("routing_case_generation_targets_required")
        return self


FOLLOW_UP_MAX = 2000


class GeneratedPositive(Definition):
    publication_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    data_qa_model_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    utterance: str = Field(min_length=UTTERANCE_MIN, max_length=UTTERANCE_MAX)
    follow_up: str | None = Field(default=None, min_length=1, max_length=2000)

    @model_validator(mode="after")
    def _one_target(self) -> "GeneratedPositive":
        if (self.publication_id is None) == (self.data_qa_model_id is None):
            raise ValueError("routing_case_single_target")
        return self


class AgentRoutingCaseGenerationResult(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    id: UUID
    generation_id: UUID
    generation_hash: str = Field(pattern="^[a-f0-9]{64}$")
    positives: tuple[GeneratedPositive, ...] = Field(default=(), max_length=MAX_CASES_PER_CALL)
    negatives: tuple[str, ...] = Field(default=(), max_length=10)
    error_code: str | None = Field(default=None, min_length=1, max_length=120)
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRoutingCaseGenerationEvent(Definition):
    id: UUID
    generation_id: UUID
    operation: RoutingCaseOperation
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class AgentRoutingCaseGenerationReadback(Definition):
    generation: AgentRoutingCaseGeneration
    result: AgentRoutingCaseGenerationResult | None
    state: Literal["pending", "completed", "failed"]


class RoutingCaseOutputPositive(Definition):
    publication_id: UUID
    utterance: str = Field(max_length=2000)
    follow_up: str | None = Field(default=None, max_length=20000)


class RoutingCaseOutput(Definition):
    """Provider output structure; platform validation follows in `validate_generated`."""

    positives: tuple[RoutingCaseOutputPositive, ...] = Field(
        default=(), max_length=MAX_CASES_PER_CALL
    )
    negatives: tuple[str, ...] = Field(default=(), max_length=MAX_CASES_PER_CALL)


class RoutingCaseModels(Protocol):
    def current(self) -> RoutingCaseModel | None: ...


class RoutingCaseGenerator(Protocol):
    """One provider call at most; returns validated structure or raises a stable code."""

    def generate(
        self, generation: AgentRoutingCaseGeneration, prompt: dict[str, JsonValue]
    ) -> RoutingCaseOutput: ...


class AgentRoutingCaseRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def generation(self, identifier: UUID) -> AgentRoutingCaseGeneration: ...
    def existing(
        self, configuration_id: UUID, actor_id: UUID, key: str
    ) -> AgentRoutingCaseGeneration | None: ...
    def add_generation(self, generation: AgentRoutingCaseGeneration) -> None: ...
    def generations(
        self, configuration_id: UUID, actor_id: UUID, limit: int, offset: int
    ) -> tuple[AgentRoutingCaseGeneration, ...]: ...
    def has_pending(self, configuration_id: UUID, actor_id: UUID) -> bool: ...
    def result(self, generation_id: UUID) -> AgentRoutingCaseGenerationResult | None: ...
    def add_result(self, result: AgentRoutingCaseGenerationResult) -> None: ...


def check_generated(
    output: RoutingCaseOutput,
    capabilities: tuple[AssembledCapability, ...],
    positives_per_capability: int,
    negative_count: int,
    data_qa_models: tuple[UUID, ...] = (),
) -> tuple[tuple[GeneratedPositive, ...], tuple[str, ...]] | str:
    """Platform validation; a returned string is the rejecting rule. A 问数 model is offered to
    the provider as one more target with its model id in `publication_id`."""
    allowed = [*(item.publication_id for item in capabilities), *data_qa_models]
    models = set(data_qa_models)
    seen: set[str] = set()
    kept: dict[UUID, list[tuple[str, str | None]]] = {identifier: [] for identifier in allowed}

    def usable(text: str) -> str | None:
        value = text.strip()
        if not UTTERANCE_MIN <= len(value) <= UTTERANCE_MAX or value in seen:
            return None
        return value

    for item in output.positives:
        if item.publication_id not in kept:
            continue
        value = usable(item.utterance)
        if value is None or len(kept[item.publication_id]) >= positives_per_capability:
            continue
        seen.add(value)
        follow_up = (item.follow_up or "").strip()
        usable_follow_up = (
            follow_up if 1 <= len(follow_up) <= FOLLOW_UP_MAX and follow_up != value else None
        )
        kept[item.publication_id].append((value, usable_follow_up))
    negatives: list[str] = []
    for text in output.negatives:
        value = usable(text)
        if value is None or len(negatives) >= negative_count:
            continue
        seen.add(value)
        negatives.append(value)
    if len(negatives) < negative_count or any(
        len(values) < positives_per_capability for values in kept.values()
    ):
        return "coverage"
    positives = tuple(
        GeneratedPositive(
            **(
                {"data_qa_model_id": identifier}
                if identifier in models
                else {"publication_id": identifier}
            ),
            utterance=value,
            follow_up=None if identifier in models else follow_up,
        )
        for identifier in allowed
        for value, follow_up in kept[identifier]
    )
    return positives, tuple(negatives)


def validate_generated(
    output: RoutingCaseOutput,
    capabilities: tuple[AssembledCapability, ...],
    positives_per_capability: int,
    negative_count: int,
    data_qa_models: tuple[UUID, ...] = (),
) -> tuple[tuple[GeneratedPositive, ...], tuple[str, ...]] | None:
    checked = check_generated(
        output, capabilities, positives_per_capability, negative_count, data_qa_models
    )
    return None if isinstance(checked, str) else checked
