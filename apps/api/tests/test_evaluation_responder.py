from uuid import UUID

from agent_platform_api.agent.evaluation_responder import (
    MAX_FOLLOW_UP_ROUNDS,
    ResponderTool,
    choice_text,
    next_message,
)

EXPECTED, OTHER = UUID(int=1), UUID(int=2)
A, B, C = (
    "复试 · 发起 2026-11-16 15:25 · 更新 2026-11-16 15:28",
    "复试 · 发起 2026-11-16 15:20",
    "初试 · 更新 x",
)


def tools() -> list[ResponderTool]:
    return [ResponderTool(EXPECTED, (A, B)), ResponderTool(OTHER, (C,))]


def test_two_candidates_listed_picks_the_earliest_one_of_the_expected_capability() -> None:
    reply = f"有两条：1. {B}；2. {A}。要哪一条？"
    assert next_message(reply, tools(), EXPECTED, None, []) == ("candidate_choice", choice_text(B))


def test_expected_capability_labels_win_over_earlier_labels_of_another_capability() -> None:
    reply = f"{C} 与 {A}"
    assert next_message(reply, tools(), EXPECTED, None, []) == ("candidate_choice", choice_text(A))


def test_labels_of_another_capability_only_are_still_answered() -> None:
    assert next_message(f"只有 {C}", tools(), EXPECTED, None, []) == (
        "candidate_choice",
        choice_text(C),
    )


def test_no_labels_falls_back_to_the_supplement_once() -> None:
    first = next_message("请补充信息", tools(), EXPECTED, "补充：要驳回", [])
    assert first == ("supplement", "补充：要驳回")
    assert next_message("请补充信息", tools(), EXPECTED, "补充：要驳回", [first]) is None


def test_nothing_to_say_without_labels_or_supplement() -> None:
    assert next_message("你好", tools(), EXPECTED, None, []) is None
    assert next_message("你好", tools(), EXPECTED, "", []) is None


def test_the_same_choice_is_never_repeated_and_the_next_label_or_supplement_follows() -> None:
    reply = f"{A}；{B}"
    first = next_message(reply, tools(), EXPECTED, "补充", [])
    assert first == ("candidate_choice", choice_text(A))
    second = next_message(reply, tools(), EXPECTED, "补充", [first])
    assert second == ("candidate_choice", choice_text(B))
    third = next_message(reply, tools(), EXPECTED, "补充", [first, second])
    assert third == ("supplement", "补充")
    assert next_message(reply, tools(), EXPECTED, "补充", [first, second, third]) is None


def test_three_round_cap_and_negative_cases() -> None:
    sent = [("supplement", f"s{i}") for i in range(MAX_FOLLOW_UP_ROUNDS)]
    assert next_message(A, tools(), EXPECTED, "x", sent) is None  # type: ignore[arg-type]
    assert next_message(A, tools(), None, "x", []) is None


def test_labels_must_match_the_platform_text_exactly() -> None:
    assert next_message(A.replace("·", "-"), tools(), EXPECTED, None, []) is None
    assert next_message("", [ResponderTool(EXPECTED, ("",))], EXPECTED, None, []) is None
