"""Evaluation verdicts from agent-session turns (first capability tool call decides)."""

from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.evaluation_responder import ResponderTool
from agent_platform_api.agent.routing_evaluation_worker import AgentRoutingEvaluationWorker

CAP, OTHER, POLICY = uuid4(), uuid4(), uuid4()
LABEL = "复试 · 发起 2026-11-16 15:25"


class Sessions:
    """Scripted session turns: each run() consumes the next scripted turn."""

    def __init__(self, turns: list[list[UUID] | str]) -> None:
        self.script, self.evidence = list(turns), {}
        self.policy: dict[str, str] = {"resource_id": str(POLICY), "version": "1"}
        self.repository = SimpleNamespace(
            turn_evidence=lambda turn: self.evidence.get(turn),
            agent_model_policy=lambda _version: self.policy,
            turn_reply_text=lambda _turn: self.reply,
        )
        self.reply = "请补充信息"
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
    instance.recorded = []  # type: ignore[attr-defined]
    instance._responder_tools = lambda *_a, **_k: [ResponderTool(CAP, (LABEL,))]  # type: ignore[method-assign]
    instance._record_follow_up = lambda *args: instance.recorded.append(args[3:])  # type: ignore[attr-defined,method-assign]
    case = SimpleNamespace(
        utterance="查一下", expected_publication_id=expected, follow_up=follow_up
    )
    run = SimpleNamespace(
        actor_id=uuid4(),
        trace_id=uuid4(),
        cases=[case],
        id=uuid4(),
        field_values={},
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


def classify_with_reply(
    script: list[Any], reply: str, follow_up: str | None = None
) -> tuple[dict[str, Any], Any]:
    instance, sessions, (run, turn) = worker(script, CAP, follow_up)
    sessions.reply = reply
    result = instance._classify_session(run, 0, {}, uuid4(), turn.id, "key")  # noqa: SLF001
    return result, instance


def test_the_platform_answers_a_candidate_question_with_the_offered_label() -> None:
    result, instance = classify_with_reply([[], [CAP]], f"有这些：{LABEL}。要哪一条？")
    assert result["verdict"] == "passed_after_follow_up" and "follow_up_tool_call_id" in result
    assert instance.recorded == [
        (1, result["follow_up_turn_id"], "candidate_choice", f"就「{LABEL}」那一条")
    ]


def test_choice_then_supplement_then_stop_records_every_round_and_fails_without_a_call() -> None:
    result, instance = classify_with_reply([[], [], []], f"{LABEL}？", "补充说明")
    assert result["verdict"] == "failed" and result["outcome"] == "clarification_required"
    assert [row[2] for row in instance.recorded] == ["candidate_choice", "supplement"]
    assert [row[0] for row in instance.recorded] == [1, 2]
    assert result["follow_up_turn_id"] == instance.recorded[-1][1]


def test_a_call_in_the_third_round_still_passes_after_follow_up_and_four_are_never_asked() -> None:
    long = [[], [], [], [CAP]]
    result, instance = classify_with_reply(long, f"{LABEL}", "补充说明")
    assert len(instance.recorded) == 2  # choice, supplement, then nothing left to say
    again, other = classify_with_reply([[], [], [], []], "x " * 3, "补充说明")
    assert len(other.recorded) == 1 and again["verdict"] == "failed"


def test_a_wrong_capability_in_a_follow_up_fails_with_that_selection() -> None:
    result, _instance = classify_with_reply([[], [OTHER]], LABEL)
    assert result["verdict"] == "failed" and result["follow_up_selected_publication_ids"] == (
        OTHER,
    )


def test_negative_cases_and_first_turn_calls_never_get_a_follow_up() -> None:
    instance, _sessions, (run, turn) = worker([[]], None, "补充")
    instance._classify_session(run, 0, {}, uuid4(), turn.id, "key")  # noqa: SLF001
    assert instance.recorded == []
    _result, passed = classify_with_reply([[CAP]], LABEL, "补充")
    assert passed.recorded == []


def test_the_worker_passes_the_run_test_values_to_the_responder_and_records_the_kind() -> None:
    from agent_platform_api.agent.evaluation_responder import ResponderField

    instance, sessions, (run, turn) = worker([[], [CAP]], CAP, "补充")
    run.field_values = {"f1": "测试-意见"}
    sessions.reply = "请提供简历筛选意见"
    instance._responder_tools = lambda *_a, **_k: [  # type: ignore[method-assign]
        ResponderTool(CAP, (LABEL,), (ResponderField("f1", "简历筛选意见"),))
    ]
    result = instance._classify_session(run, 0, {}, uuid4(), turn.id, "key")  # noqa: SLF001
    assert result["verdict"] == "passed_after_follow_up"
    assert instance.recorded == [
        (1, result["follow_up_turn_id"], "field_values", "简历筛选意见：测试-意见")
    ]


def test_an_action_question_is_answered_with_the_action_name_and_recorded_as_action_choice() -> (
    None
):
    step = "办理「简历筛选」"
    instance, sessions, (run, turn) = worker([[], [CAP]], CAP, None)
    sessions.reply = "批准还是驳回？"
    instance._responder_tools = lambda *_a, **_k: [  # type: ignore[method-assign]
        ResponderTool(CAP, (), (), step, "批准"),
        ResponderTool(OTHER, (), (), step, "驳回"),
    ]
    result = instance._classify_session(run, 0, {}, uuid4(), turn.id, "key")  # noqa: SLF001
    assert result["verdict"] == "passed_after_follow_up"
    assert instance.recorded == [(1, result["follow_up_turn_id"], "action_choice", "批准")]


def test_step_and_action_come_from_the_capability_name() -> None:
    from agent_platform_api.agent.routing_evaluation_worker import _step_and_action

    assert _step_and_action("办理「简历筛选」·批准") == ("办理「简历筛选」", "批准")
    assert _step_and_action("发起「测试业务」") == ("", "")
    assert _step_and_action("查询「测试业务」进度") == ("", "")
