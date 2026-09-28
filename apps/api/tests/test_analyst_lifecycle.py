from collections.abc import Iterator
from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN, validated_test_dsn
from test_access_postgres import database as database
from test_analyst_proposal import WorkflowModel
from test_analyst_security import AnalystScenario
from test_analyst_security import analyst as analyst
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystCancellationRequest,
    AnalystError,
    AnalystGenerationContext,
    AnalystMessageRequest,
    AnalystStart,
    StructuredInterview,
)
from agent_platform_api.analyst.model import AnalystModelRunner
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.authorization.domain import DataScope, PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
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


@pytest.fixture
def analyst_lifecycle_database(analyst_database: str) -> Iterator[str]:  # noqa: F811
    runner = AnalystLifecycleMigrationRunner(analyst_database)
    runner.up()
    try:
        yield analyst_database
    finally:
        # Operational rollback must preserve terminal facts. Dispose only this validated
        # fixture's new children/functions, then its parent drops the original Analyst tables.
        # Unknown references remain RESTRICT; no Business facts or S2 tables are removed here.
        assert DSN is not None
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "DROP TRIGGER IF EXISTS analyst_archive_complete "
                "ON platform_business.analyst_conversations"
            )
            connection.execute(
                "DROP TRIGGER IF EXISTS analyst_archive_outbox_source "
                "ON platform_business.analyst_outbox"
            )
            connection.execute("DROP INDEX IF EXISTS platform_business.analyst_archived_event")
            connection.execute("DROP TABLE IF EXISTS platform_business.analyst_archives")
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_business.analyst_archive_completion_guard()"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_business.analyst_archive_outbox_guard()"
            )
            connection.execute("DROP FUNCTION IF EXISTS platform_business.analyst_archive_guard()")
            connection.execute(
                "DROP TRIGGER IF EXISTS analyst_cancel_source ON platform_business.analyst_turns"
            )
            connection.execute("DROP FUNCTION IF EXISTS platform_business.analyst_cancel_guard()")
            connection.execute(
                "DROP TRIGGER IF EXISTS analyst_failure_source ON platform_business.analyst_turns"
            )
            connection.execute("DROP FUNCTION IF EXISTS platform_business.analyst_failure_guard()")


def test_human_cancel_during_model_latency_retains_input_and_rejects_late_proposal(
    analyst_lifecycle_database: str, secured: SecuredHttp
) -> None:
    grant_modeling(secured)
    modeling = ModelingService(PostgresBusinessRepository(analyst_lifecycle_database))
    repository = PostgresAnalystRepository(analyst_lifecycle_database)
    app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Cancelled discovery",
                goal="Cancel generation without changing any accepted Business facts",
                channel="web",
                idempotency_key="cancel-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="cancel-message",
                text="Capture a reference, then ask the selected person to review it.",
            ),
        )
        original_messages = app.messages(conversation.id)
    unchanged = modeling.get(conversation.business_id)

    class HumanCancelsDuringModel:
        """External Model Port cannot turn its late response into accepted modeling facts."""

        def analyze(self, context: AnalystGenerationContext) -> StructuredInterview:
            require_standalone_dispatch()
            with secured.access.authenticated("reader-token"):
                generating = app.get_turn(conversation.id, turn.id)
                assert generating.status == "generating" and generating.revision == 2
                assert generating.job is not None and generating.job.context == context
                cancelled = app.cancel(
                    conversation.id,
                    turn.id,
                    AnalystCancellationRequest(
                        expected_conversation_revision=1,
                        expected_turn_revision=2,
                    ),
                )
                assert cancelled.status == "cancelled" and cancelled.revision == 3
                assert cancelled.job == generating.job
            return WorkflowModel(secured.admin_id).analyze(context)

    worker = AnalystGenerationWorker(
        app.service,
        secured.store,
        secured.access.directory,
        secured.access.authorization,
        HumanCancelsDuringModel(),
        environment=secured.access.environment,
    )
    with pytest.raises(AnalystError, match="analyst_turn_cancelled"):
        worker.run(conversation.id, turn.id)
    with secured.access.authenticated("reader-token"):
        retained = app.get_turn(conversation.id, turn.id)
        assert retained.status == "cancelled" and retained.revision == 3
        assert retained.request == turn.request and retained.input_hash == turn.input_hash
        assert retained.message_id == turn.message_id and retained.job is not None
        assert retained.proposal_id is None and retained.result_hash is None
        assert retained.questions == ()
        assert app.messages(conversation.id) == original_messages
    assert [event.operation for event in repository.events(conversation.id)] == [
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
        "analyst.cancelled",
    ]
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


