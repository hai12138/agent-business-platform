import traceback

import psycopg
import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN, validated_test_dsn
from test_access_postgres import database as database
from test_analyst_lifecycle import analyst_lifecycle_database as analyst_lifecycle_database
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystCancellationRequest,
    AnalystConversation,
    AnalystError,
    AnalystGenerationContext,
    AnalystMessageRequest,
    AnalystStart,
    AnalystTurn,
    Questions,
)
from agent_platform_api.analyst.worker import AnalystGenerationWorker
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
def timeout_attempt(
    analyst_lifecycle_database: str, secured: SecuredHttp
) -> tuple[AnalystApplication, AnalystConversation, AnalystTurn, AnalystGenerationWorker]:
    grant_modeling(secured)
    app = AnalystApplication(
        ModelingApplication(
            secured.access, ModelingService(PostgresBusinessRepository(analyst_lifecycle_database))
        ),
        PostgresAnalystRepository(analyst_lifecycle_database),
    )
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Durable failed attempt",
                goal="Keep model failure evidence and authoritative Business facts consistent",
                channel="web",
                idempotency_key="durable-failure-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="durable-failure-message",
                text="What is needed to describe this process?",
            ),
        )

    class TimeoutModel:
        def analyze(self, context: AnalystGenerationContext) -> Questions:
            require_standalone_dispatch()
            assert context.message.id == turn.message_id
            raise TimeoutError("synthetic-private-provider-timeout")

    worker = AnalystGenerationWorker(
        app.service,
        secured.store,
        secured.access.directory,
        secured.access.authorization,
        TimeoutModel(),
        environment=secured.access.environment,
    )
    assert isinstance(turn, AnalystTurn)
    return app, conversation, turn, worker


@pytest.mark.parametrize("failure", [TimeoutError, RuntimeError], ids=["timeout", "provider_fault"])
def test_model_failure_retains_failed_claim_without_diagnostic_or_automatic_retry(
    analyst_lifecycle_database: str, secured: SecuredHttp, failure: type[Exception]
) -> None:
    grant_modeling(secured)
    modeling = ModelingService(PostgresBusinessRepository(analyst_lifecycle_database))
    repository = PostgresAnalystRepository(analyst_lifecycle_database)
    app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Failed discovery attempt",
                goal="Retain a failed model attempt without repeating a potentially billed request",
                channel="web",
                idempotency_key="failed-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="failed-message",
                text="Which information is needed to describe this process?",
            ),
        )
        original_messages = app.messages(conversation.id)
    unchanged = modeling.get(conversation.business_id)
    business_history = modeling.history(conversation.business_id)
    diagnostic = "synthetic-provider-sensitive-diagnostic"

    class FailingModel:
        """External Port fault, including timeout; never a real provider credential."""

        requests = 0
        claimed: AnalystTurn | None = None

        def analyze(self, context: AnalystGenerationContext) -> Questions:
            require_standalone_dispatch()
            self.requests += 1
            claimed = repository.turn(conversation.id, turn.id)
            assert isinstance(claimed, AnalystTurn)
            self.claimed = claimed
            assert self.claimed.status == "generating" and self.claimed.job is not None
            assert self.claimed.job.context == context
            raise failure(diagnostic)

    model = FailingModel()
    worker = AnalystGenerationWorker(
        app.service,
        secured.store,
        secured.access.directory,
        secured.access.authorization,
        model,
        environment=secured.access.environment,
    )
    with pytest.raises(AnalystError, match="^analyst_generation_failed$") as caught:
        worker.run(conversation.id, turn.id)
    assert diagnostic not in str(caught.value)
    assert model.claimed is not None
    with secured.access.authenticated("reader-token"):
        retained = app.get_turn(conversation.id, turn.id)
        assert retained.status == "failed" and retained.revision == 3
        assert retained.owner_id == secured.reader_id and retained.job == model.claimed.job
        assert retained.request == turn.request and retained.input_hash == turn.input_hash
        assert retained.message_id == turn.message_id and retained.trace_id == turn.trace_id
        assert retained.proposal_id is None and retained.result_hash is None
        assert retained.questions == () and diagnostic not in retained.model_dump_json()
        assert app.messages(conversation.id) == original_messages
    events = repository.events(conversation.id)
    assert [event.operation for event in events] == [
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
        "analyst.failed",
    ]
    assert all(diagnostic not in event.model_dump_json() for event in events)
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        worker.run(conversation.id, turn.id)
    assert repository.turn(conversation.id, turn.id) == retained
    assert repository.events(conversation.id) == events
    assert model.requests == 1
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == business_history
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


