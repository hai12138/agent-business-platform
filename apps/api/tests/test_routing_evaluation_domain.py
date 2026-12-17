from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.agent.routing_evaluation_domain import (
    AgentRoutingEvaluationCase,
    AgentRoutingEvaluationRequest,
    AgentRoutingEvaluationResult,
    AgentRoutingEvaluationRun,
    evaluation_state,
    result_category,
    routing_verdict,
    summarize,
)

A, B = UUID(int=1), UUID(int=2)


@pytest.mark.parametrize(
    ("expected", "outcome", "selected", "verdict"),
    [
        (A, "single_match", (A,), "passed"),
        (A, "single_match", (B,), "failed"),
        (A, "ambiguous", (A, B), "failed"),
        (A, "ambiguous", (B, A), "failed"),
        (A, "no_match", (), "failed"),
        (A, "clarification_required", (), "failed"),
        (None, "no_match", (), "passed"),
        (None, "clarification_required", (), "passed"),
        (None, "single_match", (A,), "failed"),
        (None, "ambiguous", (A, B), "failed"),
        (None, "ambiguous", (), "failed"),
    ],
)
def test_verdict_is_deterministic_for_every_branch(
    expected: UUID | None, outcome: str, selected: tuple[UUID, ...], verdict: str
) -> None:
    assert routing_verdict(expected, outcome, selected) == verdict  # type: ignore[arg-type]


def test_request_bounds_and_canonical_text() -> None:
    case = AgentRoutingEvaluationCase(utterance="  查一下进度  ", expected_publication_id=A)
    assert case.utterance == "查一下进度"
    with pytest.raises(ValidationError):
        AgentRoutingEvaluationCase(utterance="x" * 2001)
    with pytest.raises(ValidationError):
        AgentRoutingEvaluationCase(utterance="   ")
    base = {"expected_configuration_revision": 1, "channel": "web", "idempotency_key": "k"}
    with pytest.raises(ValidationError):
        AgentRoutingEvaluationRequest(**base, cases=())
    for count in (51, 1000):  # a test set of up to 1000 cases (was 50)
        accepted = AgentRoutingEvaluationRequest(
            **base, cases=tuple(AgentRoutingEvaluationCase(utterance=str(i)) for i in range(count))
        )
        assert len(accepted.cases) == count
    with pytest.raises(ValidationError):
        AgentRoutingEvaluationRequest(
            **base, cases=tuple(AgentRoutingEvaluationCase(utterance=str(i)) for i in range(1001))
        )
    assert AgentRoutingEvaluationCase(utterance="x", source_case_index=999).source_case_index == 999
    with pytest.raises(ValidationError):
        AgentRoutingEvaluationCase(utterance="x", source_case_index=1000)
    with pytest.raises(ValidationError):
        AgentRoutingEvaluationRequest(**{**base, "idempotency_key": "bad key"}, cases=(case,))
    with pytest.raises(ValidationError):
        AgentRoutingEvaluationRequest(**{**base, "channel": "sms"}, cases=(case,))  # type: ignore[arg-type]


def _run(cases: tuple[AgentRoutingEvaluationCase, ...]) -> AgentRoutingEvaluationRun:
    return AgentRoutingEvaluationRun.model_construct(cases=cases, id=uuid4())


def _result(
    run: AgentRoutingEvaluationRun, index: int, verdict: str
) -> AgentRoutingEvaluationResult:
    return AgentRoutingEvaluationResult.model_construct(
        run_id=run.id, case_index=index, verdict=verdict
    )


