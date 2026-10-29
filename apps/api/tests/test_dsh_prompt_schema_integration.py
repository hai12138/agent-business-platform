"""Actual pinned DSH wire with synthetic SSE and memory storage; no supplier network."""

import json
from typing import Any

import pytest
from dsh_integration_support import FIXTURE_TOKEN, IntegrationCase
from test_analyst_core_postgres import equipment_interview
from test_analyst_question_sets import payload
from test_dsh_host_integration import HostFactory, SocketPlan, case_transport
from test_dsh_host_integration import (
    enforce_no_network_and_observe_child_inputs as enforce_no_network_and_observe_child_inputs,
)
from test_dsh_host_integration import host_factory as host_factory

from agent_platform_api.analyst.domain import AnalystConfirmationRequest, ProviderAnalystTurn
from agent_platform_api.analyst.guidance import ANALYST_GUIDANCE_RULES
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.provider_boundary import ProviderOperatorConfiguration


@pytest.mark.parametrize("kind", ["questions", "interview"])
def test_native_dsh_wire_requires_all_union_tags_and_accepts_valid_output(
    host_factory: HostFactory, kind: str
) -> None:
    _run_native_dsh_case(host_factory, kind)


@pytest.mark.integration
@pytest.mark.parametrize("kind", ["options", "free", "invalid"])
def test_native_dsh_question_sets_use_pinned_schema_and_single_dispatch(
    host_factory: HostFactory, kind: str
) -> None:
    """Requires the explicit pinned DSH/OS-isolated driver; ordinary unit gates exclude it."""
    _run_native_dsh_case(host_factory, kind)


def _run_native_dsh_case(host_factory: HostFactory, kind: str) -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    original = case.modeling.get(conversation.business_id)
    service = ProviderAnalystService(case.analyst.service, case.ledger)
    admission = case.admission(service.context(conversation, turn.id))
    raw = admission.configuration.model_dump(mode="json")
    raw.update(
        execution_profile="business-analyst-max/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
    )
    assert isinstance(raw["deepseek"], dict)
    raw["deepseek"]["max_tokens"] = 65536
    admission = admission.model_copy(
        update={
            "configuration": ProviderOperatorConfiguration.model_validate(raw),
        }
    )
    case.state.data["admissions"][admission.id] = admission
    output = (
        {"kind": "questions", "questions": ["Which fictional equipment is in scope?"]}
        if kind == "questions"
        else {"kind": "interview", "interview": equipment_interview().model_dump(mode="json")}
    )
    if kind in {"options", "free", "invalid"}:
        question_set = payload(2, {"options": 2, "free": 0, "invalid": 1}[kind])
        output = {
            "kind": "questions", "question_set": question_set,
            "questions": [item["question"] for item in question_set["items"]],
        }
    plan = SocketPlan(json.dumps(output), retain_http_tail=True)
    transport = host_factory(plan)
    worker = ProviderAnalystWorker(
        service,
        case.access,
        case.execution(admission, case_transport(transport)),
        admissions={turn.id: admission.id},
    )
    try:
        completed = worker.run(conversation.id, turn.id)
    except Exception:
        pytest.fail(transport.diagnostic(plan), pytrace=False)
    assert completed.status == {"interview": "proposal", "invalid": "failed"}.get(kind, "questions")
    assert case.modeling.get(conversation.business_id) == original
    assert isinstance(completed, ProviderAnalystTurn)
    assert completed.job.context.modeling_guidance is not None
    assert completed.job.context.modeling_guidance.version == "analyst-modeling-guidance/5"
    if kind in {"options", "free"}:
        result = completed.provider_result
        assert result is not None and result.response.model_dump(mode="json") == output
        assert json.loads(result.output_canonical) == {"output": output}
        assistant = case.analyst.service.repository.messages(conversation.id)[-1]
        assert assistant.text == "\n".join(completed.questions)
    if kind == "invalid":
        assert completed.failure is not None and completed.failure.code == "analyst_output_schema"
        assert completed.failure.problems and completed.provider_result is None
        assert completed.questions == () and completed.proposal_id is None
    assert "tools" not in plan.wire
    assert plan.wire["thinking"] == {"type": "enabled"}
    assert plan.wire["reasoning_effort"] == "max" and plan.wire["max_tokens"] == 65536
    systems = [item["content"] for item in plan.wire["messages"] if item["role"] == "system"]
    assert len(systems) == 1 and isinstance(systems[0], str)
    assert systems[0].count("Schema: ") == 1
    schema = json.loads(systems[0].split("Schema: ", 1)[1])
    tagged: set[str] = set()

    def check_tags(node: Any) -> None:
        if isinstance(node, dict):
            if "discriminator" in node:
                tag = node["discriminator"]["propertyName"]
                for branch in node["oneOf"]:
                    ref = branch["$ref"].removeprefix("#/$defs/")
                    assert tag in schema["$defs"][ref]["required"]
                    tagged.add(ref)
            for child in node.values():
                check_tags(child)
        elif isinstance(node, list):
            for child in node:
                check_tags(child)

    check_tags(schema)
    assert {
        "ProviderQuestions",
        "StructuredInterview",
        "SetMetadata",
        "SetWorkflow",
        "SetDataSchema",
        "SetRuntimeDefinition",
    } <= tagged
    assert len(tagged) >= 12
    wire_text = json.dumps(plan.wire["messages"], ensure_ascii=False)
    assert "analyst-modeling-guidance/5" in wire_text
    assert all(rule in wire_text for rule in ANALYST_GUIDANCE_RULES[-2:])
    assert ANALYST_GUIDANCE_RULES[15] in wire_text
    assert "A field first filled by a later task stays required: false." not in wire_text
    assert transport.calls == transport.sent == plan.requests == 1
    assert plan.closed == 1 and plan.tail_reads == 0
    receipt = next(iter(case.state.data["completions"].values()))
    assert receipt.status == "passed" and (receipt.input_tokens, receipt.output_tokens) == (5, 2)
    if kind == "interview":
        with case.access.authenticated(FIXTURE_TOKEN):
            proposal = case.analyst.get_proposal(conversation.id, turn.id)
            assert proposal.status == "pending"
            command = AnalystConfirmationRequest(
                proposal_id=proposal.id,
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="schema-fix-confirmation",
            )
            confirmed = case.analyst.confirm(conversation.id, turn.id, command)
            assert case.analyst.confirm(conversation.id, turn.id, command) == confirmed
        draft = case.modeling.get(conversation.business_id)
        assert (
            draft.revision == 2
            and len(draft.blueprint.fields) == len(draft.blueprint.ui_fields) == 3
        )
        assert draft.blueprint.workflow is not None and len(draft.blueprint.workflow.nodes) == 3
    assert transport.sent == plan.requests == len(case.state.data["claims"]) == 1
    assert len(case.state.data["completions"]) == 1