def test_human_cancellation_wins_over_model_timeout_without_overwriting_history(
    analyst_lifecycle_database: str, secured: SecuredHttp
) -> None:
    grant_modeling(secured)
    modeling = ModelingService(PostgresBusinessRepository(analyst_lifecycle_database))
    repository = PostgresAnalystRepository(analyst_lifecycle_database)
    app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Cancelled before timeout",
                goal="Keep the explicit Human cancellation authoritative",
                channel="web",
                idempotency_key="cancel-timeout-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="cancel-timeout-message",
                text="What information does this process require?",
            ),
        )
        original_messages = app.messages(conversation.id)
    unchanged = modeling.get(conversation.business_id)
    diagnostic = "synthetic-sensitive-timeout-detail"

    class CancelThenTimeout:
        """The owner cancels via the application while the external request is in flight."""

        requests = 0
        cancelled: AnalystTurn | None = None

        def analyze(self, context: AnalystGenerationContext) -> Questions:
            require_standalone_dispatch()
            self.requests += 1
            assert context.message.id == turn.message_id
            with secured.access.authenticated("reader-token"):
                cancelled_turn = app.cancel(
                    conversation.id,
                    turn.id,
                    AnalystCancellationRequest(
                        expected_conversation_revision=1,
                        expected_turn_revision=2,
                    ),
                )
                assert isinstance(cancelled_turn, AnalystTurn)
                self.cancelled = cancelled_turn
            raise TimeoutError(diagnostic)

    model = CancelThenTimeout()
    worker = AnalystGenerationWorker(
        app.service,
        secured.store,
        secured.access.directory,
        secured.access.authorization,
        model,
        environment=secured.access.environment,
    )
    with pytest.raises(AnalystError, match="^analyst_generation_failed$") as caught:
        worker.run(conversation.id, turn.id)
    assert diagnostic not in str(caught.value)
    assert model.cancelled is not None and model.cancelled.status == "cancelled"
    with secured.access.authenticated("reader-token"):
        assert app.get_turn(conversation.id, turn.id) == model.cancelled
        assert app.messages(conversation.id) == original_messages
    events = repository.events(conversation.id)
    assert [event.operation for event in events] == [
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
        "analyst.cancelled",
    ]
    assert model.cancelled.revision == 3 and model.cancelled.job is not None
    assert model.cancelled.request == turn.request and model.cancelled.input_hash == turn.input_hash
    assert diagnostic not in model.cancelled.model_dump_json()
    assert all(diagnostic not in event.model_dump_json() for event in events)
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        worker.run(conversation.id, turn.id)
    assert repository.turn(conversation.id, turn.id) == model.cancelled
    assert repository.events(conversation.id) == events and model.requests == 1
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


def test_failed_attempt_history_refuses_migration_rollback_without_changing_business_facts(
    analyst_lifecycle_database: str,
    timeout_attempt: tuple[
        AnalystApplication, AnalystConversation, AnalystTurn, AnalystGenerationWorker
    ],
    secured: SecuredHttp,
) -> None:
    app, conversation, turn, worker = timeout_attempt
    modeling, repository = app.modeling.service, app.repository
    unchanged = modeling.get(conversation.business_id)
    business_history = modeling.history(conversation.business_id)
    business_events = modeling.events(conversation.business_id)
    with pytest.raises(AnalystError, match="^analyst_generation_failed$"):
        worker.run(conversation.id, turn.id)
    with secured.access.authenticated("reader-token"):
        failed = app.get_turn(conversation.id, turn.id)
        messages = app.messages(conversation.id)
    assert failed.status == "failed" and failed.revision == 3 and failed.job is not None
    events = repository.events(conversation.id)
    runner = AnalystLifecycleMigrationRunner(analyst_lifecycle_database)
    with pytest.raises(psycopg.errors.RaiseException, match="retain Analyst failure history"):
        runner.down()
    assert runner.is_applied()
    with secured.access.authenticated("reader-token"):
        assert app.get_turn(conversation.id, turn.id) == failed
        assert app.messages(conversation.id) == messages
        with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
            app.prepare_generation(conversation.id, turn.id)
    assert repository.events(conversation.id) == events
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == business_history
    assert modeling.events(conversation.business_id) == business_events
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


