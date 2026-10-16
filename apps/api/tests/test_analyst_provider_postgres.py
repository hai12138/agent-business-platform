"""Actual isolated PG; Provider execution uses only injected synthetic transport."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any, Literal
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_analyst_lifecycle import analyst_lifecycle_database as analyst_lifecycle_database
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_credentials_postgres import integrated as integrated
from test_model_governance_http import scenario as scenario
from test_provider_execution_postgres import Ledger, SyntheticExecution
from test_provider_execution_postgres import ledger as ledger
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystMessageRequest,
    AnalystStart,
    ProviderAnalystTurn,
)
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.persistence.analyst_feedback_migrations import (
    AnalystFeedbackMigrationRunner,
)
from agent_platform_api.persistence.analyst_provider_migrations import (
    AnalystProviderMigrationRunner,
)
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.provider_execution.domain import ProviderAdmission
from agent_platform_api.provider_execution.service import ProviderExecutionService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


class AnalystSynthetic(SyntheticExecution):
    evidence_kind: Literal["real_provider", "synthetic_transport"] = "synthetic_transport"


@dataclass
class Case:
    ledger: Ledger
    app: AnalystApplication
    service: ProviderAnalystService
    worker: ProviderAnalystWorker
    transport: SyntheticExecution
    conversation: UUID
    turn: UUID
    admission: ProviderAdmission


@pytest.fixture
def provider_case(analyst_lifecycle_database: str, ledger: Ledger) -> Iterator[Case]:
    dsn = analyst_lifecycle_database
    assert dsn == ledger.source.source.dsn
    runner = AnalystProviderMigrationRunner(dsn)
    runner.up()
    try:
        secured = ledger.source.source.secured
        grant_modeling(secured)
        role = next(r for r in secured.roles.list_roles() if r.code == "analyst-modeler")
        rules = tuple(p for p in secured.store.policy_snapshot().policies if p.role_id == role.id)
        secured.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            role.id,
            tuple(replace(p, id=uuid4()) for p in rules)
            + tuple(replace(p, id=uuid4(), environment="TEST") for p in rules),
            expected_version=secured.store.policy_state()[0],
            actor_id=secured.admin_id,
        )
        modeling = ModelingService(PostgresBusinessRepository(dsn))
        repository = PostgresAnalystRepository(dsn)
        app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
        with secured.access.authenticated("reader-token"):
            conversation = app.start(
                AnalystStart(
                    name="Synthetic",
                    goal="Clarify synthetic facts",
                    channel="web",
                    idempotency_key="provider-start",
                )
            )
            turn = app.send(
                conversation.id,
                AnalystMessageRequest(
                    expected_conversation_revision=1,
                    expected_business_revision=1,
                    idempotency_key="provider-message",
                    text="Which synthetic fact is missing?",
                ),
            )
        service = ProviderAnalystService(app.service, ledger.repository)
        context = service.context(conversation, turn.id)
        identity = uuid4()
        old = ledger.admission
        evidence = old.configuration.evidence.model_copy(
            update={"approval": ResourceReference(resource_id=identity, version="1")}
        )
        config = old.configuration.model_copy(
            update={
                "evidence": evidence,
                "budget_reference": ResourceReference(resource_id=uuid4(), version="1"),
                "max_input_bytes": 16384,
            }
        )
        admission = ProviderAdmission.model_validate(
            old.model_dump()
            | {
                "id": identity,
                "business_id": conversation.business_id,
                "business_revision": 1,
                "approved_context_hash": snapshot_hash(context.model_dump(mode="json")),
                "configuration": config,
            }
        )
        egress = PostgresEgressRepository(dsn)
        egress.save(
            EgressPolicy(
                id=uuid4(),
                revision=1,
                scope="business",
                business_id=conversation.business_id,
                environment="TEST",
                destinations=ledger.egress.destinations,
                classifications=("Public",),
            ),
            expected=None,
            actor_id=ledger.source.subject.id,
            trace_id=uuid4(),
        )
        ledger.repository.admit(admission)
        transport = AnalystSynthetic()
        execution = ProviderExecutionService(
            ledger.repository,
            ledger.source.service,
            secured.access,
            ledger.source.source.service.repository,
            egress,
            admitted_ids=frozenset({identity}),
            transport=transport,
        )
        worker = ProviderAnalystWorker(
            service, secured.access, execution, admissions={turn.id: identity}
        )
        worker.environment = "TEST"
        yield Case(ledger, app, service, worker, transport, conversation.id, turn.id, admission)
    finally:
        # Dispose only new 0063 objects in this already validated disposable fixture.
        # Operational down separately refuses retained Provider history.
        with psycopg.connect(dsn) as connection:
            connection.execute(
                "DROP TRIGGER analyst_provider_complete ON platform_business.analyst_turns"
            )
            connection.execute(
                "DROP TRIGGER analyst_provider_turn_source ON platform_business.analyst_turns"
            )
            connection.execute(
                "DROP TRIGGER analyst_binding_source ON platform_provider_execution.claim"
            )
            connection.execute("DROP FUNCTION platform_business.analyst_provider_atomic_guard()")
            connection.execute("DROP FUNCTION platform_business.analyst_provider_turn_guard()")
            connection.execute("DROP FUNCTION platform_provider_execution.analyst_binding_guard()")
            connection.execute("DROP INDEX platform_business.analyst_provider_job_unique")
            connection.execute(
                "ALTER TABLE platform_business.analyst_turns "
                "DROP COLUMN provider_receipt_claim_id, "
                "DROP COLUMN provider_admission_id"
            )


def test_provider_question_is_receipt_bound_and_does_not_change_business(
    provider_case: Case,
) -> None:
    v = provider_case
    assert v.admission.business_id is not None
    before = v.service.modeling.get(v.admission.business_id)
    result = v.worker.run(v.conversation, v.turn)
    assert isinstance(result, ProviderAnalystTurn) and result.status == "questions"
    assert result.evidence_kind == "synthetic_transport" and result.provider_result is not None
    receipt = v.ledger.repository.completion(result.job.id)
    assert receipt is not None and receipt.status == "passed"
    assert result.provider_result.receipt.claim_id == receipt.claim_id
    from test_access_http import access_request, bearer

    secured = v.ledger.source.source.secured
    secured.app.state.analyst_application = v.app
    status, response = access_request(
        secured.app,
        "GET",
        f"/v1/analyst-conversations/{v.conversation}/turns/{v.turn}",
        None,
        bearer("reader-token"),
    )
    assert status == 200 and ProviderAnalystTurn.model_validate(response) == result
    assert v.service.modeling.get(v.admission.business_id) == before
    assert v.worker.run_once() == () and v.transport.sent == 1
    with pytest.raises(psycopg.errors.CheckViolation, match="retained provider Analyst history"):
        AnalystProviderMigrationRunner(v.ledger.source.source.dsn).down()


@pytest.mark.parametrize("operation", ["cancel", "admission", "authority", "rotation"])
def test_after_send_current_loss_retains_actual_receipt_without_applying_result(
    provider_case: Case, operation: str
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from datetime import UTC, datetime

    from test_model_credentials_postgres import provision

    from agent_platform_api.analyst.domain import AnalystCancellationRequest
    from agent_platform_api.authorization.errors import AccessDeniedError
    from agent_platform_api.provider_execution.domain import ProviderResultRejected

    v = provider_case
    secured = v.ledger.source.source.secured
    assert v.admission.business_id is not None
    assert v.admission.business_id is not None
    before = v.service.modeling.get(v.admission.business_id)
    v.transport.after_send = True
    v.transport.release.clear()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(v.worker.run, v.conversation, v.turn)
        try:
            assert v.transport.entered.wait(5)
            assert v.transport.sent == 1
            if operation == "cancel":
                with secured.access.authenticated("reader-token"):
                    v.app.cancel(
                        v.conversation,
                        v.turn,
                        AnalystCancellationRequest(
                            expected_conversation_revision=1, expected_turn_revision=2
                        ),
                    )
            elif operation == "admission":
                v.ledger.repository.revoke(v.admission, uuid4(), datetime.now(UTC))
            elif operation == "authority":
                v.ledger.source.source.grant(())
            else:
                c = v.ledger.source
                c.service.provision(
                    c.model.id, provision(c, v.admission.registry_revision), c.subject, uuid4()
                )
        finally:
            v.transport.release.set()
        with pytest.raises((ProviderResultRejected, AccessDeniedError)):
            future.result(timeout=10)
    retained = v.service.repository.turn(v.conversation, v.turn)
    assert isinstance(retained, ProviderAnalystTurn)
    assert retained.status == ("cancelled" if operation == "cancel" else "generating")
    assert retained.provider_result is None and retained.result_hash is None
    assert retained.evidence_kind is None and retained.proposal_id is None
    receipt = v.ledger.repository.completion(retained.job.id)
    assert receipt is not None and receipt.status == "passed"
    assert v.service.modeling.get(v.admission.business_id) == before
    assert len(v.service.repository.messages(v.conversation)) == 1
    assert v.worker.run_once() == () and v.transport.sent == 1


def test_unknown_result_is_accounted_and_never_automatically_retried(provider_case: Case) -> None:
    from agent_platform_api.analyst.domain import AnalystCancellationRequest, AnalystError
    from agent_platform_api.provider_execution.domain import ProviderResultRejected

    v = provider_case
    v.transport.fail = True
    with pytest.raises(ProviderResultRejected, match="provider_call_unknown"):
        v.worker.run(v.conversation, v.turn)
    retained = v.service.repository.turn(v.conversation, v.turn)
    assert isinstance(retained, ProviderAnalystTurn) and retained.status == "generating"
    receipt = v.ledger.repository.completion(retained.job.id)
    assert receipt is not None and receipt.status == "unknown" and receipt.evidence_kind is None
    assert v.ledger.repository.usage(v.admission.id) == (1, 5)
    assert v.worker.run_once() == ()
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        v.worker.run(v.conversation, v.turn)
    assert v.transport.sent == 1 and len(v.service.repository.messages(v.conversation)) == 1
    secured = v.ledger.source.source.secured
    with secured.access.authenticated("reader-token"):
        message = AnalystMessageRequest(
            expected_conversation_revision=1,
            expected_business_revision=1,
            idempotency_key="explicit-next-turn",
            text="Synthetic new facts after retaining the unknown record",
        )
        with pytest.raises(AnalystError, match="analyst_turn_in_progress"):
            v.app.send(v.conversation, message)
        ended = v.app.cancel(
            v.conversation,
            v.turn,
            AnalystCancellationRequest(
                expected_conversation_revision=1,
                expected_turn_revision=retained.revision,
            ),
        )
        assert ended.status == "cancelled"
        assert v.app.get_turn(v.conversation, v.turn) == ended
        next_turn = v.app.send(v.conversation, message)
        assert next_turn.id != retained.id and next_turn.status == "accepted"
    assert v.ledger.repository.completion(retained.job.id) == receipt
    assert v.transport.sent == 1 and v.worker.run_once() == ()


class _Rollback(Exception):
    pass


def test_two_concurrent_new_messages_create_only_one_open_turn(provider_case: Case) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from agent_platform_api.analyst.domain import AnalystCancellationRequest, AnalystError

    v = provider_case
    access = v.ledger.source.source.secured.access
    with access.authenticated("reader-token"):
        v.app.cancel(
            v.conversation,
            v.turn,
            AnalystCancellationRequest(expected_conversation_revision=1, expected_turn_revision=1),
        )
    barrier = Barrier(2)

    def send(index: int) -> tuple[str, UUID | None]:
        barrier.wait(timeout=5)
        with access.authenticated("reader-token"):
            try:
                turn = v.app.send(
                    v.conversation,
                    AnalystMessageRequest(
                        expected_conversation_revision=1,
                        expected_business_revision=1,
                        idempotency_key=f"parallel-new-{index}",
                        text=f"Synthetic next facts {index}",
                    ),
                )
                return turn.status, turn.id
            except AnalystError as error:
                return str(error), None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(send, (1, 2)))
    assert sorted(status for status, _ in results) == ["accepted", "analyst_turn_in_progress"]
    assert len(v.service.repository.messages(v.conversation)) == 2
    assert v.transport.sent == 0


def prepared_payload(v: Case) -> dict[str, Any]:
    from agent_platform_api.events.context import event_context

    payload: dict[str, Any] = {}
    with pytest.raises(_Rollback), v.service.repository.transaction():
        conversation = v.service.repository.get(v.conversation)
        with event_context(actor_id=conversation.owner_id, actor_kind="human", trace_id=uuid4()):
            v.service.prepare(conversation, v.turn, v.admission.id, uuid4())
            payload = v.service.repository.turn(v.conversation, v.turn).model_dump(mode="json")
        raise _Rollback()
    return payload


@pytest.mark.parametrize(
    "fault", ["missing_job", "null_job", "admission", "owner", "context", "history", "canonical"]
)
def test_direct_sql_cannot_forge_provider_preparation(provider_case: Case, fault: str) -> None:
    from psycopg.types.json import Jsonb

    v = provider_case
    payload = prepared_payload(v)
    if fault == "missing_job":
        del payload["job"]["id"]
    elif fault == "null_job":
        payload["job"]["id"] = None
    elif fault == "admission":
        payload["job"]["provider_admission_id"] = str(v.ledger.admission.id)
    elif fault == "owner":
        payload["owner_id"] = str(uuid4())
    elif fault == "context":
        payload["job"]["context"]["message"]["text"] = "forged"
    elif fault == "history":
        payload["job"]["context"]["conversation_history"] = []
    else:
        payload["job"]["context_canonical"] = "{}"
    with (
        pytest.raises(psycopg.errors.CheckViolation),
        psycopg.connect(v.ledger.source.source.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_business.analyst_turns SET revision=2,status='generating',"
            "payload=%s WHERE id=%s",
            (Jsonb(payload), v.turn),
        )
    assert v.service.repository.turn(v.conversation, v.turn).status == "accepted"
    assert v.transport.sent == 0


def test_preparation_requires_its_own_retained_revision_and_outbox(provider_case: Case) -> None:
    from psycopg.types.json import Jsonb

    v = provider_case
    payload = prepared_payload(v)
    with (
        pytest.raises(psycopg.errors.ForeignKeyViolation, match="analyst_current_revision_fk"),
        psycopg.connect(v.ledger.source.source.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_business.analyst_turns SET revision=2,status='generating',"
            "payload=%s WHERE id=%s",
            (Jsonb(payload), v.turn),
        )
    assert v.service.repository.turn(v.conversation, v.turn).status == "accepted"


def test_interview_creates_only_pending_proposal(
    provider_case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent_platform_api.analyst.domain import StructuredInterview
    from agent_platform_api.business.domain import Metadata
    from agent_platform_api.business.proposals import Interview, SetMetadata
    from agent_platform_api.provider_http import ProviderUsageResult

    v = provider_case
    assert v.admission.business_id is not None
    assert v.admission.business_id is not None
    before = v.service.modeling.get(v.admission.business_id)
    response = StructuredInterview(
        interview=Interview(
            statement="Synthetic metadata proposal",
            operations=(
                SetMetadata(
                    value=Metadata(name="Reviewed proposal", purpose="Synthetic proposal goal")
                ),
            ),
        )
    )
    original = v.transport.run

    def run(*args: object, **kwargs: object) -> ProviderUsageResult:
        original(*args, **kwargs)
        return ProviderUsageResult(response.model_dump(mode="json"), 1, 2, 3)

    monkeypatch.setattr(v.transport, "run", run)
    result = v.worker.run(v.conversation, v.turn)
    assert isinstance(result, ProviderAnalystTurn) and result.status == "proposal"
    proposals = v.service.modeling.proposals(v.admission.business_id)
    assert len(proposals) == 1 and proposals[0].status == "pending"
    assert proposals[0].id == result.proposal_id
    assert v.service.modeling.get(v.admission.business_id) == before


def test_synthetic_provider_business_requires_confirmation_and_reloads_one_revision(
    provider_case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_analyst_resources import RoleWorkflowModel

    from agent_platform_api.analyst.domain import AnalystConfirmationRequest, StructuredInterview
    from agent_platform_api.business.domain import ResourceKind
    from agent_platform_api.business.errors import ModelingError, RevisionConflict
    from agent_platform_api.business.proposals import DetectNeed, Interview, ResourceNeed
    from agent_platform_api.provider_http import ProviderUsageResult

    v = provider_case
    assert v.admission.business_id is not None
    business_id = v.admission.business_id
    secured = v.ledger.source.source.secured
    before = v.service.modeling.get(business_id)
    context = v.service.context(v.service.repository.get(v.conversation), v.turn)
    workflow = RoleWorkflowModel(secured.admin_id, "Unprovided reviewer").analyze(context)
    response = StructuredInterview(
        interview=Interview(
            statement="Synthetic workflow proposal with unresolved resources",
            operations=workflow.interview.operations
            + (
                DetectNeed(
                    value=ResourceNeed(
                        kind=ResourceKind.CAPABILITY,
                        description="Unprovided lookup capability",
                    )
                ),
            ),
        )
    )
    original = v.transport.run

    def run(*args: object, **kwargs: object) -> ProviderUsageResult:
        original(*args, **kwargs)
        return ProviderUsageResult(response.model_dump(mode="json"), 1, 2, 3)

    monkeypatch.setattr(v.transport, "run", run)
    completed = v.worker.run(v.conversation, v.turn)
    assert isinstance(completed, ProviderAnalystTurn) and completed.status == "proposal"
    assert completed.evidence_kind == "synthetic_transport"
    assert v.service.modeling.get(business_id) == before

    with secured.access.authenticated("reader-token"):
        proposal = v.app.get_proposal(v.conversation, v.turn)
        assert proposal.status == "pending" and proposal.base_revision == before.revision
        assert {item.section for item in proposal.diff} >= {
            "fields",
            "workflow",
            "statuses",
            "runtime_definition",
            "requirements",
        }
        assert v.app.readiness(v.conversation).test_ready is False
        request = AnalystConfirmationRequest(
            proposal_id=proposal.id,
            expected_conversation_revision=1,
            expected_business_revision=before.revision,
            idempotency_key="synthetic-business-confirm",
        )
        with pytest.raises(RevisionConflict, match="draft_revision_conflict"):
            v.app.confirm(
                v.conversation,
                v.turn,
                request.model_copy(
                    update={
                        "expected_business_revision": before.revision + 1,
                        "idempotency_key": "stale-business-confirm",
                    }
                ),
            )
        assert v.service.modeling.get(business_id) == before
        confirmation = v.app.confirm(v.conversation, v.turn, request)
        assert confirmation.actor_id == secured.reader_id
        assert confirmation.business_revision == before.revision + 1
        assert v.app.confirm(v.conversation, v.turn, request) == confirmation
        with pytest.raises(ModelingError, match="proposal_closed"):
            v.app.confirm(
                v.conversation,
                v.turn,
                request.model_copy(update={"idempotency_key": "second-business-confirm"}),
            )

        # A new repository instance represents detail/refresh reads, not a cached proposal.
        reloaded_modeling = ModelingService(PostgresBusinessRepository(v.ledger.source.source.dsn))
        reloaded = AnalystApplication(
            ModelingApplication(secured.access, reloaded_modeling),
            PostgresAnalystRepository(v.ledger.source.source.dsn),
        )
        saved = reloaded_modeling.get(business_id)
        history = reloaded_modeling.history(business_id)
        assert saved.revision == 2
        assert saved.blueprint.workflow == proposal.proposed.workflow
        assert saved.blueprint.fields == proposal.proposed.fields
        assert saved.blueprint.statuses == proposal.proposed.statuses
        assert saved.blueprint.runtime_definition == proposal.proposed.runtime_definition
        assert all(item.confirmed for item in saved.blueprint.requirements)
        assert {revision.number for revision in history} == {1, 2}
        persisted_revision = next(revision for revision in history if revision.number == 2)
        assert persisted_revision.blueprint == saved.blueprint
        assert reloaded.get_proposal(v.conversation, v.turn).status == "confirmed"
        assert reloaded.get_turn(v.conversation, v.turn).proposal_id == proposal.id
        needs = {(item.kind, item.description) for item in saved.blueprint.requirements}
        assert (ResourceKind.ROLE, "Unprovided reviewer") in needs
        assert (ResourceKind.CAPABILITY, "Unprovided lookup capability") in needs
        assert saved.blueprint.bindings == ()
        readiness = reloaded.readiness(v.conversation)
        missing = {fact.detail for fact in readiness.facts if fact.state == "MissingDependency"}
        assert {"Unprovided reviewer", "Unprovided lookup capability"} <= missing
        assert not readiness.test_ready and not readiness.production_ready
    assert v.transport.sent == 1 and v.worker.run_once() == ()


def completed_payload(v: Case) -> dict[str, Any]:
    import json

    from agent_platform_api.analyst.domain import (
        ProviderAnalystReceipt,
        ProviderAnalystResult,
        Questions,
    )
    from agent_platform_api.events.context import event_context

    conversation = v.service.repository.get(v.conversation)
    trace = uuid4()
    with (
        v.worker.access_repository.transaction(),
        event_context(actor_id=conversation.owner_id, actor_kind="human", trace_id=trace),
    ):
        job = v.service.prepare(conversation, v.turn, v.admission.id, trace)
    outcome = v.worker.provider.execute(
        v.admission.id,
        "analyst_job",
        job.id,
        job.context.model_dump(mode="json"),
        subject=v.ledger.source.subject,
        trace=trace,
        business_id=conversation.business_id,
    )
    result = ProviderAnalystResult(
        job_id=job.id,
        turn_id=v.turn,
        context_hash=job.context_hash,
        response=Questions.model_validate(outcome.output),
        receipt=ProviderAnalystReceipt(claim_id=job.id, evidence_kind="synthetic_transport"),
        output_canonical=json.dumps(
            {"output": outcome.output}, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ),
    )
    payload: dict[str, Any] = {}
    with (
        pytest.raises(_Rollback),
        v.service.repository.transaction(),
        event_context(actor_id=conversation.owner_id, actor_kind="human", trace_id=trace),
    ):
        payload = v.service.complete(conversation, v.turn, result, trace).model_dump(mode="json")
        raise _Rollback()
    return payload


@pytest.mark.parametrize("fault", ["claim", "kind", "output", "result_hash", "missing_receipt"])
def test_direct_sql_cannot_forge_completed_provider_evidence(
    provider_case: Case, fault: str
) -> None:
    import json

    from psycopg.types.json import Jsonb

    v = provider_case
    payload = completed_payload(v)
    if fault == "claim":
        payload["provider_result"]["receipt"]["claim_id"] = str(uuid4())
    elif fault == "kind":
        payload["evidence_kind"] = "real_provider"
        payload["provider_result"]["receipt"]["evidence_kind"] = "real_provider"
    elif fault == "output":
        payload["questions"] = ["Forged output?"]
        payload["provider_result"]["response"]["questions"] = payload["questions"]
        payload["provider_result"]["output_canonical"] = json.dumps(
            {"output": payload["provider_result"]["response"]},
            sort_keys=True,
            separators=(",", ":"),
        )
    elif fault == "missing_receipt":
        payload["provider_result"] = None
    payload["provider_result_canonical"] = json.dumps(
        payload["provider_result"], sort_keys=True, separators=(",", ":")
    )
    payload["result_hash"] = (
        snapshot_hash(payload["provider_result"] or {}) if fault != "result_hash" else "0" * 64
    )
    with (
        pytest.raises(psycopg.errors.CheckViolation),
        psycopg.connect(v.ledger.source.source.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_business.analyst_turns SET revision=3,status='questions',"
            "payload=%s WHERE id=%s",
            (Jsonb(payload), v.turn),
        )
    assert v.service.repository.turn(v.conversation, v.turn).status == "generating"
    assert len(v.service.repository.messages(v.conversation)) == 1


@pytest.mark.parametrize("missing", ["outbox", "assistant"])
def test_completion_requires_matching_outbox_and_assistant(
    provider_case: Case, missing: str
) -> None:
    from psycopg.types.json import Jsonb

    v = provider_case
    payload = completed_payload(v)
    with (
        pytest.raises(psycopg.errors.CheckViolation),
        psycopg.connect(v.ledger.source.source.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_business.analyst_turns SET revision=3,status='questions',"
            "payload=%s WHERE id=%s",
            (Jsonb(payload), v.turn),
        )
        connection.execute(
            "INSERT INTO platform_business.analyst_turn_revisions(turn_id,revision,payload) "
            "VALUES(%s,3,%s)",
            (v.turn, Jsonb(payload)),
        )
        if missing == "assistant":
            connection.execute(
                "INSERT INTO platform_business.analyst_outbox"
                "(id,conversation_id,owner_id,turn_id,revision,operation,trace_id) "
                "VALUES(%s,%s,%s,%s,3,'analyst.questions',%s)",
                (uuid4(), v.conversation, v.admission.owner_id, v.turn, UUID(payload["trace_id"])),
            )
    assert v.service.repository.turn(v.conversation, v.turn).status == "generating"


def test_multiple_turn_revisions_in_one_transaction_retain_each_source(provider_case: Case) -> None:
    from agent_platform_api.events.context import event_context

    v = provider_case
    conversation = v.service.repository.get(v.conversation)
    trace = uuid4()
    with (
        v.worker.access_repository.transaction(),
        event_context(actor_id=conversation.owner_id, actor_kind="human", trace_id=trace),
    ):
        job = v.service.prepare(conversation, v.turn, v.admission.id, trace)
        failed = v.service.fail(conversation, v.turn, job, trace)
    assert failed.status == "failed" and failed.revision == 3
    assert [event.operation for event in v.service.repository.events(v.conversation)] == [
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
        "analyst.failed",
    ]
    assert v.transport.sent == 0


def test_additive_migration_can_rollback_only_before_provider_history(provider_case: Case) -> None:
    v = provider_case
    runner = AnalystProviderMigrationRunner(v.ledger.source.source.dsn)
    before = v.service.repository.turn(v.conversation, v.turn).model_dump(mode="json")
    runner.down()
    runner.up()
    assert v.service.repository.turn(v.conversation, v.turn).model_dump(mode="json") == before
    assert isinstance(v.worker.run(v.conversation, v.turn), ProviderAnalystTurn)
    with pytest.raises(psycopg.errors.CheckViolation, match="retained provider Analyst history"):
        runner.down()


def test_unadmitted_older_turn_does_not_starve_bounded_pending_lookup(provider_case: Case) -> None:
    v = provider_case
    secured = v.ledger.source.source.secured
    with secured.access.authenticated("reader-token"):
        conversation = v.app.start(
            AnalystStart(
                name="Later synthetic",
                goal="Bounded lookup",
                channel="web",
                idempotency_key="later-start",
            )
        )
        turn = v.app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="later-message",
                text="Later synthetic question",
            ),
        )
    assert v.service.repository.pending(1)[0].id == v.turn
    assert v.service.repository.pending_provider((turn.id,), 1) == (turn,)
    assert v.service.repository.pending_provider((), 1) == ()
    assert v.transport.sent == 0


def test_two_workers_cannot_send_the_same_turn_twice(provider_case: Case) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from agent_platform_api.analyst.domain import AnalystError

    v = provider_case
    v.transport.after_send = True
    v.transport.release.clear()
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(v.worker.run, v.conversation, v.turn)
        try:
            assert v.transport.entered.wait(5)
            with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
                v.worker.run(v.conversation, v.turn)
        finally:
            v.transport.release.set()
        assert first.result(timeout=10).status == "questions"
    assert v.transport.sent == 1 and v.ledger.repository.usage(v.admission.id) == (1, 5)


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
@pytest.mark.parametrize("operation", ["admission", "authority", "rotation"])
@pytest.mark.parametrize("at_eof", [False, True])
def test_http_read_current_loss_is_not_model_failure(
    provider_case: Case, operation: str, at_eof: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run the actual admitted HTTP adapter; only DNS/TLS sockets are offline doubles."""
    import json
    from datetime import UTC, datetime

    from test_deepseek_protocol import response
    from test_model_credentials_postgres import provision
    from test_provider_http import OfflineConnection, OfflineResponse, OfflineWire

    from agent_platform_api.provider_execution import transport as transport_module
    from agent_platform_api.provider_execution.domain import ProviderResultRejected

    v = provider_case
    wire = OfflineWire()
    body = response()
    body["choices"][0]["message"]["content"] = json.dumps(
        {"kind": "questions", "questions": ["Synthetic?"]}
    )
    raw = json.dumps(body).encode()
    changed = False

    class RevokingResponse(OfflineResponse):
        def read1(self, size: int) -> bytes:
            nonlocal changed
            chunk, self.body = self.body[:size], self.body[size:]
            if not changed and (not at_eof or not chunk):
                changed = True
                if operation == "admission":
                    v.ledger.repository.revoke(v.admission, uuid4(), datetime.now(UTC))
                elif operation == "authority":
                    v.ledger.source.source.grant(())
                else:
                    c = v.ledger.source
                    c.service.provision(
                        c.model.id, provision(c, v.admission.registry_revision), c.subject, uuid4()
                    )
            return chunk

    monkeypatch.setattr(
        transport_module,
        "resolve_destination",
        lambda admission, deadline: ("api.deepseek.com", 443, "1.1.1.1"),
    )
    monkeypatch.setattr(
        transport_module, "PinnedHTTPSConnection", lambda *args: OfflineConnection(wire)
    )
    monkeypatch.setattr(OfflineConnection, "getresponse", lambda self: RevokingResponse(wire, raw))
    v.worker.provider.transport = transport_module.AdmittedHTTPStransport()
    with pytest.raises(ProviderResultRejected, match="provider_current_state_rejected"):
        v.worker.run(v.conversation, v.turn)
    retained = v.service.repository.turn(v.conversation, v.turn)
    assert isinstance(retained, ProviderAnalystTurn)
    assert retained.status == "generating" and retained.provider_result is None
    assert retained.evidence_kind is None and retained.proposal_id is None
    receipt = v.ledger.repository.completion(retained.job.id)
    assert receipt is not None and receipt.status == "unknown" and receipt.evidence_kind is None
    assert v.ledger.repository.usage(v.admission.id) == (1, 5)
    assert changed and len(wire.requests) == wire.closed == 1
    assert len(v.service.repository.messages(v.conversation)) == 1
    assert v.worker.run_once() == ()
    assert len(wire.requests) == 1


