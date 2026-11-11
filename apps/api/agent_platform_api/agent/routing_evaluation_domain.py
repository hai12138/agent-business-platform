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
type RoutingCategory = Literal[
    "passed",
    "capability_unavailable",
    "not_recognized",
    "clarification",
    "wrong_capability",
    "negative_matched",
    "error",
]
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
    rewritten_from: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        ]
        | None
    ) = Field(default=None, exclude_if=lambda value: value is None)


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


class AgentRoutingEvaluationResultView(AgentRoutingEvaluationResult):
    """Readback only: server-derived analysis, never stored and never model text."""

    presented_publication_ids: tuple[UUID, ...] = ()
    category: RoutingCategory


def result_category(
    expected: UUID | None,
    result: AgentRoutingEvaluationResult,
    presented: tuple[UUID, ...],
) -> RoutingCategory:
    if result.verdict == "error":
        return "error"
    if result.verdict == "passed":
        return "passed"
    if expected is None:
        return "negative_matched"
    if expected not in presented:
        return "capability_unavailable"
    if result.outcome == "clarification_required":
        return "clarification"
    if not result.selected_publication_ids:
        return "not_recognized"
    return "wrong_capability"


class AgentRoutingEvaluationReadback(Definition):
    run: AgentRoutingEvaluationRun
    results: tuple[AgentRoutingEvaluationResultView, ...]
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


ROUTING_PASS_THRESHOLD = 0.9


class RoutingGate(Definition):
    passed: bool
    rate_percent: int
    observed_at: datetime
    uncovered_publication_ids: tuple[UUID, ...]
    has_negative: bool


def routing_gate(
    run: AgentRoutingEvaluationRun, results: tuple[AgentRoutingEvaluationResult, ...]
) -> RoutingGate:
    """Pass rate >= threshold, every capability has a positive case, at least one negative."""
    summary = summarize(run, results)
    covered = {
        case.expected_publication_id
        for case in run.cases
        if case.expected_publication_id is not None
        and getattr(case, "rewritten_from", None) is None
    }
    uncovered = tuple(
        item.publication_id for item in run.capabilities if item.publication_id not in covered
    )
    has_negative = summary.negatives.total > 0
    rate = summary.passed / summary.total if summary.total else 0.0
    return RoutingGate(
        passed=rate >= ROUTING_PASS_THRESHOLD and not uncovered and has_negative,
        rate_percent=round(rate * 100),
        observed_at=run.created_at,
        uncovered_publication_ids=uncovered,
        has_negative=has_negative,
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
    def latest_completed(
        self, agent_version_id: UUID, agent_hash: str
    ) -> AgentRoutingEvaluationRun | None: ...
    def has_incomplete(self, configuration_id: UUID, actor_id: UUID) -> bool: ...
    def results(self, run_id: UUID) -> tuple[AgentRoutingEvaluationResult, ...]: ...
    def add_result(self, result: AgentRoutingEvaluationResult) -> None: ...
