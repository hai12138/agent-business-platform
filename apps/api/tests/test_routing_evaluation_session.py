"""Evaluation verdicts from agent-session turns (first capability tool call decides)."""

from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.routing_evaluation_worker import AgentRoutingEvaluationWorker

CAP, OTHER, POLICY = uuid4(), uuid4(), uuid4()


class Sessions:
    """Scripted session turns: each run() consumes the next scripted turn."""

    def __init__(self, turns: list[list[UUID] | str]) -> None:
        self.script, self.evidence = list(turns), {}
        self.policy: dict[str, str] = {"resource_id": str(POLICY), "version": "1"}
        self.repository = SimpleNamespace(
            turn_evidence=lambda turn: self.evidence.get(turn),
            agent_model_policy=lambda _version: self.policy,
        )
        self.routing = SimpleNamespace(router=SimpleNamespace())
        self.runs: list[UUID] = []

    def run(self, turn: UUID) -> None:
        item = self.script.pop(0)
        self.runs.append(turn)
        if item == "failed":
            self.evidence[turn] = {"ending": "failed", "calls": []}
            return
        assert isinstance(item, list)
        self.evidence[turn] = {
            "ending": "completed",
            "calls": [{"id": uuid4(), "capability": {"publication_id": str(p)}} for p in item],
        }


def worker(script: list[Any], expected: UUID | None, follow_up: str | None) -> tuple[Any, Any, Any]:
    sessions = Sessions(script)
    instance = AgentRoutingEvaluationWorker.__new__(AgentRoutingEvaluationWorker)
    instance.sessions = sessions  # type: ignore[assignment]
    turn = SimpleNamespace(id=uuid4())
    conversation = SimpleNamespace(revision=1)
    instance.base = SimpleNamespace(
        turns=SimpleNamespace(
            conversations=SimpleNamespace(get=lambda *_a, **_k: conversation),
            send=lambda *_a, **_k: SimpleNamespace(id=uuid4()),
        )
    )
    instance.repository = SimpleNamespace(transaction=_noop)
    case = SimpleNamespace(expected_publication_id=expected, follow_up=follow_up)
    run = SimpleNamespace(
        actor_id=uuid4(),
        trace_id=uuid4(),
        cases=[case],
        id=uuid4(),
        agent_version_id=uuid4(),
        model_evidence=SimpleNamespace(policy=SimpleNamespace(resource_id=POLICY, version="1")),
    )
    return instance, sessions, (run, turn)


class _noop:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *_a: object) -> None:
        return None


def classify(
    script: list[Any], expected: UUID | None, follow_up: str | None = None
) -> dict[str, Any]:
    instance, _sessions, (run, turn) = worker(script, expected, follow_up)
    return instance._classify_session(run, 0, {}, uuid4(), turn.id, "key")  # noqa: SLF001


def test_positive_case_passes_on_the_expected_first_tool_call_and_fails_on_another() -> None:
    assert classify([[CAP]], CAP)["verdict"] == "passed"
    wrong = classify([[OTHER, CAP]], CAP)
    assert wrong["verdict"] == "failed" and wrong["selected_publication_ids"] == (OTHER,)


def test_positive_text_only_is_not_recognized_without_a_follow_up() -> None:
    result = classify([[]], CAP)
    assert result["verdict"] == "failed" and result["outcome"] == "no_match"
    assert result["selected_publication_ids"] == ()


def test_follow_up_turn_decides_and_a_second_text_only_reply_asks_for_information() -> None:
    passed = classify([[], [CAP]], CAP, "补充说明")
    assert passed["verdict"] == "passed_after_follow_up" and "follow_up_tool_call_id" in passed
    still = classify([[], []], CAP, "补充说明")
    assert still["verdict"] == "failed" and still["outcome"] == "clarification_required"
    assert still["follow_up_outcome"] == "clarification_required"
    other = classify([[], [OTHER]], CAP, "补充说明")
    assert other["verdict"] == "failed" and other["follow_up_selected_publication_ids"] == (OTHER,)


def test_negative_case_passes_without_tool_call_and_fails_with_one() -> None:
    assert classify([[]], None)["verdict"] == "passed"
    assert classify([[CAP]], None)["verdict"] == "failed"


def test_an_unfinished_session_turn_is_an_error_not_a_verdict() -> None:
    with pytest.raises(AgentError):
        classify(["failed"], CAP)


def test_a_session_model_policy_that_differs_from_the_run_evidence_fails_the_case() -> None:
    instance, sessions, (run, turn) = worker([[CAP]], CAP, None)
    sessions.policy = {"resource_id": str(uuid4()), "version": "1"}
    with pytest.raises(AgentError, match="routing_evaluation_model_mismatch"):
        instance._classify_session(run, 0, {}, uuid4(), turn.id, "key")  # noqa: SLF001
    assert sessions.runs == []
