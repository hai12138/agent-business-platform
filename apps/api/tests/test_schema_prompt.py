# ruff: noqa: E501
"""The compact schema in the prompt is the same schema, only shorter."""

from __future__ import annotations

import json
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from pydantic import TypeAdapter

from agent_platform_api.agent.failure_diagnosis_domain import FailureDiagnosisOutput
from agent_platform_api.agent.instruction_repair_domain import InstructionRepairOutput
from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.agent.routing_case_domain import RoutingCaseOutput
from agent_platform_api.analyst.domain import AnalystResponse
from agent_platform_api.analytics.model_output import AnalyticsModelOutput
from agent_platform_api.dataqa.model_output import DataQaModelOutput
from agent_platform_api.datasets.model_output import DatasetAnalysisOutput
from agent_platform_api.provider_execution.gateway_transport import analyst_messages
from agent_platform_api.provider_execution.schema_prompt import schema_text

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


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_the_compact_text_is_exactly_the_same_schema(name: str) -> None:
    original = SCHEMAS[name]
    compact = schema_text(original)
    assert json.loads(compact) == original
    assert list(json.loads(compact)) == list(original)  # same key order, titles included
    assert compact == json.dumps(original, ensure_ascii=False, separators=(",", ":"))
    assert '"title"' in compact or '"title"' not in schema_text(original, compact=False)
    assert len(compact) < len(schema_text(original, compact=False))


def test_the_text_is_byte_stable_and_the_full_form_is_unchanged() -> None:
    schema = SCHEMAS["analyst"]
    again = TypeAdapter(AnalystResponse).json_schema()
    assert schema_text(schema) == schema_text(again)
    assert schema_text(schema, compact=False) == json.dumps(
        schema, ensure_ascii=False, allow_nan=False
    )
    messages = analyst_messages({"conversation": []})
    assert schema_text(schema) in messages[0]["content"]
    full = analyst_messages({"conversation": []}, compact=False)
    assert schema_text(schema, compact=False) in full[0]["content"]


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
    full, compact = SCHEMAS[name], json.loads(schema_text(SCHEMAS[name]))
    Draft202012Validator.check_schema(compact)
    for sample in corpus():
        assert verdicts(full, sample) == verdicts(compact, sample), (name, sample)


def test_the_corpus_has_valid_and_invalid_analyst_outputs_and_both_schemas_agree() -> None:
    full, compact = SCHEMAS["analyst"], json.loads(schema_text(SCHEMAS["analyst"]))
    accepted = [sample for sample in corpus() if verdicts(full, sample)]
    rejected = [sample for sample in corpus() if not verdicts(full, sample)]
    assert QUESTIONS_OK in accepted and INTERVIEW_OK in accepted and len(rejected) >= 12
    assert accepted == [sample for sample in corpus() if verdicts(compact, sample)]


def test_the_analyst_model_output_validators_agree_on_real_pydantic_cases() -> None:
    adapter = TypeAdapter(AnalystResponse)
    full, compact = SCHEMAS["analyst"], json.loads(schema_text(SCHEMAS["analyst"]))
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
