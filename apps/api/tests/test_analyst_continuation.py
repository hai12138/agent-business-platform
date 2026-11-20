"""Explicit continuation and advisory Proposal context, using memory-only real services."""

import json
from collections.abc import Callable
from copy import deepcopy
from uuid import UUID, uuid4

import pytest
from dsh_integration_support import FIXTURE_TOKEN
from psycopg import DatabaseError
from pydantic import JsonValue, SecretStr, ValidationError
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline
from test_model_qualification import runtime as runtime

from agent_platform_api.analyst.domain import (
    AnalystCancellationRequest,
    AnalystError,
    AnalystGenerationResult,
    AnalystMessageRequest,
    PendingAnalystProposal,
    ProviderAnalystContext,
    ProviderAnalystReceipt,
    ProviderAnalystResult,
    ProviderAnalystTurn,
    Questions,
    StructuredInterview,
)
from agent_platform_api.analyst.execution_status import execution_status
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.business.errors import ModelingError, RevisionConflict
from agent_platform_api.business.problems import ModelingProblem
from agent_platform_api.business.proposals import Interview, SetMetadata
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution.domain import (
    ProviderAdmission,
    ProviderClaim,
    ProviderCompletion,
    ProviderResultRejected,
)
from agent_platform_api.provider_http import ProviderUsageResult


