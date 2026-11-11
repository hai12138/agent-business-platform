from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.agent.routing_evaluation_domain import (
    AgentRoutingEvaluationCase,
    AgentRoutingEvaluationRequest,
    AgentRoutingEvaluationResult,
    AgentRoutingEvaluationRun,
    evaluation_state,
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
    with pytest.raises(ValidationError):
        AgentRoutingEvaluationRequest(
            **base, cases=tuple(AgentRoutingEvaluationCase(utterance=str(i)) for i in range(51))
        )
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
        5, 2, 1, 1, 1,
    )
    by = {item.publication_id: (item.total, item.passed) for item in summary.by_capability}
    assert by == {A: (2, 1), B: (1, 0)}
    assert (summary.negatives.total, summary.negatives.passed) == (2, 1)
    assert evaluation_state(run, results) == "running"
    assert evaluation_state(run, results + (_result(run, 2, "passed"),)) == "completed"
