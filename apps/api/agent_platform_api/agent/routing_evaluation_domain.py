"""Immutable batch routing evaluation requests and per-case results; never runs a capability."""

from contextlib import AbstractContextManager
from datetime import datetime
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import ConfigDict, Field, StringConstraints

from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability
from .model_policy import AgentTestModelEvidence

MAX_CASES = 50

type RoutingOutcome = Literal["single_match", "ambiguous", "no_match", "clarification_required"]
type RoutingVerdict = Literal["passed", "failed", "error"]
type RoutingEvaluationOperation = Literal[
    "runtime.routing_evaluation_requested",
    "runtime.routing_evaluation_case_recorded",
    "runtime.routing_evaluation_completed",
]


class AgentRoutingEvaluationCase(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    utterance: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, pattern=r"[^\s]"),
    ]
    expected_publication_id: UUID | None = None


class AgentRoutingEvaluationRequest(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    expected_configuration_revision: int = Field(ge=1)
    channel: Literal["web", "h5"]
    cases: tuple[AgentRoutingEvaluationCase, ...] = Field(min_length=1, max_length=MAX_CASES)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")


class AgentRoutingEvaluationRun(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    id: UUID
    configuration_id: UUID
    configuration_revision: int = Field(ge=1)
    configuration_digest: str = Field(pattern="^[a-f0-9]{64}$")
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    capabilities: tuple[AssembledCapability, ...] = Field(min_length=1, max_length=100)
    model_evidence: AgentTestModelEvidence
    model_evidence_hash: str = Field(pattern="^[a-f0-9]{64}$")
    environment: Literal["TEST"] = "TEST"
    channel: Literal["web", "h5"]
    cases: tuple[AgentRoutingEvaluationCase, ...] = Field(min_length=1, max_length=MAX_CASES)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRoutingEvaluationResult(Definition):
    id: UUID
    run_id: UUID
    run_hash: str = Field(pattern="^[a-f0-9]{64}$")
    case_index: int = Field(ge=0, lt=MAX_CASES)
    conversation_id: UUID | None = None
    turn_id: UUID | None = None
    response_id: UUID | None = None
    response_hash: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    outcome: RoutingOutcome | None = None
    selected_publication_ids: tuple[UUID, ...] = ()
    verdict: RoutingVerdict
    error_code: str | None = Field(default=None, min_length=1, max_length=120)
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRoutingEvaluationEvent(Definition):
    id: UUID
    run_id: UUID
    case_index: int = Field(ge=-1, lt=MAX_CASES)
    operation: RoutingEvaluationOperation
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class RoutingCapabilitySummary(Definition):
    publication_id: UUID
    total: int
    passed: int


class RoutingNegativeSummary(Definition):
    total: int
    passed: int


class AgentRoutingEvaluationSummary(Definition):
    total: int
    passed: int
    failed: int
    error: int
    pending: int
    by_capability: tuple[RoutingCapabilitySummary, ...]
    negatives: RoutingNegativeSummary


class AgentRoutingEvaluationReadback(Definition):
    run: AgentRoutingEvaluationRun
    results: tuple[AgentRoutingEvaluationResult, ...]
    summary: AgentRoutingEvaluationSummary
    state: Literal["pending", "running", "completed"]


class AgentRoutingEvaluationListItem(Definition):
    run: AgentRoutingEvaluationRun
    summary: AgentRoutingEvaluationSummary
    state: Literal["pending", "running", "completed"]


def routing_verdict(
    expected: UUID | None, outcome: RoutingOutcome, selected: tuple[UUID, ...]
) -> Literal["passed", "failed"]:
    if expected is not None:
        return "passed" if outcome == "single_match" and selected == (expected,) else "failed"
    negative_outcome = outcome in ("no_match", "clarification_required")
    return "passed" if negative_outcome and not selected else "failed"


def summarize(
    run: AgentRoutingEvaluationRun, results: tuple[AgentRoutingEvaluationResult, ...]
) -> AgentRoutingEvaluationSummary:
    verdicts = {item.case_index: item.verdict for item in results}
    by_capability: dict[UUID, list[int]] = {}
    negatives = [0, 0]
    for index, case in enumerate(run.cases):
        passed = verdicts.get(index) == "passed"
        if case.expected_publication_id is None:
            negatives[0] += 1
            negatives[1] += int(passed)
        else:
            totals = by_capability.setdefault(case.expected_publication_id, [0, 0])
            totals[0] += 1
            totals[1] += int(passed)
    values = list(verdicts.values())
    return AgentRoutingEvaluationSummary(
        total=len(run.cases),
        passed=values.count("passed"),
        failed=values.count("failed"),
        error=values.count("error"),
        pending=len(run.cases) - len(values),
        by_capability=tuple(
            RoutingCapabilitySummary(publication_id=key, total=value[0], passed=value[1])
            for key, value in by_capability.items()
        ),
        negatives=RoutingNegativeSummary(total=negatives[0], passed=negatives[1]),
    )


def evaluation_state(
    run: AgentRoutingEvaluationRun, results: tuple[AgentRoutingEvaluationResult, ...]
) -> Literal["pending", "running", "completed"]:
    if not results:
        return "pending"
    return "completed" if len(results) >= len(run.cases) else "running"


class AgentRoutingEvaluationRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def run(self, identifier: UUID) -> AgentRoutingEvaluationRun: ...
    def existing(
        self, configuration_id: UUID, actor_id: UUID, key: str
    ) -> AgentRoutingEvaluationRun | None: ...
    def add_run(self, run: AgentRoutingEvaluationRun) -> None: ...
    def runs(
        self, configuration_id: UUID, actor_id: UUID, limit: int, offset: int
    ) -> tuple[AgentRoutingEvaluationRun, ...]: ...
    def results(self, run_id: UUID) -> tuple[AgentRoutingEvaluationResult, ...]: ...
    def add_result(self, result: AgentRoutingEvaluationResult) -> None: ...