def test_failed_outbox_write_rolls_back_terminal_revision_without_resetting_durable_claim(
    timeout_attempt: tuple[
        AnalystApplication, AnalystConversation, AnalystTurn, AnalystGenerationWorker
    ],
    secured: SecuredHttp,
) -> None:
    app, conversation, turn, worker = timeout_attempt
    modeling, repository = app.modeling.service, app.repository
    unchanged = modeling.get(conversation.business_id)
    history = modeling.history(conversation.business_id)
    with secured.access.authenticated("reader-token"):
        messages = app.messages(conversation.id)
    # External persistence fault injection on the validated disposable database only.
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN)) as connection:
        connection.execute(
            "ALTER TABLE platform_business.analyst_outbox "
            "ADD CONSTRAINT analyst_failed_test_failure CHECK (operation <> 'analyst.failed')"
        )
    try:
        with pytest.raises(AnalystError, match="^analyst_generation_failed$"):
            worker.run(conversation.id, turn.id)
    finally:
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "ALTER TABLE platform_business.analyst_outbox "
                "DROP CONSTRAINT analyst_failed_test_failure"
            )
    with secured.access.authenticated("reader-token"):
        generating = app.get_turn(conversation.id, turn.id)
        assert generating.status == "generating" and generating.revision == 2
        assert generating.job is not None and generating.request == turn.request
        assert generating.result_hash is None and generating.proposal_id is None
        assert app.messages(conversation.id) == messages
    events = repository.events(conversation.id)
    assert [event.operation for event in events] == [
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
    ]
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        worker.run(conversation.id, turn.id)
    assert repository.turn(conversation.id, turn.id) == generating
    assert repository.events(conversation.id) == events
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == history
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


def test_failure_recording_fault_exposes_only_safe_error_and_retains_original_claim(
    timeout_attempt: tuple[
        AnalystApplication, AnalystConversation, AnalystTurn, AnalystGenerationWorker
    ],
    secured: SecuredHttp,
) -> None:
    app, conversation, turn, worker = timeout_attempt
    modeling, repository = app.modeling.service, app.repository
    unchanged = modeling.get(conversation.business_id)
    history = modeling.history(conversation.business_id)
    with secured.access.authenticated("reader-token"):
        messages = app.messages(conversation.id)
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN)) as connection:
        connection.execute(
            "ALTER TABLE platform_business.analyst_outbox "
            "ADD CONSTRAINT analyst_safe_failure CHECK (operation <> 'analyst.failed')"
        )
    try:
        with pytest.raises(AnalystError, match="^analyst_generation_failed$") as caught:
            worker.run(conversation.id, turn.id)
    finally:
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "ALTER TABLE platform_business.analyst_outbox DROP CONSTRAINT analyst_safe_failure"
            )
    displayed = "".join(traceback.format_exception(caught.value))
    assert "synthetic-private-provider-timeout" not in displayed
    assert "analyst_safe_failure" not in displayed
    assert "CheckViolation" not in displayed
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    with secured.access.authenticated("reader-token"):
        retained = app.get_turn(conversation.id, turn.id)
        assert retained.status == "generating" and retained.revision == 2
        assert retained.job is not None and retained.owner_id == secured.reader_id
        assert retained.request == turn.request and retained.input_hash == turn.input_hash
        assert retained.proposal_id is None and retained.result_hash is None
        assert "synthetic-private-provider-timeout" not in retained.model_dump_json()
        assert "analyst_safe_failure" not in retained.model_dump_json()
        assert app.messages(conversation.id) == messages
    events = repository.events(conversation.id)
    assert [event.operation for event in events] == [
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
    ]
    assert all(
        "synthetic-private-provider-timeout" not in event.model_dump_json() for event in events
    )
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        worker.run(conversation.id, turn.id)
    assert repository.turn(conversation.id, turn.id) == retained
    assert repository.events(conversation.id) == events
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.history(conversation.business_id) == history
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()