def reject_content(v: Case, monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_platform_api.analyst.domain import AnalystContentRejection
    from agent_platform_api.business.problems import ModelingProblem
    from agent_platform_api.provider_http import ProviderUsageResult

    rejection = AnalystContentRejection(
        code="schema",
        problems=(
            ModelingProblem(
                path="interview.operations[0].assignment",
                type="value_error",
                message="Synthetic platform rule",
            ),
        ),
    )
    original = v.transport.run

    def run(*args: object, **kwargs: object) -> ProviderUsageResult:
        original(*args, **kwargs)
        return ProviderUsageResult(rejection.model_dump(mode="json"), 1, 2, 3)

    monkeypatch.setattr(v.transport, "run", run)


def test_without_0074_failure_feedback_cannot_persist_and_turn_stays_generating(
    provider_case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    v = provider_case
    reject_content(v, monkeypatch)
    with pytest.raises(psycopg.errors.CheckViolation, match="invalid Analyst failure transition"):
        v.worker.run(v.conversation, v.turn)
    retained = v.service.repository.turn(v.conversation, v.turn)
    assert isinstance(retained, ProviderAnalystTurn) and retained.status == "generating"
    receipt = v.ledger.repository.completion(retained.job.id)
    assert receipt is not None and receipt.status == "passed"
    assert len(v.service.repository.messages(v.conversation)) == 1


def test_rejected_content_fails_turn_with_feedback_the_next_turn_reads(
    provider_case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    v = provider_case
    feedback = AnalystFeedbackMigrationRunner(v.ledger.source.source.dsn)
    feedback.up()
    reject_content(v, monkeypatch)
    failed = v.worker.run(v.conversation, v.turn)
    assert isinstance(failed, ProviderAnalystTurn) and failed.status == "failed"
    assert failed.failure is not None and failed.failure.code == "analyst_output_schema"
    assert failed.provider_result is None and failed.proposal_id is None
    receipt = v.ledger.repository.completion(failed.job.id)
    assert receipt is not None and receipt.status == "passed"
    messages = v.service.repository.messages(v.conversation)
    assert [m.role for m in messages] == ["user", "assistant"]
    assert messages[-1].turn_id == v.turn
    assert "interview.operations[0].assignment" in messages[-1].text
    assert v.transport.sent == 1 and v.worker.run_once() == ()
    secured = v.ledger.source.source.secured
    with secured.access.authenticated("reader-token"):
        next_turn = v.app.send(
            v.conversation,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="after-feedback",
                text="Please correct the listed problems and regenerate",
            ),
        )
    assert next_turn.status == "accepted"
    history = v.service.context(v.service.repository.get(v.conversation), next_turn.id)
    assert messages[-1] in history.conversation_history
    with pytest.raises(psycopg.errors.CheckViolation, match="retained Analyst failure feedback"):
        feedback.down()


def test_0074_still_refuses_assistant_text_on_a_failed_turn_without_failure(
    provider_case: Case,
) -> None:
    from psycopg.types.json import Jsonb

    from agent_platform_api.analyst.domain import AnalystMessage
    from agent_platform_api.events.context import event_context

    v = provider_case
    feedback = AnalystFeedbackMigrationRunner(v.ledger.source.source.dsn)
    feedback.up()
    conversation = v.service.repository.get(v.conversation)
    trace = uuid4()
    with (
        v.worker.access_repository.transaction(),
        event_context(actor_id=conversation.owner_id, actor_kind="human", trace_id=trace),
    ):
        job = v.service.prepare(conversation, v.turn, v.admission.id, trace)
        failed = v.service.fail(conversation, v.turn, job, trace)
    assert failed.status == "failed" and failed.failure is None
    forged = AnalystMessage(
        id=uuid4(),
        conversation_id=v.conversation,
        turn_id=v.turn,
        owner_id=conversation.owner_id,
        role="assistant",
        text="Forged feedback",
        created_at=failed.updated_at,
    )
    with (
        pytest.raises(psycopg.errors.CheckViolation, match="Analyst message source mismatch"),
        psycopg.connect(v.ledger.source.source.dsn) as connection,
    ):
        connection.execute(
            "INSERT INTO platform_business.analyst_messages "
            "(id,conversation_id,turn_id,owner_id,role,payload) VALUES (%s,%s,%s,%s,%s,%s)",
            (
                forged.id,
                forged.conversation_id,
                forged.turn_id,
                forged.owner_id,
                forged.role,
                Jsonb(forged.model_dump(mode="json")),
            ),
        )
    assert len(v.service.repository.messages(v.conversation)) == 1
    feedback.down()


@pytest.mark.parametrize("forgery", ["text_failure", "changed_field", "after_failure"])
def test_0074_failure_object_is_the_only_new_field_on_one_failure_transition(
    provider_case: Case, forgery: str
) -> None:
    from psycopg.types.json import Jsonb

    from agent_platform_api.analyst.domain import AnalystTurnFailure
    from agent_platform_api.events.context import event_context

    v = provider_case
    feedback = AnalystFeedbackMigrationRunner(v.ledger.source.source.dsn)
    feedback.up()
    conversation = v.service.repository.get(v.conversation)
    trace = uuid4()
    with (
        v.worker.access_repository.transaction(),
        event_context(actor_id=conversation.owner_id, actor_kind="human", trace_id=trace),
    ):
        job = v.service.prepare(conversation, v.turn, v.admission.id, trace)
        if forgery == "after_failure":
            v.service.fail(conversation, v.turn, job, trace)
    current = v.service.repository.turn(v.conversation, v.turn)
    assert isinstance(current, ProviderAnalystTurn)
    failure = AnalystTurnFailure(code="analyst_output_schema", problems=()).model_dump(mode="json")
    payload = current.model_dump(mode="json") | {
        "status": "failed",
        "revision": current.revision + 1,
        "failure": "Synthetic text" if forgery == "text_failure" else failure,
    }
    if forgery == "changed_field":
        payload["proposal_id"] = str(uuid4())
    with (
        pytest.raises(psycopg.errors.CheckViolation, match="invalid Analyst failure transition"),
        psycopg.connect(v.ledger.source.source.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_business.analyst_turns SET revision=%s,status='failed',payload=%s "
            "WHERE id=%s",
            (current.revision + 1, Jsonb(payload), current.id),
        )
    assert v.service.repository.turn(v.conversation, v.turn) == current
    feedback.down()