def test_lifecycle_rollback_preserves_cancelled_history_and_existing_business_facts(
    analyst_lifecycle_database: str, secured: SecuredHttp
) -> None:
    runner = AnalystLifecycleMigrationRunner(analyst_lifecycle_database)
    assert runner.is_applied()
    runner.up()
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()

    grant_modeling(secured)
    modeling = ModelingService(PostgresBusinessRepository(analyst_lifecycle_database))
    repository = PostgresAnalystRepository(analyst_lifecycle_database)
    app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Retained cancellation history",
                goal="Retain authoritative facts when refusing an unsafe rollback",
                channel="web",
                idempotency_key="rollback-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="rollback-message",
                text="Capture a reference and have the selected person review it.",
            ),
        )
        job = app.prepare_generation(conversation.id, turn.id)
    late_result = AnalystModelRunner().generate(job, WorkflowModel(secured.admin_id))
    unchanged = modeling.get(conversation.business_id)
    business_history = modeling.history(conversation.business_id)
    business_events = modeling.events(conversation.business_id)
    with secured.access.authenticated("reader-token"):
        cancelled = app.cancel(
            conversation.id,
            turn.id,
            AnalystCancellationRequest(
                expected_conversation_revision=1,
                expected_turn_revision=2,
            ),
        )
        messages = app.messages(conversation.id)
    events = repository.events(conversation.id)
    with pytest.raises(psycopg.errors.RaiseException, match="retain Analyst cancellation history"):
        runner.down()
    assert runner.is_applied()
    with secured.access.authenticated("reader-token"):
        assert app.get_turn(conversation.id, turn.id) == cancelled
        assert app.messages(conversation.id) == messages
        with pytest.raises(AnalystError, match="analyst_turn_cancelled"):
            app.complete_generation(conversation.id, turn.id, late_result)
        assert app.get_turn(conversation.id, turn.id) == cancelled
    assert repository.events(conversation.id) == events
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == business_history
    assert modeling.events(conversation.business_id) == business_events
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


def test_cancel_requires_current_owner_revision_and_uncompleted_generation(
    analyst_lifecycle_database: str, analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    app, conversation, turn = analyst.app, analyst.conversation, analyst.turn
    modeling, repository = analyst.modeling.service, analyst.repository
    request = AnalystCancellationRequest(
        expected_conversation_revision=1,
        expected_turn_revision=2,
    )
    generating = repository.turn(conversation.id, turn.id)
    original_events = repository.events(conversation.id)
    # A separate fully authorized modeler still cannot cancel this owner's request.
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
    with secured.access.authenticated("admin-token"), pytest.raises(AccessDeniedError):
        app.cancel(conversation.id, turn.id, request)

    with secured.access.authenticated("reader-token"):
        with pytest.raises(AnalystError, match="analyst_conversation_revision_conflict"):
            app.cancel(
                conversation.id,
                turn.id,
                request.model_copy(update={"expected_conversation_revision": 2}),
            )
        with pytest.raises(AnalystError, match="analyst_turn_revision_conflict"):
            app.cancel(
                conversation.id,
                turn.id,
                request.model_copy(update={"expected_turn_revision": 1}),
            )
        assert app.get_turn(conversation.id, turn.id) == generating
        assert repository.events(conversation.id) == original_events

        completed = app.complete_generation(conversation.id, turn.id, analyst.result)
        proposal = app.get_proposal(conversation.id, turn.id)
        messages = app.messages(conversation.id)
        unchanged = modeling.get(conversation.business_id)
        business_history = modeling.history(conversation.business_id)
        business_events = modeling.events(conversation.business_id)
        completed_events = repository.events(conversation.id)
        with pytest.raises(AnalystError, match="analyst_turn_not_cancellable"):
            app.cancel(
                conversation.id,
                turn.id,
                request.model_copy(update={"expected_turn_revision": completed.revision}),
            )
        assert app.get_turn(conversation.id, turn.id) == completed
        assert app.get_proposal(conversation.id, turn.id) == proposal
        assert proposal.status == "pending"
        assert app.messages(conversation.id) == messages
    assert repository.events(conversation.id) == completed_events
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == business_history
    assert modeling.events(conversation.business_id) == business_events
    assert modeling.proposals(conversation.business_id) == (proposal,)
    assert modeling.versions(conversation.business_id) == ()


def test_cancel_outbox_failure_rolls_back_turn_revision_and_explicit_retry_cancels_once(
    analyst_lifecycle_database: str, analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    app, conversation, turn = analyst.app, analyst.conversation, analyst.turn
    modeling, repository = analyst.modeling.service, analyst.repository
    request = AnalystCancellationRequest(
        expected_conversation_revision=1,
        expected_turn_revision=2,
    )
    generating = repository.turn(conversation.id, turn.id)
    events = repository.events(conversation.id)
    unchanged = modeling.get(conversation.business_id)
    history = modeling.history(conversation.business_id)
    with secured.access.authenticated("reader-token"):
        messages = app.messages(conversation.id)
    # Isolated external-database failure injection; assertions stay at public interfaces.
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN)) as connection:
        connection.execute(
            "ALTER TABLE platform_business.analyst_outbox "
            "ADD CONSTRAINT analyst_cancel_test_failure "
            "CHECK (operation <> 'analyst.cancelled')"
        )
    try:
        with (
            pytest.raises(psycopg.errors.CheckViolation),
            secured.access.authenticated("reader-token"),
        ):
            app.cancel(conversation.id, turn.id, request)
    finally:
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "ALTER TABLE platform_business.analyst_outbox "
                "DROP CONSTRAINT analyst_cancel_test_failure"
            )
    with secured.access.authenticated("reader-token"):
        assert app.get_turn(conversation.id, turn.id) == generating
        assert app.messages(conversation.id) == messages
        assert repository.events(conversation.id) == events
        cancelled = app.cancel(conversation.id, turn.id, request)
        assert cancelled.status == "cancelled" and cancelled.revision == 3
        assert cancelled.job == generating.job and cancelled.request == generating.request
        assert app.messages(conversation.id) == messages
    assert [event.operation for event in repository.events(conversation.id)] == [
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
        "analyst.cancelled",
    ]
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == history
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()
