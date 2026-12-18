"""Immutable batch routing evaluation requests and per-case results; never runs a capability."""

from collections.abc import Sequence
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import ConfigDict, Field, StringConstraints, model_validator

from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability
from .model_policy import AgentTestModelEvidence

MAX_CASES = 1000

type RoutingOutcome = Literal["single_match", "ambiguous", "no_match", "clarification_required"]
type RoutingVerdict = Literal["passed", "passed_after_follow_up", "failed", "error"]
type EffectiveVerdict = Literal[
    "passed", "passed_after_follow_up", "manual_passed", "failed", "error"
]
PASSING_VERDICTS = ("passed", "passed_after_follow_up")
type RoutingCategory = Literal[
    "passed",
    "capability_unavailable",
    "not_recognized",
    "clarification",
    "wrong_capability",
    "data_qa_mismatch",
    "negative_matched",
    "error",
]
type RoutingEvaluationOperation = Literal[
    "runtime.routing_evaluation_requested",
    "runtime.routing_evaluation_case_recorded",
    "runtime.routing_evaluation_completed",
    "runtime.routing_evaluation_override_recorded",
    "runtime.routing_evaluation_chat_turn_added",
]


type FieldValues = Annotated[
    dict[
        Annotated[str, StringConstraints(pattern="^[a-f0-9-]{36}$")],
        Annotated[str, StringConstraints(min_length=1, max_length=500)],
    ],
    Field(max_length=100),
]


