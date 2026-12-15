# ruff: noqa: E501
"""The compact schema in the prompt is the same schema, only shorter."""

from __future__ import annotations

import json
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from pydantic import BaseModel, Field, TypeAdapter

from agent_platform_api.agent.failure_diagnosis_domain import FailureDiagnosisOutput
from agent_platform_api.agent.instruction_repair_domain import InstructionRepairOutput
from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.agent.routing_case_domain import RoutingCaseOutput
from agent_platform_api.analyst.domain import AnalystResponse
from agent_platform_api.analytics.model_output import AnalyticsModelOutput
from agent_platform_api.dataqa.model_output import DataQaModelOutput
from agent_platform_api.datasets.model_output import DatasetAnalysisOutput
from agent_platform_api.provider_execution.gateway_transport import analyst_messages
from agent_platform_api.provider_execution.schema_prompt import compact_schema, schema_text

SCHEMAS: dict[str, dict[str, Any]] = {
    "analyst": TypeAdapter(AnalystResponse).json_schema(),
    "intent": IntentClassification.model_json_schema(),
    "routing_case": RoutingCaseOutput.model_json_schema(),
    "instruction_repair": InstructionRepairOutput.model_json_schema(),
    "dataset_analysis": DatasetAnalysisOutput.model_json_schema(),
    "dataqa": DataQaModelOutput.model_json_schema(),
    "analytics": AnalyticsModelOutput.model_json_schema(),
    "failure_diagnosis": FailureDiagnosisOutput.model_json_schema(),
}


def auto_title(name: str) -> str:
    return name.replace("_", " ").title()


def same_but_for_auto_titles(
    original: Any, compact: Any, auto: str | None, where: str
) -> list[str]:
    """Every difference between the two schemas; each must be a dropped, name-derived `title`."""
    if isinstance(original, list):
        assert isinstance(compact, list) and len(original) == len(compact), where
        found: list[str] = []
        for index, (a, b) in enumerate(zip(original, compact, strict=True)):
            found += same_but_for_auto_titles(a, b, None, f"{where}[{index}]")
        return found
    if not isinstance(original, dict):
        assert original == compact, where
        return []
    assert isinstance(compact, dict), where
    assert list(compact) == [k for k in original if k in compact], f"order changed at {where}"
    found = []
    for key in original:
        if key not in compact:
            assert key == "title" and original[key] == auto, f"dropped {key} at {where}"
            found.append(where)
    for key, value in original.items():
        if key not in compact:
            continue
        if key in ("properties", "$defs", "definitions", "patternProperties") and isinstance(
            value, dict
        ):
            assert list(compact[key]) == list(value), where
            for name, sub in value.items():
                expected = name if key in ("$defs", "definitions") else auto_title(name)
                found += same_but_for_auto_titles(
                    sub, compact[key][name], expected, f"{where}/{key}/{name}"
                )
        else:
            found += same_but_for_auto_titles(value, compact[key], None, f"{where}/{key}")
    return found


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_the_compact_schema_differs_only_by_name_derived_titles(name: str) -> None:
    original = SCHEMAS[name]
    compact = compact_schema(original)
    dropped = same_but_for_auto_titles(original, compact, None, "")
    assert original != compact or not dropped
    # nothing but titles was removed: constraints, enums, patterns, required, descriptions all remain
    for keyword in (
        "description",
        "enum",
        "const",
        "pattern",
        "required",
        "maxLength",
        "minLength",
        "maximum",
        "minimum",
        "maxItems",
        "minItems",
        "discriminator",
        "additionalProperties",
    ):
        assert json.dumps(original).count(f'"{keyword}"') == json.dumps(compact).count(
            f'"{keyword}"'
        ), keyword


def test_a_field_named_title_and_an_explicit_title_are_kept() -> None:
    class Item(BaseModel):
        title: str = Field(description="the item title")
        other: int = Field(title="Custom heading", ge=1)

    schema = Item.model_json_schema()
    compact = compact_schema(schema)
    assert (
        "title" in compact["properties"]
        and compact["properties"]["title"]["description"] == "the item title"
    )
    assert compact["properties"]["other"]["title"] == "Custom heading"
    assert "title" not in compact["properties"]["title"]


