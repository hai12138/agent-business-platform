from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN, validated_test_dsn
from test_access_postgres import database as database
from test_analyst_lifecycle import analyst_lifecycle_database as analyst_lifecycle_database
from test_analyst_proposal import WorkflowModel
from test_analyst_security import AnalystScenario, revoke
from test_analyst_security import analyst as analyst
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystArchiveRequest,
    AnalystConfirmationRequest,
    AnalystError,
    AnalystGenerationContext,
    AnalystMessageRequest,
    AnalystStart,
    StructuredInterview,
)
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.authorization.domain import DataScope, PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.analyst_lifecycle_migrations import (
    AnalystLifecycleMigrationRunner,
)
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.connection import require_standalone_dispatch

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_owner_archives_conversation_without_erasing_confirmed_business_or_message_history(
    analyst_lifecycle_database: str, analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    app, conversation, turn = analyst.app, analyst.conversation, analyst.turn
    modeling, repository = analyst.modeling.service, analyst.repository
    with secured.access.authenticated("reader-token"):
        completed = app.complete_generation(conversation.id, turn.id, analyst.result)
        proposal = app.get_proposal(conversation.id, turn.id)
        app.confirm(
            conversation.id,
            turn.id,
            AnalystConfirmationRequest(
                proposal_id=proposal.id,
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="confirm-before-archive",
            ),
        )
        confirmed = app.get_proposal(conversation.id, turn.id)
        messages = app.messages(conversation.id)
        before_events = repository.events(conversation.id)
        unchanged = modeling.get(conversation.business_id)
        business_history = modeling.history(conversation.business_id)
        business_events = modeling.events(conversation.business_id)
        archived = app.archive(
            conversation.id, AnalystArchiveRequest(expected_conversation_revision=1)
        )
        assert archived.id == conversation.id and archived.status == "archived"
        assert archived.revision == 2 and archived.owner_id == secured.reader_id
        assert archived.request == conversation.request
        assert archived.request_hash == conversation.request_hash
        assert archived.business_id == conversation.business_id
        assert app.get(conversation.id) == archived
        assert repository.archive_record(conversation.id) == archived
        assert app.messages(conversation.id) == messages
        assert app.get_turn(conversation.id, turn.id) == completed
        assert app.get_proposal(conversation.id, turn.id) == confirmed
        assert confirmed.status == "confirmed"
        assert app.archive(
            conversation.id, AnalystArchiveRequest(expected_conversation_revision=2)
        ) == archived
        with pytest.raises(AnalystError, match="analyst_conversation_not_active"):
            app.send(
                conversation.id,
                AnalystMessageRequest(
                    expected_conversation_revision=2,
                    expected_business_revision=2,
                    idempotency_key="no-message-after-archive",
                    text="This archived conversation cannot start new generation.",
                ),
            )
        assert app.messages(conversation.id) == messages
    events = repository.events(conversation.id)
    assert events[:-1] == before_events
    assert events[-1].operation == "analyst.archived"
    assert events[-1].revision == 2 and events[-1].turn_id is None
    assert events[-1].owner_id == secured.reader_id and events[-1].trace_id == archived.trace_id
    assert modeling.get(conversation.business_id) == unchanged and unchanged.revision == 2
    assert modeling.history(conversation.business_id) == business_history
    assert modeling.events(conversation.business_id) == business_events
    assert modeling.proposals(conversation.business_id) == (confirmed,)
    assert modeling.versions(conversation.business_id) == ()


@pytest.mark.parametrize("denial", ["other_owner", "revoked_propose", "stale_revision"])
def test_archive_requires_current_owner_authority_and_exact_revision_without_losing_history(
    analyst_lifecycle_database: str,
    analyst: AnalystScenario,
    secured: SecuredHttp,
    denial: str,
) -> None:
    app, conversation = analyst.app, analyst.conversation
    modeling, repository = analyst.modeling.service, analyst.repository
    token = "reader-token"
    request = AnalystArchiveRequest(expected_conversation_revision=1)
    if denial == "other_owner":
        role = next(role for role in secured.roles.list_roles() if role.code == "analyst-modeler")
        secured.roles.assign_user(role.id, secured.admin_id)
        secured.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            role.id,
            tuple(
                replace(policy, id=uuid4(), scope=DataScope.ALL)
                for policy in secured.store.policy_snapshot().policies
                if policy.role_id == role.id
            ),
            expected_version=secured.store.policy_state()[0],
            actor_id=secured.admin_id,
        )
        token = "admin-token"
    elif denial == "revoked_propose":
        revoke(secured, "propose")
    else:
        with secured.access.authenticated("reader-token"):
            app.archive(conversation.id, request)
    before = repository.get(conversation.id)
    record = repository.archive_record(conversation.id)
    events = repository.events(conversation.id)
    messages = repository.messages(conversation.id)
    retained_turn = repository.turn(conversation.id, analyst.turn.id)
    unchanged = modeling.get(conversation.business_id)
    history = modeling.history(conversation.business_id)
    expected = AnalystError if denial == "stale_revision" else AccessDeniedError
    with secured.access.authenticated(token), pytest.raises(expected) as caught:
        app.archive(conversation.id, request)
    if denial == "stale_revision":
        assert str(caught.value) == "analyst_conversation_revision_conflict"
    assert repository.get(conversation.id) == before
    assert repository.archive_record(conversation.id) == record
    assert repository.messages(conversation.id) == messages
    assert repository.turn(conversation.id, analyst.turn.id) == retained_turn
    assert repository.events(conversation.id) == events
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == history
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


