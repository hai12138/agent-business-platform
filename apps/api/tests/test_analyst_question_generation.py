"""Real provider services with parsed synthetic text and memory persistence; no DSH/PG I/O."""

import json
from collections.abc import Callable
from dataclasses import replace
from hashlib import sha256
from typing import Any

import pytest
from dsh_integration_support import FIXTURE_TOKEN, IntegrationCase
from pydantic import JsonValue, SecretStr, TypeAdapter, ValidationError
from test_analyst_discovery import no_io as no_io
from test_analyst_question_sets import payload
from test_model_qualification import SyntheticTransport

from agent_platform_api.analyst.domain import (
    AnalystContentRejection,
    AnalystError,
    ProviderAnalystOutcome,
    ProviderAnalystResponse,
    ProviderAnalystTurn,
    ProviderQuestions,
    StoredAnalystTurn,
    parse_analyst_output,
    parse_provider_analyst_output,
)
from agent_platform_api.analyst.execution_status import execution_status
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_execution.domain import (
    ProviderAdmission,
    ProviderClaim,
    ProviderResultRejected,
)
from agent_platform_api.provider_execution.service import ProviderExecutionService
from agent_platform_api.provider_http import ProviderUsageResult


class QuestionTransport(SyntheticTransport):
    def __init__(self, response: dict[str, Any], *, raw: bool = False) -> None:
        super().__init__()
        self.text, self.raw = json.dumps(response, ensure_ascii=False), raw

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        result = super().run_claim(claim, admission, context, resolve, cancelled)
        assert claim.source == "analyst_job"
        output = (
            json.loads(self.text) if self.raw
            else parse_provider_analyst_output(self.text).model_dump(mode="json")
        )
        return replace(result, output=output)


def setup(response: dict[str, Any], *, raw: bool = False) -> tuple[
    IntegrationCase, StoredAnalystTurn, ProviderAnalystWorker, QuestionTransport
]:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    service = ProviderAnalystService(case.analyst.service, case.ledger)
    admission = case.admission(service.context(conversation, turn.id))
    transport = QuestionTransport(response, raw=raw)
    execution = ProviderExecutionService(
        case.ledger, case.credentials, case.access, case.metadata, case.egress,
        admitted_ids=frozenset({admission.id}), transport=transport,
    )
    worker = ProviderAnalystWorker(
        service, case.access, execution, admissions={turn.id: admission.id}
    )
    return case, turn, worker, transport


def questions(options: int | None = 2) -> dict[str, Any]:
    question_set = payload(2, options or 0)
    response = {"kind": "questions", "questions": [q["question"] for q in question_set["items"]]}
    return response if options is None else response | {"question_set": question_set}


@pytest.mark.parametrize("options", [None, 0, 2])
def test_provider_questions_complete_once_with_full_evidence_and_unchanged_draft(
    options: int | None,
) -> None:
    response = questions(options)
    case, turn, worker, transport = setup(response)
    before = case.modeling.get(turn.business_id)
    history = case.modeling.history(turn.business_id)
    completed = worker.run(turn.conversation_id, turn.id)
    assert isinstance(completed, ProviderAnalystTurn) and completed.status == "questions"
    result = completed.provider_result
    assert result is not None and isinstance(result.response, ProviderQuestions)
    assert result.response.model_dump(mode="json") == response
    assert json.loads(result.output_canonical) == {"output": response}
    serialized = result.model_dump(mode="json")
    assert json.loads(completed.provider_result_canonical or "null") == serialized
    assert completed.result_hash == snapshot_hash(serialized)
    receipt = case.ledger.completion(completed.job.id)
    assert receipt is not None and receipt.status == "passed"
    assert receipt.output_hash == sha256(result.output_canonical.encode()).hexdigest()
    assert receipt.claim_id == result.receipt.claim_id == result.job_id == completed.job.id
    assert receipt.evidence_kind == result.receipt.evidence_kind == "synthetic_transport"
    assert (receipt.cost_minor_units, receipt.input_tokens, receipt.output_tokens) == (1, 5, 2)
    assert execution_status(completed, case.ledger).execution_state == "completed"
    with case.access.authenticated(FIXTURE_TOKEN):
        assert case.analyst.get_turn(turn.conversation_id, turn.id) == completed
        assistant = case.analyst.messages(turn.conversation_id)[-1]
    assert assistant.text == "\n".join(completed.questions) == "\n".join(response["questions"])
    assert assistant.role == "assistant" and assistant.turn_id == turn.id
    assert case.modeling.get(turn.business_id) == before
    assert case.modeling.history(turn.business_id) == history and not case.state.data["proposals"]
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        worker.run(turn.conversation_id, turn.id)
    assert transport.sent == len(case.state.data["claims"]) == 1
    assert len(case.state.data["completions"]) == 1