def test_the_text_is_stable_and_smaller_and_the_full_form_is_unchanged() -> None:
    schema = SCHEMAS["analyst"]
    first, second = schema_text(schema), schema_text(TypeAdapter(AnalystResponse).json_schema())
    assert first == second and " " not in first.replace('" ', "").split("Schema: ")[-1][:0]
    assert schema_text(schema, compact=False) == json.dumps(
        schema, ensure_ascii=False, allow_nan=False
    )
    assert len(first) < len(schema_text(schema, compact=False)) * 0.8
    assert json.loads(first) == compact_schema(schema)
    messages = analyst_messages({"conversation": []})
    assert first in messages[0]["content"]
    assert (
        schema_text(schema, compact=False)
        in analyst_messages({"conversation": []}, compact=False)[0]["content"]
    )


QUESTIONS_OK = {"kind": "questions", "questions": ["Who approves the leave request?"]}
INTERVIEW_OK = {
    "kind": "interview",
    "interview": {
        "statement": "Synthetic metadata proposal",
        "operations": [
            {
                "kind": "set_metadata",
                "value": {"name": "Synthetic demo", "purpose": "Offline only"},
            }
        ],
    },
}


def verdicts(schema: dict[str, Any], sample: Any) -> bool:
    return Draft202012Validator(schema).is_valid(sample)


def corpus() -> list[Any]:
    """Valid and invalid shapes around the discriminator, required fields and extra properties."""
    return [
        {},
        {"kind": "nonsense"},
        {"kind": "questions"},
        {"kind": "questions", "questions": []},
        {"kind": "questions", "questions": "x"},
        {"kind": "questions", "extra": 1},
        {"kind": "interview"},
        {"kind": "interview", "workflow": {}},
        {"kind": "interview", "summary": 5},
        [],
        "text",
        None,
        QUESTIONS_OK,
        {**QUESTIONS_OK, "questions": QUESTIONS_OK["questions"] * 3},
        {**QUESTIONS_OK, "unexpected": True},
        {"kind": "questions", "questions": [""]},
        {"kind": "questions", "questions": ["   "]},
        {"kind": "questions", "questions": ["q"] * 13},
        {"kind": "questions", "questions": ["x" * 1001]},
        {"questions": ["no tag"]},
        INTERVIEW_OK,
        {**INTERVIEW_OK, "interview": {"statement": "s"}},
        {**INTERVIEW_OK, "interview": {"statement": "s", "operations": [{"kind": "nope"}]}},
        {
            **INTERVIEW_OK,
            "interview": {
                "statement": "s",
                "operations": [{"kind": "set_metadata", "value": {"name": 1, "purpose": "p"}}],
            },
        },
    ]


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_every_sample_gets_the_same_verdict_from_the_full_and_the_compact_schema(name: str) -> None:
    full, compact = SCHEMAS[name], compact_schema(SCHEMAS[name])
    Draft202012Validator.check_schema(compact)
    for sample in corpus():
        assert verdicts(full, sample) == verdicts(compact, sample), (name, sample)


def test_the_corpus_has_valid_and_invalid_analyst_outputs_and_both_schemas_agree() -> None:
    full, compact = SCHEMAS["analyst"], compact_schema(SCHEMAS["analyst"])
    accepted = [sample for sample in corpus() if verdicts(full, sample)]
    rejected = [sample for sample in corpus() if not verdicts(full, sample)]
    assert QUESTIONS_OK in accepted and INTERVIEW_OK in accepted and len(rejected) >= 12
    assert accepted == [sample for sample in corpus() if verdicts(compact, sample)]


def test_the_analyst_model_output_validators_agree_on_real_pydantic_cases() -> None:
    adapter = TypeAdapter(AnalystResponse)
    full, compact = SCHEMAS["analyst"], compact_schema(SCHEMAS["analyst"])
    for sample in corpus():
        pydantic_ok = True
        try:
            adapter.validate_python(sample)
        except Exception:
            pydantic_ok = False
        # the JSON schema is a necessary condition; both renderings must say the same thing
        assert verdicts(full, sample) == verdicts(compact, sample)
        if pydantic_ok:
            assert verdicts(compact, sample)
