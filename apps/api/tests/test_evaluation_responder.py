from uuid import UUID

from agent_platform_api.agent.evaluation_responder import (
    FILE_ANSWER,
    MAX_FOLLOW_UP_ROUNDS,
    ResponderField,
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


OPINION, RESUME = ResponderField("f1", "简历筛选意见"), ResponderField("f2", "简历附件")
STAMPLESS = "简历筛选 · 发起 2026-11-17 11:25"
FULL = STAMPLESS + " · 更新 2026-11-17 11:26"


def with_fields() -> list[ResponderTool]:
    return [ResponderTool(EXPECTED, (FULL,), (OPINION, RESUME)), ResponderTool(OTHER, (C,), ())]


def test_a_label_without_its_update_stamp_still_matches_and_the_reply_names_the_full_label() -> (
    None
):
    reply = f"请选择：\n- {STAMPLESS}\n- 简历筛选 · 发起 2026-11-17 11:36"
    assert next_message(reply, with_fields(), EXPECTED, None, []) == (
        "candidate_choice",
        choice_text(FULL),
    )


def test_the_full_label_and_the_prefix_choose_the_earliest_of_the_expected_capability() -> None:
    reply = f"{C}；{FULL}"
    assert next_message(reply, with_fields(), EXPECTED, None, [])[1] == choice_text(FULL)  # type: ignore[index]


def test_a_choice_and_the_named_fields_go_in_one_message() -> None:
    reply = f"{STAMPLESS}？另外请给出简历筛选意见。"
    values = {"f1": "测试-简历筛选意见"}
    assert next_message(reply, with_fields(), EXPECTED, None, [], values) == (
        "candidate_choice",
        f"{choice_text(FULL)}；简历筛选意见：测试-简历筛选意见",
    )


def test_only_fields_asked_sends_only_the_values_with_kind_field_values() -> None:
    values = {"f1": "测试-意见"}
    first = next_message(
        "请提供简历筛选意见和简历附件", with_fields(), EXPECTED, "补充", [], values
    )
    assert first == ("field_values", f"简历筛选意见：测试-意见；简历附件：{FILE_ANSWER}")
    assert next_message(
        "请提供简历筛选意见和简历附件", with_fields(), EXPECTED, "补充", [first], values
    ) == (  # type: ignore[list-item]
        "supplement",
        "补充",
    )


def test_fields_of_another_capability_or_unnamed_fields_are_never_answered() -> None:
    other = [ResponderTool(EXPECTED, (), ()), ResponderTool(OTHER, (), (OPINION,))]
    assert next_message("请提供简历筛选意见", other, EXPECTED, None, [], {"f1": "x"}) is None
    assert next_message("请补充", with_fields(), EXPECTED, None, [], {"f1": "x"}) is None


def test_an_answered_choice_or_field_is_not_repeated_in_a_later_round() -> None:
    values = {"f1": "v"}
    reply = f"{STAMPLESS} 简历筛选意见"
    first = next_message(reply, with_fields(), EXPECTED, None, [], values)
    assert first is not None
    second = next_message(reply, with_fields(), EXPECTED, None, [first], values)
    assert second is None
    asked_again = next_message(reply + " 简历附件", with_fields(), EXPECTED, None, [first], values)
    assert asked_again == ("field_values", f"简历附件：{FILE_ANSWER}")


def action_tools() -> list[ResponderTool]:
    step = "办理「简历筛选」"
    return [
        ResponderTool(EXPECTED, (FULL,), (OPINION,), step, "批准"),
        ResponderTool(UUID(int=5), (), (), step, "驳回"),
        ResponderTool(UUID(int=6), (), (), step, "认领"),
        ResponderTool(UUID(int=7), (), (), "办理「复试」", "批准"),
    ]


def test_an_action_question_is_answered_with_the_expected_action_only() -> None:
    assert next_message("请确认是批准还是驳回？", action_tools(), EXPECTED, None, []) == (
        "action_choice",
        "批准",
    )


def test_one_named_action_or_an_unexpected_set_gets_no_action_answer() -> None:
    assert next_message("要批准吗？", action_tools(), EXPECTED, None, []) is None
    assert next_message("认领还是驳回？", action_tools(), EXPECTED, None, []) is None
    assert next_message("批准还是复试", action_tools(), EXPECTED, None, []) is None


def test_choice_then_action_then_fields_in_one_message_with_the_choice_kind() -> None:
    reply = f"{STAMPLESS}，批准还是驳回？请给出简历筛选意见"
    assert next_message(reply, action_tools(), EXPECTED, None, [], {"f1": "v"}) == (
        "candidate_choice",
        f"{choice_text(FULL)}；批准；简历筛选意见：v",
    )


def test_action_and_fields_without_a_choice_use_the_field_values_kind() -> None:
    reply = "批准还是驳回？简历筛选意见？"
    assert next_message(reply, action_tools(), EXPECTED, None, [], {"f1": "v"}) == (
        "field_values",
        "批准；简历筛选意见：v",
    )


def test_an_answered_action_is_not_repeated() -> None:
    first = next_message("批准还是驳回", action_tools(), EXPECTED, "补充", [])
    assert first == ("action_choice", "批准")
    assert next_message("批准还是驳回", action_tools(), EXPECTED, "补充", [first]) == (  # type: ignore[list-item]
        "supplement",
        "补充",
    )