def test_summary_counts_per_capability_and_negatives() -> None:
    cases = (
        AgentRoutingEvaluationCase(utterance="a1", expected_publication_id=A),
        AgentRoutingEvaluationCase(utterance="a2", expected_publication_id=A),
        AgentRoutingEvaluationCase(utterance="b1", expected_publication_id=B),
        AgentRoutingEvaluationCase(utterance="n1"),
        AgentRoutingEvaluationCase(utterance="n2"),
    )
    run = _run(cases)
    assert evaluation_state(run, ()) == "pending"
    results = (
        _result(run, 0, "passed"),
        _result(run, 1, "failed"),
        _result(run, 3, "passed"),
        _result(run, 4, "error"),
    )
    summary = summarize(run, results)
    assert (summary.total, summary.passed, summary.failed, summary.error, summary.pending) == (
        5,
        2,
        1,
        1,
        1,
    )
    by = {item.publication_id: (item.total, item.passed) for item in summary.by_capability}
    assert by == {A: (2, 1), B: (1, 0)}
    assert (summary.negatives.total, summary.negatives.passed) == (2, 1)
    assert evaluation_state(run, results) == "running"
    assert evaluation_state(run, results + (_result(run, 2, "passed"),)) == "completed"


def _category_result(
    verdict: str, outcome: str | None, selected: tuple[UUID, ...]
) -> AgentRoutingEvaluationResult:
    return AgentRoutingEvaluationResult(
        id=uuid4(),
        run_id=uuid4(),
        run_hash="a" * 64,
        case_index=0,
        outcome=outcome,  # type: ignore[arg-type]
        selected_publication_ids=selected,
        verdict=verdict,  # type: ignore[arg-type]
        actor_id=uuid4(),
        trace_id=uuid4(),
        created_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
        integrity_hash="b" * 64,
    )


@pytest.mark.parametrize(
    ("expected", "verdict", "outcome", "selected", "presented", "category"),
    [
        (A, "error", None, (), (), "error"),
        (A, "passed", "single_match", (A,), (A,), "passed"),
        (None, "passed", "no_match", (), (A,), "passed"),
        (None, "failed", "single_match", (A,), (A,), "negative_matched"),
        (None, "failed", "ambiguous", (A, B), (A, B), "negative_matched"),
        (A, "failed", "no_match", (), (B,), "capability_unavailable"),
        (A, "failed", "clarification_required", (), (), "capability_unavailable"),
        (A, "failed", "clarification_required", (), (A,), "clarification"),
        (A, "failed", "no_match", (), (A,), "not_recognized"),
        (A, "failed", "single_match", (B,), (A, B), "wrong_capability"),
        (A, "failed", "ambiguous", (A, B), (A, B), "wrong_capability"),
    ],
)
def test_category_is_derived_from_presented_capabilities_and_outcome(
    expected: UUID | None,
    verdict: str,
    outcome: str | None,
    selected: tuple[UUID, ...],
    presented: tuple[UUID, ...],
    category: str,
) -> None:
    assert (
        result_category(expected, _category_result(verdict, outcome, selected), presented)
        == category
    )


def test_a_repair_lineage_is_only_for_an_ordinary_run() -> None:
    from uuid import uuid4

    import pytest

    from agent_platform_api.agent.routing_evaluation_domain import (
        AgentRoutingEvaluationCase,
        AgentRoutingEvaluationRequest,
        RepairLineage,
    )

    lineage = RepairLineage(
        diagnosis_id=uuid4(), base_run_id=uuid4(), base_agent_version_id=uuid4()
    )
    case = AgentRoutingEvaluationCase(utterance="办理我的待办", source_case_index=0)
    plain = AgentRoutingEvaluationRequest(
        expected_configuration_revision=1, channel="web", cases=(case,), idempotency_key="k",
        repair=lineage,
    )  # fmt: skip
    assert plain.model_dump(mode="json")["repair"]["base_run_id"] == str(lineage.base_run_id)
    assert "repair" not in plain.model_copy(update={"repair": None}).model_dump(mode="json")
    with pytest.raises(ValueError, match="routing_repair_lineage_invalid"):
        AgentRoutingEvaluationRequest(
            expected_configuration_revision=1, channel="web", cases=(case,), idempotency_key="k",
            purpose="retest", retest_of=uuid4(), repair=lineage,
        )  # fmt: skip
