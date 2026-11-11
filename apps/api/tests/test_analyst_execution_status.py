"""Socketless status reads use the actual owner/read middleware and memory ledger."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Literal
from uuid import uuid4

import pytest
from dsh_integration_support import IntegrationCase, MemoryDirectory
from fastapi import FastAPI
from test_analyst_discovery import app_for, request
from test_analyst_discovery import no_io as no_io
from test_model_qualification import SyntheticTransport

from agent_platform_api.analyst.domain import (
    ProviderAnalystReceipt,
    ProviderAnalystResult,
    ProviderAnalystTurn,
    Questions,
)
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_execution.domain import ProviderClaim, ProviderCompletion
from agent_platform_api.provider_execution.manual_probe import ManualConnectionProbe


def fixture(
    status: Literal["passed", "unknown", "blocked"] | None = "unknown",
    diagnostic: Literal["invalid_key", "timeout", "provider_rejected", "unknown"] | None = None,
) -> tuple[IntegrationCase, ProviderAnalystTurn]:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    service = ProviderAnalystService(case.analyst.service, case.ledger)
    context = service.context(conversation, turn.id)
    admission = case.admission(context)
    job = service.prepare(conversation, turn.id, admission.id, uuid4())
    case.ledger.reserve(
        ProviderClaim(
            id=job.id,
            source_id=job.id,
            source="analyst_job",
            admission_id=admission.id,
            owner_id=conversation.owner_id,
            requested_by=conversation.owner_id,
            business_id=conversation.business_id,
            context_hash=job.context_hash,
            evidence_hash=snapshot_hash(admission.configuration.evidence.model_dump(mode="json")),
            reserved_minor_units=admission.configuration.max_cost_minor_units,
            egress_revisions=((uuid4(), 1),),
            created_at=datetime.now(UTC),
            trace_id=uuid4(),
        )
    )
    if status is not None:
        case.ledger.complete(
            ProviderCompletion(
                claim_id=job.id,
                status=status,
                diagnostic_code=diagnostic,
                evidence_kind="synthetic_transport" if status == "passed" else None,
                cost_minor_units=1 if status == "passed" else None,
                input_tokens=1 if status == "passed" else None,
                output_tokens=1 if status == "passed" else None,
                output_hash="a" * 64 if status == "passed" else None,
                completed_at=datetime.now(UTC),
                trace_id=uuid4(),
            )
        )
    saved = case.state.data["turns"][turn.id]
    assert isinstance(saved, ProviderAnalystTurn)
    return case, saved


def app(case: IntegrationCase) -> FastAPI:
    application = app_for(case)
    probe = ManualConnectionProbe(
        "unused-offline",
        case.credentials,
        case.access,
        lambda _registry_id: None,
        SyntheticTransport(),
    )
    probe.repository = case.ledger
    application.state.manual_connection_probe = probe
    return application


def path(turn: ProviderAnalystTurn) -> str:
    return f"/v1/analyst-conversations/{turn.conversation_id}/turns/{turn.id}/execution-status"


def test_completed_unknown_ledger_is_visible_without_changing_generating_turn() -> None:
    case, turn = fixture("unknown", "timeout")
    before = deepcopy(case.state.data)
    status, body = request(app(case), path(turn))
    assert status == 200
    receipt = case.ledger.completion(turn.job.id)
    assert receipt is not None
    assert body == {
        "conversation_id": str(turn.conversation_id),
        "turn_id": str(turn.id),
        "turn_revision": turn.revision,
        "execution_state": "unknown",
        "diagnostic_code": "timeout",
        "completed_at": receipt.model_dump(mode="json")["completed_at"],
    }
    assert case.state.data == before and case.state.data["turns"][turn.id].status == "generating"


@pytest.mark.parametrize(
    ("receipt", "expected"),
    [(None, "pending"), ("passed", "result_pending"), ("blocked", "blocked")],
)
def test_provider_status_is_derived_only_from_exact_retained_receipt(
    receipt: Literal["passed", "unknown", "blocked"] | None, expected: str
) -> None:
    case, turn = fixture(receipt)
    before = deepcopy(case.state.data)
    status, body = request(app(case), path(turn))
    assert status == 200 and body["execution_state"] == expected
    assert body["diagnostic_code"] is None
    assert (body["completed_at"] is None) == (receipt is None)
    assert case.state.data == before


@pytest.mark.parametrize("receipt", ["unknown", "blocked"])
@pytest.mark.parametrize("terminal", ["failed", "cancelled"])
def test_uncertain_accounting_takes_priority_over_closed_turn(
    receipt: Literal["passed", "unknown", "blocked"], terminal: str
) -> None:
    case, turn = fixture(receipt)
    case.state.data["turns"][turn.id] = turn.model_copy(update={"status": terminal, "revision": 3})
    status, body = request(app(case), path(turn))
    assert status == 200 and body["execution_state"] == receipt and body["turn_revision"] == 3


@pytest.mark.parametrize("terminal", ["failed", "cancelled"])
def test_closed_provider_turn_without_completion_does_not_invent_completion_time(
    terminal: str,
) -> None:
    case, turn = fixture(None)
    case.state.data["turns"][turn.id] = turn.model_copy(update={"status": terminal})
    status, body = request(app(case), path(turn))
    assert status == 200 and body["execution_state"] == "completed"
    assert body["completed_at"] is None and body["diagnostic_code"] is None


@pytest.mark.parametrize(
    "turn_status", ["accepted", "questions", "proposal", "failed", "cancelled", "generating"]
)
def test_legacy_status_does_not_fabricate_provider_receipts(turn_status: str) -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    case.state.data["turns"][turn.id] = turn.model_copy(update={"status": turn_status})
    url = f"/v1/analyst-conversations/{conversation.id}/turns/{turn.id}/execution-status"
    status, body = request(app_for(case), url)
    if turn_status == "generating":
        assert status == 409 and body == {"detail": "analyst_execution_status_not_ready"}
    else:
        assert status == 200
        assert body["execution_state"] == (
            "not_started" if turn_status == "accepted" else "completed"
        )
        assert body["completed_at"] is None and body["diagnostic_code"] is None


@pytest.mark.parametrize(
    ("table", "field", "value"),
    [
        ("claims", "requested_by", uuid4()),
        ("claims", "owner_id", uuid4()),
        ("claims", "business_id", uuid4()),
        ("claims", "admission_id", uuid4()),
        ("claims", "source_id", uuid4()),
        ("claims", "id", uuid4()),
        ("claims", "source", "connection_test"),
        ("claims", "context_hash", "b" * 64),
        ("claims", "evidence_hash", "b" * 64),
        ("admissions", "id", uuid4()),
        ("admissions", "business_id", uuid4()),
        ("admissions", "business_revision", 99),
        ("admissions", "approved_context_hash", "b" * 64),
        ("completions", "claim_id", uuid4()),
    ],
)
def test_mismatched_ledger_is_finite_conflict_not_pending(
    table: str, field: str, value: object
) -> None:
    case, turn = fixture()
    rows = case.state.data[table]  # type: ignore[literal-required]
    key = turn.job.provider_admission_id if table == "admissions" else turn.job.id
    rows[key] = rows[key].model_copy(update={field: value})
    before = deepcopy(case.state.data)
    status, body = request(app(case), path(turn))
    assert status == 409 and body == {"detail": "analyst_execution_status_not_ready"}
    assert case.state.data == before


def test_status_binds_claim_requester_not_custodian_owner() -> None:
    """A9/R5: claim.owner_id is custodian storage metadata; requested_by is the turn owner."""
    case, turn = fixture(status=None)
    claim = case.state.data["claims"][turn.job.id]
    custodian = uuid4()
    admissions = case.state.data["admissions"]
    admissions[turn.job.provider_admission_id] = admissions[
        turn.job.provider_admission_id
    ].model_copy(update={"owner_id": custodian})
    assert custodian != turn.owner_id
    case.state.data["claims"][turn.job.id] = claim.model_copy(
        update={"owner_id": custodian, "requested_by": turn.owner_id}
    )
    status, body = request(app(case), path(turn))
    assert status == 200 and body["execution_state"] == "pending"


@pytest.mark.parametrize("missing", ["admissions", "claims"])
def test_missing_ledger_record_is_not_ready_and_can_recover_by_reading(missing: str) -> None:
    case, turn = fixture()
    rows = case.state.data[missing]  # type: ignore[literal-required]
    identity = turn.job.provider_admission_id if missing == "admissions" else turn.job.id
    original = rows.pop(identity)
    application = app(case)
    assert request(application, path(turn))[0] == 409
    case.state.data[missing][identity] = original  # type: ignore[literal-required]
    assert request(application, path(turn))[1]["execution_state"] == "unknown"


def test_ledger_service_absence_or_read_failure_stays_503_without_private_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case, turn = fixture()
    # Existing protection deliberately masks all upstream 5xx into this finite envelope.
    unavailable = (
        503,
        {"code": "access_unavailable", "detail": "Protected access is unavailable."},
    )
    assert request(app_for(case), path(turn)) == unavailable

    def broken(*_args: object) -> None:
        raise RuntimeError("PRIVATE_DATABASE_OR_PROVIDER_DETAIL")

    monkeypatch.setattr(case.ledger, "completion", broken)
    assert request(app(case), path(turn)) == unavailable


def test_status_does_not_resolve_credentials_reapply_policy_or_reject_historical_expiry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case, turn = fixture()
    identity = turn.job.provider_admission_id
    original = case.state.data["admissions"][identity]
    case.state.data["admissions"][identity] = original.model_copy(
        update={
            "created_at": datetime.now(UTC) - timedelta(days=2),
            "expires_at": datetime.now(UTC) - timedelta(days=1),
        }
    )
    application = app(case)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("status cannot resolve or dispatch")

    monkeypatch.setattr(case.credentials, "use_binding", forbidden)
    monkeypatch.setattr(application.state.manual_connection_probe, "policy", forbidden)
    monkeypatch.setattr(application.state.manual_connection_probe, "_execution", forbidden)
    assert request(application, path(turn))[1]["execution_state"] == "unknown"


def test_status_requires_current_human_business_read_not_conversation_ownership() -> None:
    case, turn = fixture()
    application = app(case)
    assert request(application, path(turn), token=None)[0] == 401
    role = case.security.policies[0].role_id
    # A8: any current Human with Business read may observe execution status.
    case.access.directory = MemoryDirectory(case.state, Subject(uuid4(), SubjectKind.HUMAN), role)
    status, body = request(application, path(turn))
    assert status == 200 and body["turn_id"] == str(turn.id)
    case.access.directory = MemoryDirectory(case.state, Subject(uuid4(), SubjectKind.SERVICE), role)
    assert request(application, path(turn))[0] == 403
    case.access.directory = MemoryDirectory(case.state, case.actor, role)
    case.security.revoke_all()
    assert request(application, path(turn))[0] == 403


def test_execution_route_does_not_recognize_other_suffixes() -> None:
    case, turn = fixture()
    assert request(app(case), path(turn) + "/export")[0] == 403


@pytest.mark.parametrize("field", ["turn_id", "context_hash"])
def test_job_correlation_mismatch_cannot_look_like_pending(field: str) -> None:
    case, turn = fixture(None)
    job = turn.job.model_copy(update={field: uuid4() if field == "turn_id" else "c" * 64})
    case.state.data["turns"][turn.id] = turn.model_copy(update={"job": job})
    assert request(app(case), path(turn))[0] == 409


def test_completed_questions_require_matching_retained_output_receipt() -> None:
    case, turn = fixture("passed")
    response = Questions(questions=("Who reviews the fictitious request?",))
    result = ProviderAnalystResult(
        job_id=turn.job.id,
        turn_id=turn.id,
        context_hash=turn.job.context_hash,
        response=response,
        receipt=ProviderAnalystReceipt(claim_id=turn.job.id, evidence_kind="synthetic_transport"),
        output_canonical=json.dumps(
            {"output": response.model_dump(mode="json")},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ),
    )
    completion = case.state.data["completions"][turn.job.id].model_copy(
        update={
            "output_hash": sha256(result.output_canonical.encode()).hexdigest(),
        }
    )
    case.state.data["completions"][turn.job.id] = completion
    service = ProviderAnalystService(case.analyst.service, case.ledger)
    service.complete(
        case.state.data["conversations"][turn.conversation_id], turn.id, result, uuid4()
    )
    application = app(case)
    status, body = request(application, path(turn))
    assert status == 200 and body["execution_state"] == "completed"
    assert body["turn_revision"] == 3
    case.state.data["completions"][turn.job.id] = completion.model_copy(
        update={"output_hash": "c" * 64}
    )
    assert request(application, path(turn))[0] == 409