class AgentRoutingEvaluationCase(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    utterance: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, pattern=r"[^\s]"),
    ]
    expected_publication_id: UUID | None = None
    # A 问数 model as the expected target (mutually exclusive with a business capability).
    expected_data_qa_model_id: UUID | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    # Where the case came from; absent means written or generated as before.
    source: Literal["published_example"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    rewritten_from: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        ]
        | None
    ) = Field(default=None, exclude_if=lambda value: value is None)
    follow_up: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        ]
        | None
    ) = Field(default=None, exclude_if=lambda value: value is None)
    # A retest repeats a failed case of another run: its index there, so results map back.
    source_case_index: int | None = Field(
        default=None, ge=0, lt=MAX_CASES, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _one_target(self) -> "AgentRoutingEvaluationCase":
        if self.expected_publication_id is not None and self.expected_data_qa_model_id is not None:
            raise ValueError("routing_case_single_target")
        return self


class RepairLineage(Definition):
    """The run that checks a one-click repair: the diagnosis it applied and the run before it."""

    diagnosis_id: UUID
    base_run_id: UUID
    base_agent_version_id: UUID


class RepairSource(Definition):
    """Where a run's agent version came from, for undoing the repair (owner only)."""

    diagnosis_id: UUID
    base_run_id: UUID
    base_agent_version_id: UUID
    inferred: bool


class AgentRoutingEvaluationRequest(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    expected_configuration_revision: int = Field(ge=1)
    channel: Literal["web", "h5"]
    cases: tuple[AgentRoutingEvaluationCase, ...] = Field(min_length=1, max_length=MAX_CASES)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")
    field_values: FieldValues = Field(default_factory=dict, exclude_if=lambda value: not value)
    # A retest repeats failures of `retest_of`; it never counts for the publication gate.
    purpose: Literal["retest"] | None = Field(default=None, exclude_if=lambda value: value is None)
    retest_of: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    # The run after a one-click repair names the repair it checks (absent before 1.2.23).
    repair: RepairLineage | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _retest_pair(self) -> "AgentRoutingEvaluationRequest":
        if (self.purpose == "retest") != (self.retest_of is not None):
            raise ValueError("routing_retest_invalid")
        if self.repair is not None and self.purpose is not None:
            raise ValueError("routing_repair_lineage_invalid")
        if self.purpose == "retest" and any(c.source_case_index is None for c in self.cases):
            raise ValueError("routing_retest_invalid")
        return self


class AgentRoutingEvaluationRun(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    id: UUID
    configuration_id: UUID
    configuration_revision: int = Field(ge=1)
    configuration_digest: str = Field(pattern="^[a-f0-9]{64}$")
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    capabilities: tuple[AssembledCapability, ...] = Field(max_length=100)
    data_qa_models: tuple[UUID, ...] = Field(default=(), max_length=20, exclude_if=lambda v: not v)
    model_evidence: AgentTestModelEvidence
    model_evidence_hash: str = Field(pattern="^[a-f0-9]{64}$")
    environment: Literal["TEST"] = "TEST"
    channel: Literal["web", "h5"]
    cases: tuple[AgentRoutingEvaluationCase, ...] = Field(min_length=1, max_length=MAX_CASES)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")
    field_values: FieldValues = Field(default_factory=dict, exclude_if=lambda value: not value)
    purpose: Literal["retest"] | None = Field(default=None, exclude_if=lambda value: value is None)
    retest_of: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    repair: RepairLineage | None = Field(default=None, exclude_if=lambda value: value is None)
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def _some_target(self) -> "AgentRoutingEvaluationRun":
        if not self.capabilities and not self.data_qa_models:
            raise ValueError("routing_evaluation_targets_required")
        return self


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
    selected_data_qa_model_ids: tuple[UUID, ...] = Field(default=(), exclude_if=lambda v: not v)
    tool_call_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    data_qa_call_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    follow_up_tool_call_id: UUID | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    follow_up_turn_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    follow_up_response_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    follow_up_response_hash: str | None = Field(
        default=None, pattern="^[a-f0-9]{64}$", exclude_if=lambda value: value is None
    )
    follow_up_outcome: RoutingOutcome | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    follow_up_selected_publication_ids: tuple[UUID, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    # query capabilities the agent called before the judged action ("先查再办"); display only
    preparatory_publication_ids: tuple[UUID, ...] = Field(default=(), exclude_if=lambda v: not v)
    verdict: RoutingVerdict
    error_code: str | None = Field(default=None, min_length=1, max_length=120)
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRoutingEvaluationOverride(Definition):
    """Immutable manual judgement; a later `revoke` record restores the automatic verdict."""

    id: UUID
    run_id: UUID
    run_hash: str = Field(pattern="^[a-f0-9]{64}$")
    case_index: int = Field(ge=0, lt=MAX_CASES)
    action: Literal["pass", "revoke"]
    reason: str = Field(min_length=1, max_length=500)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRoutingEvaluationFollowUp(Definition):
    """Immutable record of one automatic follow-up round (1-3) of a case conversation."""

    id: UUID
    run_id: UUID
    case_index: int = Field(ge=0, lt=MAX_CASES)
    conversation_id: UUID
    round: int = Field(ge=1, le=3)
    turn_id: UUID
    kind: Literal["candidate_choice", "supplement", "field_values", "action_choice"]
    text: Annotated[str, StringConstraints(min_length=1, max_length=2000)]
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentRoutingEvaluationChatTurn(Definition):
    """Link of an extra turn in a case's test conversation; never changes a verdict."""

    id: UUID
    run_id: UUID
    case_index: int = Field(ge=0, lt=MAX_CASES)
    conversation_id: UUID
    turn_id: UUID
    actor_id: UUID
    trace_id: UUID
    created_at: datetime


class CaseConversationItem(Definition):
    turn_id: UUID
    kind: Literal["initial", "follow_up", "chat"]
    user_text: str
    state: Literal["pending", "completed", "failed", "cancelled"]
    response_text: str | None = None
    outcome: RoutingOutcome | None = None
    selected_names: tuple[str, ...] = ()
    clarification: str | None = None


class AgentRoutingEvaluationCaseConversation(Definition):
    run_id: UUID
    case_index: int
    items: tuple[CaseConversationItem, ...]


class CaseMessageRequest(Definition):
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, pattern=r"[^\s]"),
    ]
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")


class CaseOverrideRequest(Definition):
    action: Literal["pass", "revoke"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")


def active_overrides(
    overrides: tuple[AgentRoutingEvaluationOverride, ...],
) -> dict[int, AgentRoutingEvaluationOverride]:
    """The latest record per case, kept only while it is a `pass`."""
    latest: dict[int, AgentRoutingEvaluationOverride] = {}
    for item in sorted(overrides, key=lambda value: value.created_at):
        latest[item.case_index] = item
    return {index: item for index, item in latest.items() if item.action == "pass"}


def effective_verdict(
    verdict: RoutingVerdict, override: AgentRoutingEvaluationOverride | None
) -> EffectiveVerdict:
    if verdict in PASSING_VERDICTS or override is None:
        return verdict
    return "manual_passed"


class AgentRoutingEvaluationEvent(Definition):
    id: UUID
    run_id: UUID
    case_index: int = Field(ge=-1, lt=MAX_CASES)
    operation: RoutingEvaluationOperation
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class RoutingCapabilitySummary(Definition):
    publication_id: UUID  # a 问数 model id when `data_qa` is set
    total: int
    passed: int
    data_qa: bool = Field(default=False, exclude_if=lambda value: not value)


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
    passed_after_follow_up: int = 0
    manual_passed: int = 0


class AgentRoutingEvaluationResultView(AgentRoutingEvaluationResult):
    """Readback only: server-derived analysis, never stored and never model text."""

    presented_publication_ids: tuple[UUID, ...] = ()
    category: RoutingCategory
    verdict_effective: EffectiveVerdict
    override: AgentRoutingEvaluationOverride | None = None


def result_category(
    expected: UUID | None,
    result: AgentRoutingEvaluationResult,
    presented: tuple[UUID, ...],
    data_qa: bool = False,
) -> RoutingCategory:
    if result.verdict == "error":
        return "error"
    if result.verdict in PASSING_VERDICTS:
        return "passed"
    if expected is None:
        return "negative_matched"
    if data_qa:
        # A 问数 target is judged by tool choice only; instruction repair and diagnosis skip it.
        return "data_qa_mismatch"
    if expected not in presented:
        return "capability_unavailable"
    if result.outcome == "clarification_required":
        return "clarification"
    if not result.selected_publication_ids and not result.selected_data_qa_model_ids:
        return "not_recognized"
    return "wrong_capability"


class RoutingGate(Definition):
    passed: bool
    rate_percent: int
    observed_at: datetime
    uncovered_publication_ids: tuple[UUID, ...]
    has_negative: bool
    manual_passed: int = 0


class RoutingGateReadback(Definition):
    """The server's release gate for a version's routing test; `carried` when the test is an earlier
    version's that differs from this one only by its channels."""

    run_id: UUID
    version_id: UUID
    revision: int
    created_at: datetime
    carried: bool
    gate: RoutingGate


class AgentRoutingEvaluationReadback(Definition):
    run: AgentRoutingEvaluationRun
    results: tuple[AgentRoutingEvaluationResultView, ...]
    summary: AgentRoutingEvaluationSummary
    state: Literal["pending", "running", "completed"]
    overrides: tuple[AgentRoutingEvaluationOverride, ...] = ()
    follow_ups: tuple[AgentRoutingEvaluationFollowUp, ...] = ()
    gate: RoutingGate | None = None


class AgentRoutingEvaluationListItem(Definition):
    run: AgentRoutingEvaluationRun
    summary: AgentRoutingEvaluationSummary
    state: Literal["pending", "running", "completed"]
    gate: RoutingGate | None = None


def routing_verdict(
    expected: UUID | None,
    outcome: RoutingOutcome,
    selected: tuple[UUID, ...],
    expected_data_qa: UUID | None = None,
    selected_data_qa: tuple[UUID, ...] = (),
) -> Literal["passed", "failed"]:
    """The first tool must be exactly the expected business capability or 问数 model; a negative
    case passes only when nothing was selected."""
    if expected is not None:
        ok = outcome == "single_match" and selected == (expected,) and not selected_data_qa
        return "passed" if ok else "failed"
    if expected_data_qa is not None:
        ok = outcome == "single_match" and selected_data_qa == (expected_data_qa,) and not selected
        return "passed" if ok else "failed"
    negative_outcome = outcome in ("no_match", "clarification_required")
    return "passed" if negative_outcome and not selected and not selected_data_qa else "failed"


def follow_up_verdict(
    expected: UUID, outcome: RoutingOutcome, selected: tuple[UUID, ...]
) -> Literal["passed_after_follow_up", "failed"]:
    """Second turn of a positive case: only a unique expected selection passes."""
    return (
        "passed_after_follow_up"
        if outcome == "single_match" and selected == (expected,)
        else "failed"
    )


def summarize(
    run: AgentRoutingEvaluationRun,
    results: tuple[AgentRoutingEvaluationResult, ...],
    overrides: tuple[AgentRoutingEvaluationOverride, ...] = (),
) -> AgentRoutingEvaluationSummary:
    active = active_overrides(overrides)
    verdicts: dict[int, str] = {
        item.case_index: effective_verdict(item.verdict, active.get(item.case_index))
        for item in results
    }
    by_capability: dict[UUID, list[int]] = {}
    negatives = [0, 0]
    for index, case in enumerate(run.cases):
        passed = verdicts.get(index) in (*PASSING_VERDICTS, "manual_passed")
        target = case.expected_publication_id or getattr(case, "expected_data_qa_model_id", None)
        if target is None:
            negatives[0] += 1
            negatives[1] += int(passed)
        else:
            totals = by_capability.setdefault(target, [0, 0])
            totals[0] += 1
            totals[1] += int(passed)
    values = list(verdicts.values())
    return AgentRoutingEvaluationSummary(
        total=len(run.cases),
        passed=sum(values.count(item) for item in (*PASSING_VERDICTS, "manual_passed")),
        passed_after_follow_up=values.count("passed_after_follow_up"),
        manual_passed=values.count("manual_passed"),
        failed=values.count("failed"),
        error=values.count("error"),
        pending=len(run.cases) - len(values),
        by_capability=tuple(
            RoutingCapabilitySummary(
                publication_id=key,
                total=value[0],
                passed=value[1],
                data_qa=key in getattr(run, "data_qa_models", ()),
            )
            for key, value in by_capability.items()
        ),
        negatives=RoutingNegativeSummary(total=negatives[0], passed=negatives[1]),
    )


ROUTING_PASS_THRESHOLD = 0.9


def routing_gate(
    run: AgentRoutingEvaluationRun,
    results: tuple[AgentRoutingEvaluationResult, ...],
    overrides: tuple[AgentRoutingEvaluationOverride, ...] = (),
) -> RoutingGate:
    """Pass rate >= threshold, every capability has a positive case, at least one negative."""
    summary = summarize(run, results, overrides)
    covered = {
        case.expected_publication_id or getattr(case, "expected_data_qa_model_id", None)
        for case in run.cases
        if (case.expected_publication_id or getattr(case, "expected_data_qa_model_id", None))
        is not None
        and getattr(case, "rewritten_from", None) is None
    }
    uncovered = tuple(
        identifier
        for identifier in (
            *(item.publication_id for item in run.capabilities),
            *getattr(run, "data_qa_models", ()),
        )
        if identifier not in covered
    )
    has_negative = summary.negatives.total > 0
    rate = summary.passed / summary.total if summary.total else 0.0
    return RoutingGate(
        passed=rate >= ROUTING_PASS_THRESHOLD and not uncovered and has_negative,
        rate_percent=round(rate * 100),
        observed_at=run.created_at,
        uncovered_publication_ids=uncovered,
        has_negative=has_negative,
        manual_passed=summary.manual_passed,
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
    def add_conversation_link(
        self, run: AgentRoutingEvaluationRun, index: int, conversation: UUID
    ) -> None: ...
    def conversation_link(self, conversation: UUID) -> tuple[UUID, int] | None: ...
    def runs(
        self, configuration_id: UUID, actor_id: UUID, limit: int, offset: int
    ) -> tuple[AgentRoutingEvaluationRun, ...]: ...
    def latest_completed(
        self, agent_version_id: UUID, agent_hash: str
    ) -> AgentRoutingEvaluationRun | None: ...
    def has_incomplete(self, configuration_id: UUID, actor_id: UUID) -> bool: ...
    def diagnosis_source(self, diagnosis_id: UUID) -> tuple[UUID, UUID] | None: ...
    def inferred_repair(self, run: AgentRoutingEvaluationRun) -> tuple[UUID, UUID, UUID] | None: ...
    def session_offers(self, turn_ids: Sequence[UUID]) -> dict[UUID, frozenset[UUID]]: ...
    def results(self, run_id: UUID) -> tuple[AgentRoutingEvaluationResult, ...]: ...
    def add_result(self, result: AgentRoutingEvaluationResult) -> None: ...
    def overrides(self, run_id: UUID) -> tuple[AgentRoutingEvaluationOverride, ...]: ...
    def add_override(self, override: AgentRoutingEvaluationOverride) -> None: ...
    def existing_override(
        self, run_id: UUID, actor_id: UUID, key: str
    ) -> AgentRoutingEvaluationOverride | None: ...
    def chat_turns(
        self, run_id: UUID, case_index: int
    ) -> tuple[AgentRoutingEvaluationChatTurn, ...]: ...
    def add_chat_turn(self, link: AgentRoutingEvaluationChatTurn) -> None: ...
    def add_follow_up(self, item: AgentRoutingEvaluationFollowUp) -> None: ...
    def follow_ups(self, run_id: UUID) -> tuple[AgentRoutingEvaluationFollowUp, ...]: ...
    def pending_chat_turns(self) -> tuple[AgentRoutingEvaluationChatTurn, ...]: ...