def missing_runtime_transport(runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch) -> None:
    """Schema-valid Interview that the unchanged v4 Blueprint invariants reject."""
    response = StructuredInterview.model_validate(
        {
            "kind": "interview",
            "interview": {
                "statement": "A fictional human review without its runtime definition.",
                "operations": [
                    {
                        "kind": "set_workflow",
                        "value": {
                            "id": str(uuid4()),
                            "revision": 1,
                            "bpmn_xml": '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">'
                            '<process id="fictional"><startEvent id="start"/>'
                            '<userTask id="review"/><endEvent id="end"/>'
                            '<sequenceFlow id="a" sourceRef="start" targetRef="review"/>'
                            '<sequenceFlow id="b" sourceRef="review" targetRef="end"/>'
                            "</process></definitions>",
                            "nodes": [
                                {"id": "start", "name": "Start", "kind": "start"},
                                {"id": "review", "name": "Review", "kind": "human_task"},
                                {"id": "end", "name": "End", "kind": "end"},
                            ],
                        },
                    }
                ],
            },
        }
    )

    def run_claim(
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        assert not cancelled()
        resolve()
        runtime.wire.sent += 1
        return ProviderUsageResult(response.model_dump(mode="json"), 1, 5, 2)

    monkeypatch.setattr(runtime.wire, "run_claim", run_claim)


def test_invalid_blueprint_ends_failed_retains_passed_ledger_and_allows_new_turn(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    before = case.modeling.get(conversation.business_id)
    missing_runtime_transport(runtime, monkeypatch)
    analyst = ProviderAnalystService(case.analyst.service, case.ledger)
    runtime.run_analyst(case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst)
    retained = analyst.repository.turn(conversation.id, turn.id)
    assert isinstance(retained, ProviderAnalystTurn) and retained.status == "failed"
    assert retained.proposal_id is None and retained.provider_result is None
    receipt = case.ledger.completion(retained.job.id)
    assert receipt is not None and receipt.status == "passed"
    assert receipt.evidence_kind == "synthetic_transport" and receipt.cost_minor_units == 1
    assert execution_status(retained, case.ledger).execution_state == "completed"
    assert case.modeling.get(conversation.business_id) == before
    # The platform-rejected proposal triggered exactly one automatic repair Turn,
    # which ran the same invalid generation and failed as well.
    assert not case.state.data["proposals"] and runtime.wire.sent == 3
    repair_message = analyst.repository.messages(conversation.id)[-2]
    assert repair_message.role == "user" and "修正后重新生成" in repair_message.text
    repair = analyst.repository.turn(conversation.id, repair_message.turn_id)
    assert isinstance(repair, ProviderAnalystTurn) and repair.status == "failed"
    with pytest.raises(AnalystError, match="^analyst_turn_not_accepted$"):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    with case.access.authenticated(FIXTURE_TOKEN):
        assert case.analyst.get_turn(conversation.id, turn.id) == retained
        fresh = case.analyst.send(
            conversation.id,
            turn.request.model_copy(update={"idempotency_key": "correct-domain-rejected-output"}),
        )
        assert fresh.id != retained.id and fresh.status == "accepted" and fresh.job is None
    assert runtime.wire.sent == len(case.state.data["claims"]) == 3
    assert case.ledger.completion(retained.job.id) == receipt
    assert case.modeling.get(conversation.business_id) == before


def test_every_domain_rejection_is_a_definite_failed_result_with_feedback(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    before = case.modeling.get(conversation.business_id)
    missing_runtime_transport(runtime, monkeypatch)
    problem = ModelingProblem(path="workflow", type="not_executable", message="pool requires claim")

    def reject(*_args: object, **_kwargs: object) -> None:
        raise ModelingError("proposal_not_executable", problems=(problem,))

    monkeypatch.setattr(case.modeling, "propose", reject)
    analyst = ProviderAnalystService(case.analyst.service, case.ledger)
    runtime.run_analyst(case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst)
    retained = analyst.repository.turn(conversation.id, turn.id)
    assert isinstance(retained, ProviderAnalystTurn) and retained.status == "failed"
    assert retained.failure is not None and retained.failure.code == "proposal_not_executable"
    assert retained.failure.problems == (problem,)
    assert retained.proposal_id is None and retained.provider_result is None
    receipt = case.ledger.completion(retained.job.id)
    assert receipt is not None and receipt.status == "passed"
    assert execution_status(retained, case.ledger).execution_state == "completed"
    # One automatic repair Turn followed the failed proposal; its identical
    # generation failed again, and the feedback names the same problems.
    messages = analyst.repository.messages(conversation.id)
    assert len(messages) == 4
    repair_message = messages[-2]
    assert repair_message.role == "user" and "修正后重新生成" in repair_message.text
    repair = analyst.repository.turn(conversation.id, repair_message.turn_id)
    assert isinstance(repair, ProviderAnalystTurn) and repair.status == "failed"
    feedback = messages[-1]
    assert feedback.role == "assistant" and feedback.turn_id == repair.id
    assert "proposal_not_executable" in feedback.text and "pool requires claim" in feedback.text
    assert case.modeling.get(conversation.business_id) == before
    assert not case.state.data["proposals"] and runtime.wire.sent == 3


@pytest.mark.parametrize("fault", ["storage", "authority", "revision", "unknown"])
def test_only_exact_invalid_blueprint_is_a_definite_failed_result(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    before = case.modeling.get(conversation.business_id)
    missing_runtime_transport(runtime, monkeypatch)
    failure = {
        "storage": DatabaseError("synthetic storage failure"),
        "authority": AccessDeniedError(),
        "revision": RevisionConflict(1, 2),
        "unknown": RuntimeError("synthetic unclassified failure"),
    }[fault]

    def reject(*_args: object, **_kwargs: object) -> None:
        raise failure

    monkeypatch.setattr(case.modeling, "propose", reject)
    analyst = ProviderAnalystService(case.analyst.service, case.ledger)
    with pytest.raises(type(failure)) as caught:
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    assert caught.value is failure
    retained = analyst.repository.turn(conversation.id, turn.id)
    assert retained.status == "generating" and retained.job is not None
    receipt = case.ledger.completion(retained.job.id)
    assert receipt is not None and receipt.status == "passed"
    assert execution_status(retained, case.ledger).execution_state == "result_pending"
    assert case.modeling.get(conversation.business_id) == before
    assert not case.state.data["proposals"] and runtime.wire.sent == 2


@pytest.mark.parametrize("prepared", [False, True])
def test_open_turn_rejects_new_input_but_returns_exact_idempotent_replay(
    runtime: MemoryRuntime, prepared: bool
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    with case.access.authenticated(FIXTURE_TOKEN):
        if prepared:
            case.analyst.prepare_generation(conversation.id, turn.id)
        saved = deepcopy(case.state.data)
        replay = case.analyst.send(conversation.id, turn.request)
        assert replay.id == turn.id
        with pytest.raises(AnalystError, match="^analyst_turn_in_progress$"):
            case.analyst.send(
                conversation.id,
                turn.request.model_copy(update={"idempotency_key": "new-explicit-message"}),
            )
        assert case.state.data == saved and runtime.wire.sent == 1


def test_unknown_requires_explicit_cancel_before_new_turn_and_keeps_receipt(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, case.ledger)
    original_snapshot = case.security.policy_snapshot
    pending_fault = False

    def snapshot() -> PolicySnapshot:
        nonlocal pending_fault
        if pending_fault:
            pending_fault = False
            raise TimeoutError("synthetic_metadata_deadline")
        return original_snapshot()

    def unknown(
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        nonlocal pending_fault
        assert not cancelled()
        resolve()
        runtime.wire.sent += 1
        pending_fault = True
        assert cancelled()
        raise ProviderBoundaryError("provider_timeout", outcome_unknown=True)

    monkeypatch.setattr(case.security, "policy_snapshot", snapshot)
    monkeypatch.setattr(runtime.wire, "run_claim", unknown)
    with pytest.raises(ProviderResultRejected):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    retained = analyst.repository.turn(conversation.id, turn.id)
    assert retained.status == "generating" and retained.job is not None
    receipt = case.ledger.completion(retained.job.id)
    claim = case.ledger.claim(retained.job.id)
    assert receipt is not None and receipt.status == "unknown" and claim is not None
    new_request = AnalystMessageRequest(
        expected_conversation_revision=conversation.revision,
        expected_business_revision=1,
        idempotency_key="human-new-round",
        text="A separate fictitious follow-up after explicitly ending the uncertain round.",
    )
    with case.access.authenticated(FIXTURE_TOKEN):
        with pytest.raises(AnalystError, match="^analyst_turn_in_progress$"):
            case.analyst.send(conversation.id, new_request)
        cancelled_turn = case.analyst.cancel(
            conversation.id,
            turn.id,
            AnalystCancellationRequest(
                expected_conversation_revision=conversation.revision,
                expected_turn_revision=retained.revision,
            ),
        )
        # Read recovery after a lost cancel response is sufficient; no re-invocation.
        assert case.analyst.get_turn(conversation.id, turn.id) == cancelled_turn
        assert cancelled_turn.status == "cancelled"
        assert execution_status(cancelled_turn, case.ledger).execution_state == "unknown"
        fresh = case.analyst.send(conversation.id, new_request)
        assert fresh.id != turn.id and fresh.status == "accepted" and fresh.job is None
        assert case.analyst.send(conversation.id, new_request) == fresh
    assert case.ledger.completion(claim.id) == receipt and case.ledger.claim(claim.id) == claim
    assert len(case.state.data["claims"]) == runtime.wire.sent == 2
    with pytest.raises(AnalystError, match="^analyst_turn_not_accepted$"):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    assert case.modeling.get(conversation.business_id).revision == 1
    assert not case.state.data["proposals"]


def test_direct_transport_timeout_keeps_unknown_generating_until_explicit_end(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, case.ledger)

    def timeout(
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        assert not cancelled()
        resolve()
        runtime.wire.sent += 1
        raise ProviderBoundaryError("provider_timeout", outcome_unknown=True)

    monkeypatch.setattr(runtime.wire, "run_claim", timeout)
    with pytest.raises(ProviderResultRejected, match="^provider_call_unknown$"):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    retained = analyst.repository.turn(conversation.id, turn.id)
    assert retained.status == "generating" and retained.job is not None
    receipt = case.ledger.completion(retained.job.id)
    assert receipt is not None and receipt.status == "unknown"
    assert receipt.diagnostic_code == "timeout" and receipt.cost_minor_units is None
    before = deepcopy(case.state.data)
    with case.access.authenticated(FIXTURE_TOKEN):
        assert case.analyst.get_turn(conversation.id, turn.id) == retained
        assert execution_status(retained, case.ledger).execution_state == "unknown"
        with pytest.raises(AnalystError, match="^analyst_turn_in_progress$"):
            case.analyst.send(
                conversation.id,
                turn.request.model_copy(update={"idempotency_key": "before-ending"}),
            )
    assert case.state.data == before
    with case.access.authenticated(FIXTURE_TOKEN):
        ended = case.analyst.cancel(
            conversation.id,
            turn.id,
            AnalystCancellationRequest(
                expected_conversation_revision=conversation.revision,
                expected_turn_revision=retained.revision,
            ),
        )
        assert ended.status == "cancelled"
        fresh = case.analyst.send(
            conversation.id,
            turn.request.model_copy(update={"idempotency_key": "after-explicit-end"}),
        )
        assert fresh.id != turn.id and fresh.status == "accepted"
    assert case.ledger.completion(retained.job.id) == receipt
    assert runtime.wire.sent == len(case.state.data["claims"]) == 2
    assert case.modeling.get(conversation.business_id).revision == 1


def test_cancelled_generation_cannot_apply_late_output(runtime: MemoryRuntime) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    with case.access.authenticated(FIXTURE_TOKEN):
        job = case.analyst.prepare_generation(conversation.id, turn.id)
        current = case.analyst.get_turn(conversation.id, turn.id)
        case.analyst.cancel(
            conversation.id,
            turn.id,
            AnalystCancellationRequest(
                expected_conversation_revision=conversation.revision,
                expected_turn_revision=current.revision,
            ),
        )
        with pytest.raises(AnalystError, match="^analyst_turn_cancelled$"):
            case.analyst.complete_generation(
                conversation.id,
                turn.id,
                AnalystGenerationResult(
                    job_id=job.id,
                    turn_id=turn.id,
                    context_hash=job.context_hash,
                    response=Questions(questions=("Late synthetic response",)),
                ),
            )
    assert case.modeling.get(conversation.business_id).revision == 1
    assert not case.state.data["proposals"]


@pytest.mark.parametrize(
    "fault", ["source", "source_id", "owner_id", "requested_by", "context_hash"]
)
def test_unknown_retention_requires_exact_claim_association(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, case.ledger)

    def timeout(
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        assert not cancelled()
        resolve()
        runtime.wire.sent += 1
        raise ProviderBoundaryError("provider_timeout", outcome_unknown=True)

    original_completion = case.ledger.completion
    original_claim = case.ledger.claim

    def mismatch(identity: UUID) -> ProviderClaim | None:
        claim = original_claim(identity)
        completion = original_completion(identity)
        if claim is not None and completion is not None and completion.status == "unknown":
            value = (
                "connection_test"
                if fault == "source"
                else "0" * 64
                if fault == "context_hash"
                else uuid4()
            )
            return claim.model_copy(update={fault: value})
        return claim

    monkeypatch.setattr(runtime.wire, "run_claim", timeout)
    monkeypatch.setattr(case.ledger, "claim", mismatch)
    with pytest.raises(ProviderResultRejected, match="^provider_result_unavailable$"):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    retained = analyst.repository.turn(conversation.id, turn.id)
    assert retained.status == "generating" and retained.job is not None
    receipt = original_completion(retained.job.id)
    assert receipt is not None and receipt.status == "unknown"
    assert runtime.wire.sent == len(case.state.data["claims"]) == 2
    assert not case.state.data["proposals"]


def test_definite_transport_block_still_ends_failed_without_usage_fabrication(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, case.ledger)

    def blocked(*_args: object) -> ProviderUsageResult:
        raise ProviderBoundaryError("provider_invalid_key", outcome_unknown=False)

    monkeypatch.setattr(runtime.wire, "run_claim", blocked)
    with pytest.raises(AnalystError, match="^analyst_generation_failed$"):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    retained = analyst.repository.turn(conversation.id, turn.id)
    assert retained.status == "failed" and retained.job is not None
    receipt = case.ledger.completion(retained.job.id)
    assert isinstance(receipt, ProviderCompletion) and receipt.status == "blocked"
    assert receipt.cost_minor_units is None and runtime.wire.sent == 1


@pytest.mark.parametrize("state", ["pending", "rejected", "confirmed", "stale"])
def test_pending_proposal_is_context_advice_never_the_draft(
    runtime: MemoryRuntime, state: str
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, case.ledger)
    initial = analyst.context(conversation, turn.id)
    assert "pending_proposal" not in initial.model_dump(mode="json")
    assert (
        ProviderAnalystContext.model_validate(initial.model_dump()).model_dump()
        == initial.model_dump()
    )
    draft = case.modeling.get(conversation.business_id).blueprint
    interview = Interview(
        statement="An unconfirmed fictitious modeling suggestion.",
        operations=(
            SetMetadata(value=draft.metadata.model_copy(update={"purpose": "Proposed only"})),
        ),
    )
    with case.access.authenticated(FIXTURE_TOKEN):
        job = case.analyst.prepare_generation(conversation.id, turn.id)
        completed = case.analyst.complete_generation(
            conversation.id,
            turn.id,
            AnalystGenerationResult(
                job_id=job.id,
                turn_id=turn.id,
                context_hash=job.context_hash,
                response=StructuredInterview(interview=interview),
            ),
        )
        proposal = case.analyst.get_proposal(conversation.id, turn.id)
        if state != "pending":
            # Boundary-state fixture only; acceptance/rejection command coverage lives elsewhere.
            case.state.data["proposals"][proposal.id] = proposal.model_copy(
                update={"base_revision": 2} if state == "stale" else {"status": state}
            )
        next_turn = case.analyst.send(
            conversation.id,
            turn.request.model_copy(
                update={"idempotency_key": "discuss-proposal", "text": "Revise that suggestion."}
            ),
        )
    context = analyst.context(conversation, next_turn.id)
    assert (
        context.authoritative_draft
        == draft
        == case.modeling.get(conversation.business_id).blueprint
    )
    assert case.modeling.get(conversation.business_id).revision == 1
    if state == "pending":
        assert completed.proposal_id == proposal.id and context.pending_proposal is not None
        assert context.pending_proposal == PendingAnalystProposal(
            id=proposal.id,
            business_id=conversation.business_id,
            base_revision=1,
            interview=interview,
        )
        stripped = context.model_dump(mode="json", exclude={"pending_proposal"})
        assert snapshot_hash(context.model_dump(mode="json")) != snapshot_hash(stripped)
        with pytest.raises(ValidationError, match="analyst_pending_proposal_conflict"):
            ProviderAnalystContext.model_validate(context.model_dump() | {"business_revision": 2})
    else:
        assert context.pending_proposal is None


def test_large_valid_structured_response_is_not_limited_to_old_32k() -> None:
    from agent_platform_api.business.domain import DataField, SourceAuthority
    from agent_platform_api.business.proposals import SetDataSchema

    fields = tuple(
        DataField(
            id=uuid4(),
            code=f"field_{index}",
            name="Fictional field " + "x" * 130,
            field_type="text",
            source=SourceAuthority(kind="PlatformOwned"),
        )
        for index in range(150)
    )
    response = StructuredInterview(
        interview=Interview(
            statement="A bounded synthetic data schema.",
            operations=(SetDataSchema(fields=fields, ui_fields=()),),
        )
    )
    canonical = json.dumps(
        {"output": response.model_dump(mode="json")},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    assert 32768 < len(canonical.encode()) < 262144
    job = uuid4()
    result = ProviderAnalystResult(
        job_id=job,
        turn_id=uuid4(),
        context_hash="1" * 64,
        response=response,
        receipt=ProviderAnalystReceipt(claim_id=job, evidence_kind="synthetic_transport"),
        output_canonical=canonical,
    )
    assert result.output_canonical == canonical