@pytest.mark.parametrize("fault", ["one_option", "duplicate", "extra", "projection", "null"])
def test_invalid_questions_retain_metering_and_fail_without_legacy_fallback(fault: str) -> None:
    response = questions(1 if fault == "one_option" else 2)
    item = response["question_set"]["items"][0]
    if fault == "duplicate":
        item["options"][1]["id"] = item["options"][0]["id"]
    if fault == "extra":
        item["options"][0]["approved"] = True
    if fault == "projection":
        item["question"] += "changed"
    if fault == "null":
        response["question_set"] = None
    parsed = parse_provider_analyst_output(json.dumps(response))
    assert isinstance(parsed, AnalystContentRejection) and parsed.code == "schema"
    assert 0 < len(parsed.problems) <= 20
    case, turn, worker, transport = setup(response)
    before = case.modeling.get(turn.business_id)
    completed = worker.run(turn.conversation_id, turn.id)
    assert isinstance(completed, ProviderAnalystTurn) and completed.status == "failed"
    assert completed.failure is not None and completed.failure.code == "analyst_output_schema"
    assert completed.failure.problems == parsed.problems
    assert completed.provider_result is None and completed.questions == ()
    assert completed.proposal_id is None and completed.result_hash is None
    receipt = case.ledger.completion(completed.job.id)
    assert receipt is not None and receipt.status == "passed"
    assert receipt.output_hash == snapshot_hash({"output": parsed.model_dump(mode="json")})
    assert receipt.evidence_kind == "synthetic_transport"
    assert (receipt.cost_minor_units, receipt.input_tokens, receipt.output_tokens) == (1, 5, 2)
    feedback = case.analyst.service.repository.messages(turn.conversation_id)[-1]
    assert feedback.role == "assistant" and "analyst_output_schema" in feedback.text
    assert case.modeling.get(turn.business_id) == before and not case.state.data["proposals"]
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        worker.run(turn.conversation_id, turn.id)
    assert transport.sent == len(case.state.data["claims"]) == 1
    assert len(case.state.data["completions"]) == 1


def test_unvalidated_bad_transport_output_remains_unknown_and_never_retries() -> None:
    case, turn, worker, transport = setup(questions(1), raw=True)
    with pytest.raises(ProviderResultRejected, match="provider_call_unknown"):
        worker.run(turn.conversation_id, turn.id)
    retained = case.analyst.service.repository.turn(turn.conversation_id, turn.id)
    assert isinstance(retained, ProviderAnalystTurn) and retained.status == "generating"
    assert retained.failure is None and retained.provider_result is None
    receipt = case.ledger.completion(retained.job.id)
    assert receipt is not None and receipt.status == "unknown" and receipt.output_hash is None
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        worker.run(turn.conversation_id, turn.id)
    assert transport.sent == len(case.state.data["claims"]) == 1
    assert len(case.state.data["completions"]) == 1


def test_new_response_and_outcome_keep_model_verdicts_and_legacy_parser_separate() -> None:
    raw = questions()
    parsed = parse_provider_analyst_output(json.dumps(raw))
    assert isinstance(parsed, ProviderQuestions)
    assert TypeAdapter(ProviderAnalystResponse).validate_python(raw) == parsed
    assert TypeAdapter(ProviderAnalystOutcome).validate_python(raw) == parsed
    rejection = parse_analyst_output(json.dumps(raw))
    assert isinstance(rejection, AnalystContentRejection) and rejection.code == "schema"
    assert TypeAdapter(ProviderAnalystOutcome).validate_python(rejection.model_dump()) == rejection
    with pytest.raises(ValidationError):
        TypeAdapter(ProviderAnalystResponse).validate_python(rejection.model_dump())
    interview = {"kind": "interview", "interview": {"statement": "Synthetic", "operations": [
        {"kind": "set_metadata", "value": {"name": "Fictional", "purpose": "Offline"}},
    ]}}
    old = parse_analyst_output(json.dumps(interview))
    assert parse_provider_analyst_output(json.dumps(interview)) == old
    assert TypeAdapter(ProviderAnalystResponse).validate_python(interview) == old
    assert TypeAdapter(ProviderAnalystOutcome).validate_python(interview) == old


@pytest.mark.parametrize("text,code", [
    ("{", "invalid_json"), ("null", "schema"),
    ('{"kind":"content_rejected","code":"schema"}', "schema"),
])
def test_provider_parser_bounded_rejection_is_platform_owned(text: str, code: str) -> None:
    parsed = parse_provider_analyst_output(text)
    assert isinstance(parsed, AnalystContentRejection) and parsed.code == code
    assert len(parsed.problems) <= 20