def test_archive_during_model_latency_preserves_claim_and_rejects_late_proposal(
    analyst_lifecycle_database: str, secured: SecuredHttp
) -> None:
    grant_modeling(secured)
    modeling = ModelingService(PostgresBusinessRepository(analyst_lifecycle_database))
    repository = PostgresAnalystRepository(analyst_lifecycle_database)
    app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Archived while discovering",
                goal="Do not accept a result after its conversation has been archived",
                channel="web",
                idempotency_key="inflight-archive-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="inflight-archive-message",
                text="Capture a reference, then let the selected person review it.",
            ),
        )
        messages = app.messages(conversation.id)
    unchanged = modeling.get(conversation.business_id)
    history = modeling.history(conversation.business_id)

    class ArchiveDuringModel:
        def analyze(self, context: AnalystGenerationContext) -> StructuredInterview:
            require_standalone_dispatch()
            claimed = repository.turn(conversation.id, turn.id)
            assert claimed.status == "generating" and claimed.job is not None
            assert claimed.job.context == context
            with secured.access.authenticated("reader-token"):
                archived = app.archive(
                    conversation.id, AnalystArchiveRequest(expected_conversation_revision=1)
                )
                assert archived.status == "archived"
            return WorkflowModel(secured.admin_id).analyze(context)

    worker = AnalystGenerationWorker(
        app.service,
        secured.store,
        secured.access.directory,
        secured.access.authorization,
        ArchiveDuringModel(),
        environment=secured.access.environment,
    )
    with pytest.raises(AnalystError, match="analyst_conversation_not_active"):
        worker.run(conversation.id, turn.id)
    with secured.access.authenticated("reader-token"):
        archived = app.get(conversation.id)
        retained = app.get_turn(conversation.id, turn.id)
        assert archived.status == "archived" and archived.revision == 2
        assert repository.archive_record(conversation.id) == archived
        assert retained.status == "generating" and retained.revision == 2
        assert retained.job is not None and retained.request == turn.request
        assert retained.result_hash is None and retained.proposal_id is None
        assert retained.questions == ()
        assert app.messages(conversation.id) == messages
    events = repository.events(conversation.id)
    assert [event.operation for event in events] == [
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
        "analyst.archived",
    ]
    with pytest.raises(AnalystError, match="analyst_conversation_not_active"):
        worker.run(conversation.id, turn.id)
    assert repository.turn(conversation.id, turn.id) == retained
    assert repository.events(conversation.id) == events
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == history
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


