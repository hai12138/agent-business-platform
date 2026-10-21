import json
from copy import deepcopy
from hashlib import sha256
from typing import Any
from uuid import uuid4

import pytest
from dsh_integration_support import IntegrationCase
from pydantic import TypeAdapter, ValidationError
from test_analyst_discovery import no_io as no_io
from test_analyst_execution_status import fixture

from agent_platform_api.analyst.domain import (
    AnalystContentRejection,
    AnalystOutcome,
    AnalystResponse,
    ProviderAnalystResult,
    ProviderAnalystTurn,
    ProviderQuestions,
    Questions,
    parse_analyst_output,
    parse_analyst_turn,
)
from agent_platform_api.analyst.execution_status import ExecutionStatusConflict, execution_status
from agent_platform_api.business.version import snapshot_hash


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def seal(raw: dict[str, Any]) -> None:
    result = raw["provider_result"]
    result["output_canonical"] = canonical({"output": result["response"]})
    raw["provider_result_canonical"] = canonical(result)
    raw["result_hash"] = snapshot_hash(result)


def retained(*, rich: bool) -> tuple[IntegrationCase, dict[str, Any]]:
    case, pending = fixture("passed")
    response: dict[str, Any] = {"kind": "questions", "questions": ["由谁登记？"]}
    if rich:
        response["question_set"] = {
            "schema_version": "analyst-question-set/1",
            "items": [{"id": "q1", "question": "由谁登记？", "options": [
                {"id": "o1", "label": "申请人", "description": "  自行登记\n"},
                {"id": "o2", "label": "管理员"},
            ]}],
        }
    raw = pending.model_dump(mode="json")
    raw.update(status="questions", revision=3, questions=response["questions"],
               evidence_kind="synthetic_transport", provider_result={
                   "job_id": str(pending.job.id), "turn_id": str(pending.id),
                   "context_hash": pending.job.context_hash, "response": response,
                   "receipt": {"claim_id": str(pending.job.id),
                               "evidence_kind": "synthetic_transport"},
               })
    seal(raw)
    completion = case.state.data["completions"][pending.job.id]
    case.state.data["completions"][pending.job.id] = completion.model_copy(update={
        "output_hash": sha256(raw["provider_result"]["output_canonical"].encode()).hexdigest(),
    })
    return case, raw


def test_legacy_dict_and_question_instance_preserve_exact_canonical_and_hash() -> None:
    _, raw = retained(rich=False)
    original = deepcopy(raw)
    restored = parse_analyst_turn(raw)
    assert restored.model_dump(mode="json") == original == raw
    assert canonical(restored.model_dump(mode="json")) == canonical(original)
    result = raw["provider_result"]
    restored_result = ProviderAnalystResult.model_validate(result | {
        "response": Questions.model_validate(result["response"]),
    })
    assert restored_result.model_dump(mode="json") == result
    assert snapshot_hash(restored_result.model_dump(mode="json")) == raw["result_hash"]
    assert "question_set" not in restored_result.response.model_dump(mode="json")


def test_rich_retained_turn_round_trips_with_original_projection_and_receipt() -> None:
    case, raw = retained(rich=True)
    restored = ProviderAnalystTurn.model_validate_json(canonical(raw))
    assert restored.model_dump(mode="json") == raw
    assert restored.questions == ("由谁登记？",)
    assert restored.provider_result is not None
    response = restored.provider_result.response
    assert isinstance(response, ProviderQuestions) and response.question_set is not None
    assert response.question_set.items[0].options[0].description == "  自行登记\n"
    assert execution_status(restored, case.ledger).execution_state == "completed"
    assert case.state.data["turns"][restored.id].status == "generating"


@pytest.mark.parametrize("kind", ["interview", "content_rejected"])
def test_other_provider_outcomes_round_trip_and_reject_question_metadata(kind: str) -> None:
    _, raw = retained(rich=False)
    response: dict[str, Any] = (
        {"kind": kind, "interview": {"statement": "保留业务", "operations": [
            {"kind": "set_metadata", "value": {"name": "虚构业务", "purpose": "离线验证"}},
        ]}}
        if kind == "interview" else {"kind": kind, "code": "schema", "problems": []}
    )
    raw["provider_result"]["response"] = response
    seal(raw)
    result = raw["provider_result"]
    parser: TypeAdapter[Any] = TypeAdapter(AnalystOutcome)
    for value in (response, parser.validate_python(response)):
        restored = ProviderAnalystResult.model_validate(result | {"response": value})
        assert restored.model_dump(mode="json") == result
        assert snapshot_hash(restored.model_dump(mode="json")) == raw["result_hash"]
    response["question_set"] = {"schema_version": "analyst-question-set/1", "items": []}
    seal(raw)
    with pytest.raises(ValidationError):
        ProviderAnalystResult.model_validate(result)


@pytest.mark.parametrize("fault", ["null", "projection", "extra", "padded"])
def test_invalid_set_is_not_silently_dropped(fault: str) -> None:
    _, raw = retained(rich=True)
    response = raw["provider_result"]["response"]
    if fault == "null":
        response["question_set"] = None
    elif fault == "extra":
        response["question_set"]["approved"] = True
    else:
        response["question_set"]["items"][0]["question"] = (
            "改写" if fault == "projection" else "  由谁登记？\n"
        )
    seal(raw)
    with pytest.raises(ValidationError):
        ProviderAnalystTurn.model_validate(raw)


@pytest.mark.parametrize(
    "fault", ["option", "output_rehashed", "output", "result", "hash", "receipt", "turn"]
)
def test_tampered_retained_evidence_is_rejected(fault: str) -> None:
    _, raw = retained(rich=True)
    result = raw["provider_result"]
    if fault in {"option", "output_rehashed"}:
        result["response"]["question_set"]["items"][0]["options"][0]["label"] = "伪造"
        if fault == "output_rehashed":
            result["output_canonical"] = canonical({"output": result["response"]})
    elif fault == "output":
        result["output_canonical"] = canonical({"output": {"kind": "questions"}})
    elif fault == "result":
        raw["provider_result_canonical"] = "{}"
    elif fault == "hash":
        raw["result_hash"] = "a" * 64
    elif fault == "receipt":
        result["receipt"]["claim_id"] = str(uuid4())
        seal(raw)
    else:
        raw["questions"] = ["不匹配"]
    with pytest.raises(ValidationError):
        ProviderAnalystTurn.model_validate(raw)


def test_rehashed_option_still_requires_original_ledger_output_hash() -> None:
    case, raw = retained(rich=True)
    raw["provider_result"]["response"]["question_set"]["items"][0]["options"][0]["label"] = "伪造"
    seal(raw)
    restored = ProviderAnalystTurn.model_validate(raw)
    with pytest.raises(ExecutionStatusConflict):
        execution_status(restored, case.ledger)


def test_reader_does_not_expand_old_response_outcome_or_parser() -> None:
    _, raw = retained(rich=True)
    response = raw["provider_result"]["response"]
    for kind in (AnalystResponse, AnalystOutcome):
        parser: TypeAdapter[Any] = TypeAdapter(kind)
        assert "question_set" not in canonical(parser.json_schema())
        with pytest.raises(ValidationError):
            parser.validate_python(response)
    rejected = parse_analyst_output(canonical(response))
    assert isinstance(rejected, AnalystContentRejection) and rejected.code == "schema"
