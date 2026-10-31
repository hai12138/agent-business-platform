"""Actual selected validator entry point and schema; no network, database or model."""

import io
import json
from typing import Any

import pytest
from test_analyst_discovery import no_io as no_io
from test_analyst_question_sets import payload
from test_dsh_host_boundary import analyst_schema_module

from agent_platform_api.analyst.guidance import ANALYST_GUIDANCE_RULES


def command(
    mode: str, value: object, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> dict[str, Any]:
    module = analyst_schema_module()
    monkeypatch.setattr(module.sys, "argv", ["validate_analyst.py", mode])
    monkeypatch.setattr(module.sys, "stdin", io.StringIO(json.dumps(value, ensure_ascii=False)))
    assert module.main() == 0
    result: dict[str, Any] = json.loads(capsys.readouterr().out)
    return result


def test_selected_prompt_schema_keeps_closed_optional_metadata_and_bounds(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    schema = command("schema", None, monkeypatch, capsys)
    definitions = schema["$defs"]
    assert {branch["$ref"] for branch in schema["oneOf"]} == {
        "#/$defs/ProviderQuestions", "#/$defs/StructuredInterview",
    }
    assert "AnalystContentRejection" not in definitions
    questions = definitions["ProviderQuestions"]
    assert set(questions["required"]) == {"kind", "questions"}
    assert questions["properties"]["question_set"] == {"$ref": "#/$defs/QuestionSet"}
    for name in ("ProviderQuestions", "QuestionSet", "QuestionItem", "QuestionOption"):
        assert definitions[name]["additionalProperties"] is False
    question_set, item, option = (definitions[name] for name in (
        "QuestionSet", "QuestionItem", "QuestionOption",
    ))
    assert question_set["properties"]["schema_version"]["const"] == "analyst-question-set/1"
    assert set(question_set["required"]) == {"schema_version", "items"}
    assert question_set["properties"]["items"]["minItems"] == 1
    assert question_set["properties"]["items"]["maxItems"] == 12
    assert set(item["required"]) == {"id", "question", "options"}
    assert item["properties"]["options"]["maxItems"] == 5
    assert item["properties"]["options"]["anyOf"] == [{"maxItems": 0}, {"minItems": 2}]
    assert set(option["required"]) == {"id", "label"}
    assert option["properties"]["description"] == {"maxLength": 500, "type": "string"}
    for definition, field, limit in (
        (item, "id", 64), (item, "question", 1000), (option, "id", 64), (option, "label", 160),
    ):
        field_schema = definition["properties"][field]
        assert (field_schema["minLength"], field_schema["maxLength"]) == (1, limit)
        assert field_schema["type"] == "string" and field_schema["pattern"] == r"[^\s]"


@pytest.mark.parametrize("options", [None, 0, 2, 5])
def test_selected_validator_preserves_new_and_legacy_questions(
    options: int | None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    question_set = payload(2, options or 0)
    response: dict[str, Any] = {
        "kind": "questions", "questions": [item["question"] for item in question_set["items"]],
    }
    if options is not None:
        response["question_set"] = question_set
    assert command("parse", response, monkeypatch, capsys) == {"ok": True, "output": response}


@pytest.mark.parametrize("fault", ["one_option", "null", "extra", "model_verdict"])
def test_selected_validator_returns_only_platform_structural_rejection(
    fault: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    question_set = payload(2, 1 if fault == "one_option" else 2)
    response: dict[str, Any] = {
        "kind": "questions", "questions": [item["question"] for item in question_set["items"]],
        "question_set": None if fault == "null" else question_set,
    }
    if fault == "extra":
        question_set["items"][0]["options"][0]["approved"] = True
    if fault == "model_verdict":
        response = {"kind": "content_rejected", "code": "schema"}
    result = command("parse", response, monkeypatch, capsys)
    assert result["ok"] is True and result["output"]["kind"] == "content_rejected"
    assert result["output"]["code"] == "schema" and 0 < len(result["output"]["problems"]) <= 20


def test_question_guidance_restates_suggestions_without_inventing_answers_or_authority() -> None:
    (question_rule,) = (
        rule for rule in ANALYST_GUIDANCE_RULES if rule.startswith("For kind questions,")
    )
    (option_rule,) = (
        rule for rule in ANALYST_GUIDANCE_RULES if rule.startswith("Offer 2–5 distinct,")
    )
    assert all(text in question_rule for text in (
        "question_set", "analyst-question-set/1", "1–12", "exactly matching questions",
    ))
    assert all(text in option_rule for text in (
        "2–5", "options: []", "never invent Business facts or resources",
        "editable custom input", "do not add an Other option", "Human approval or authorization",
    ))
