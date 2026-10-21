from copy import deepcopy
from typing import Any

import pytest
from pydantic import ValidationError

from agent_platform_api.analyst.domain import Questions
from agent_platform_api.analyst.question_sets import QuestionItem, QuestionOption, QuestionSet


def payload(count: int = 1, options: int = 2) -> dict[str, Any]:
    return {
        "schema_version": "analyst-question-set/1",
        "items": [
            {
                "id": f"q{index}",
                "question": f"问题 {index}？",
                "options": [
                    {"id": f"o{option}", "label": f"答案 {option}"}
                    for option in range(options)
                ],
            }
            for index in range(count)
        ],
    }


@pytest.mark.parametrize("count", [1, 12])
@pytest.mark.parametrize("options", [0, 2, 3, 4, 5])
def test_valid_sets_round_trip_without_default_descriptions(count: int, options: int) -> None:
    raw = payload(count, options)
    result = QuestionSet.model_validate(raw)
    assert result.model_dump(mode="json") == raw
    assert result.require_questions(tuple(item["question"] for item in raw["items"])) is result
    assert QuestionSet.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize("count,options", [(0, 2), (13, 2), (1, 1), (1, 6)])
def test_invalid_counts_fail(count: int, options: int) -> None:
    with pytest.raises(ValidationError):
        QuestionSet.model_validate(payload(count, options))


@pytest.mark.parametrize(
    "model,base,field,limit",
    [
        (QuestionOption, {"id": "o", "label": "答案"}, "id", 64),
        (QuestionOption, {"id": "o", "label": "答案"}, "label", 160),
        (QuestionOption, {"id": "o", "label": "答案"}, "description", 500),
        (QuestionItem, {"id": "q", "question": "问题", "options": []}, "id", 64),
        (QuestionItem, {"id": "q", "question": "问题", "options": []}, "question", 1000),
    ],
)
def test_unicode_codepoint_limits_and_strict_strings(
    model: type[QuestionOption] | type[QuestionItem],
    base: dict[str, Any],
    field: str,
    limit: int,
) -> None:
    value = "𠮷" * limit
    assert getattr(model.model_validate(base | {field: value}), field) == value
    for invalid in (value + "字", 42, True, b"bytes", None):
        with pytest.raises(ValidationError):
            model.model_validate(base | {field: invalid})
    for empty in ("", " \t\n\u3000"):
        if field == "description":
            assert getattr(model.model_validate(base | {field: empty}), field) == empty
        else:
            with pytest.raises(ValidationError):
                model.model_validate(base | {field: empty})


@pytest.mark.parametrize("duplicate", ["question_id", "option_id", "option_label"])
def test_duplicates_fail(duplicate: str) -> None:
    raw = payload(2)
    if duplicate == "question_id":
        raw["items"][1]["id"] = raw["items"][0]["id"]
    else:
        field = "id" if duplicate == "option_id" else "label"
        raw["items"][0]["options"][1][field] = raw["items"][0]["options"][0][field]
    with pytest.raises(ValidationError):
        QuestionSet.model_validate(raw)


@pytest.mark.parametrize("level", ["set", "question", "option"])
def test_unknown_authority_fields_are_rejected(level: str) -> None:
    raw = payload()
    target = raw if level == "set" else raw["items"][0]
    if level == "option":
        target = target["options"][0]
    target["approved"] = True
    with pytest.raises(ValidationError, match="extra_forbidden"):
        QuestionSet.model_validate(raw)


@pytest.mark.parametrize("version", [None, "", "analyst-question-set/2", 1])
def test_unknown_version_is_rejected(version: object) -> None:
    with pytest.raises(ValidationError):
        QuestionSet.model_validate(payload() | {"schema_version": version})


def test_required_version_and_options_cannot_be_omitted() -> None:
    raw = payload()
    del raw["schema_version"]
    with pytest.raises(ValidationError):
        QuestionSet.model_validate(raw)
    raw = payload()
    del raw["items"][0]["options"]
    with pytest.raises(ValidationError):
        QuestionSet.model_validate(raw)


def test_schema_does_not_offer_a_null_description_or_one_option() -> None:
    description = QuestionOption.model_json_schema()["properties"]["description"]
    assert description["type"] == "string" and "default" not in description
    options = QuestionItem.model_json_schema()["properties"]["options"]
    assert options["maxItems"] == 5
    assert options["anyOf"] == [{"maxItems": 0}, {"minItems": 2}]


def test_projection_requires_exact_length_order_and_content() -> None:
    result = QuestionSet.model_validate(payload(2))
    expected = tuple(item.question for item in result.items)
    for invalid in ((), expected[:1], expected[::-1], (*expected, "多余"), ("改写", expected[1])):
        with pytest.raises(ValueError, match="analyst_question_projection_mismatch"):
            result.require_questions(invalid)


def test_text_is_preserved_and_never_trimmed_to_match_the_legacy_projection() -> None:
    raw = payload()
    raw["items"][0]["question"] = "  问题？\n"
    raw["items"][0]["options"][0]["description"] = "  说明\n"
    original = deepcopy(raw)
    result = QuestionSet.model_validate(raw)
    assert result.model_dump(mode="json") == original == raw
    legacy = Questions(questions=(raw["items"][0]["question"],))
    assert legacy.questions == ("问题？",)
    with pytest.raises(ValueError, match="analyst_question_projection_mismatch"):
        result.require_questions(legacy.questions)
    with pytest.raises(ValidationError, match="frozen_instance"):
        result.items[0].question = "改写"