def test_archive_outbox_failure_preserves_active_head_and_explicit_retry_records_once(
    analyst_lifecycle_database: str, analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    app, conversation = analyst.app, analyst.conversation
    repository, modeling = analyst.repository, analyst.modeling.service
    before = repository.get(conversation.id)
    messages = repository.messages(conversation.id)
    turn = repository.turn(conversation.id, analyst.turn.id)
    events = repository.events(conversation.id)
    unchanged = modeling.get(conversation.business_id)
    history = modeling.history(conversation.business_id)
    request = AnalystArchiveRequest(expected_conversation_revision=1)
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN)) as connection:
        connection.execute(
            "ALTER TABLE platform_business.analyst_outbox "
            "ADD CONSTRAINT analyst_archive_test_failure CHECK (operation <> 'analyst.archived')"
        )
    try:
        with (
            pytest.raises(psycopg.errors.CheckViolation),
            secured.access.authenticated("reader-token"),
        ):
            app.archive(conversation.id, request)
    finally:
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "ALTER TABLE platform_business.analyst_outbox "
                "DROP CONSTRAINT analyst_archive_test_failure"
            )
    with secured.access.authenticated("reader-token"):
        assert app.get(conversation.id) == before
        assert repository.archive_record(conversation.id) is None
        assert app.messages(conversation.id) == messages
        assert app.get_turn(conversation.id, analyst.turn.id) == turn
        assert repository.events(conversation.id) == events
        archived = app.archive(conversation.id, request)
        assert archived.status == "archived" and archived.revision == 2
        assert app.get(conversation.id) == archived
        assert repository.archive_record(conversation.id) == archived
        assert app.messages(conversation.id) == messages
        assert app.get_turn(conversation.id, analyst.turn.id) == turn
    after = repository.events(conversation.id)
    assert after[:-1] == events and after[-1].operation == "analyst.archived"
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == history
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


@pytest.mark.parametrize("forgery", ["creation_request", "owner_id"])
def test_repository_rejects_forged_archive_source_even_with_rehashed_creation_request(
    analyst_lifecycle_database: str,
    analyst: AnalystScenario,
    secured: SecuredHttp,
    forgery: str,
) -> None:
    conversation, repository = analyst.conversation, analyst.repository
    modeling = analyst.modeling.service
    before = repository.get(conversation.id)
    events = repository.events(conversation.id)
    messages = repository.messages(conversation.id)
    unchanged = modeling.get(conversation.business_id)
    history = modeling.history(conversation.business_id)
    forged = conversation.model_copy(
        update={
            "status": "archived",
            "revision": 2,
            "trace_id": uuid4(),
            "updated_at": datetime.now(UTC),
        }
    )
    if forgery == "creation_request":
        altered_request = conversation.request.model_copy(update={"goal": "Forged creation goal"})
        forged = forged.model_copy(
            update={
                "request": altered_request,
                "request_hash": snapshot_hash(altered_request.model_dump(mode="json")),
            }
        )
    else:
        forged = forged.model_copy(update={"owner_id": secured.admin_id})
    with pytest.raises(psycopg.errors.CheckViolation):
        repository.archive(forged, expected=1)
    assert repository.get(conversation.id) == before
    assert repository.archive_record(conversation.id) is None
    assert repository.messages(conversation.id) == messages
    assert repository.events(conversation.id) == events
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == history
    assert modeling.proposals(conversation.business_id) == ()


def test_archive_history_refuses_lifecycle_rollback_without_losing_original_facts(
    analyst_lifecycle_database: str, analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    app, conversation = analyst.app, analyst.conversation
    repository, modeling = analyst.repository, analyst.modeling.service
    unchanged = modeling.get(conversation.business_id)
    history = modeling.history(conversation.business_id)
    with secured.access.authenticated("reader-token"):
        archived = app.archive(
            conversation.id, AnalystArchiveRequest(expected_conversation_revision=1)
        )
        messages = app.messages(conversation.id)
        turn = app.get_turn(conversation.id, analyst.turn.id)
    events = repository.events(conversation.id)
    runner = AnalystLifecycleMigrationRunner(analyst_lifecycle_database)
    with pytest.raises(psycopg.errors.RaiseException, match="retain Analyst archive history"):
        runner.down()
    assert runner.is_applied()
    with secured.access.authenticated("reader-token"):
        assert app.get(conversation.id) == archived
        assert repository.archive_record(conversation.id) == archived
        assert app.messages(conversation.id) == messages
        assert app.get_turn(conversation.id, analyst.turn.id) == turn
        with pytest.raises(AnalystError, match="analyst_conversation_not_active"):
            app.complete_generation(conversation.id, analyst.turn.id, analyst.result)
    assert repository.events(conversation.id) == events
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == history
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()
