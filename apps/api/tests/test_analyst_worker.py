from dataclasses import replace
from uuid import uuid4

import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_security import revoke
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystError,
    AnalystGenerationContext,
    AnalystMessageRequest,
    AnalystStart,
    Questions,
)
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.connection import require_standalone_dispatch

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_worker_generates_from_stored_human_without_http_session_or_open_model_transaction(
    analyst_database: str, secured: SecuredHttp
) -> None:
    grant_modeling(secured)
    modeling = ModelingService(PostgresBusinessRepository(analyst_database))
    repository = PostgresAnalystRepository(analyst_database)
    app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Worker discovery",
                goal="Determine the required facts before modeling a workflow",
                channel="web",
                idempotency_key="worker-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="worker-message",
                text="What should we clarify before designing this process?",
            ),
        )
    unchanged = modeling.get(conversation.business_id)

    class QuestionsAfterCommittedClaim:
        """External Model Port observes only its trusted job and untrusted conversation text."""

        def analyze(self, context: AnalystGenerationContext) -> Questions:
            require_standalone_dispatch()
            with pytest.raises(AuthenticationError):
                secured.access.current_subject()
            persisted = repository.turn(conversation.id, turn.id)
            assert persisted.status == "generating" and persisted.job is not None
            assert persisted.job.context == context
            assert context.message.owner_id == secured.reader_id
            assert context.authoritative_draft == unchanged.blueprint
            assert context.pool_kind == "platform_ai" and context.evidence_kind == "test_adapter"
            return Questions(questions=("Which facts must the first request include?",))

    worker = AnalystGenerationWorker(
        app.service,
        secured.store,
        secured.access.directory,
        secured.access.authorization,
        QuestionsAfterCommittedClaim(),
        environment=secured.access.environment,
    )
    completed = worker.run(conversation.id, turn.id)
    assert completed.status == "questions"
    assert completed.questions == ("Which facts must the first request include?",)
    assert completed.owner_id == secured.reader_id and completed.trace_id == turn.trace_id
    assert completed.evidence_kind == "test_adapter"
    with secured.access.authenticated("reader-token"):
        assert app.get_turn(conversation.id, turn.id) == completed
        assert tuple(message.role for message in app.messages(conversation.id)) == (
            "user",
            "assistant",
        )
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()


def test_revoke_during_model_latency_retains_claim_without_completion_or_automatic_retry(
    analyst_database: str, secured: SecuredHttp
) -> None:
    grant_modeling(secured)
    modeling = ModelingService(PostgresBusinessRepository(analyst_database))
    repository = PostgresAnalystRepository(analyst_database)
    app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Revoked discovery",
                goal="Do not accept model output after authoring authority is revoked",
                channel="web",
                idempotency_key="revoked-worker-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="revoked-worker-message",
                text="Identify the information needed to describe this process.",
            ),
        )
        original_messages = app.messages(conversation.id)
    unchanged = modeling.get(conversation.business_id)
    role = next(role for role in secured.roles.list_roles() if role.code == "analyst-modeler")
    original_policies = tuple(
        policy for policy in secured.store.policy_snapshot().policies if policy.role_id == role.id
    )

    class RevokeDuringModel:
        """A real administrative revocation while the external Model Port is in flight."""

        requests = 0

        def analyze(self, context: AnalystGenerationContext) -> Questions:
            require_standalone_dispatch()
            self.requests += 1
            assert context.message.id == turn.message_id
            revoke(secured, "propose")
            return Questions(questions=("Which fact is required?",))

    model = RevokeDuringModel()
    worker = AnalystGenerationWorker(
        app.service,
        secured.store,
        secured.access.directory,
        secured.access.authorization,
        model,
        environment=secured.access.environment,
    )
    with pytest.raises(AccessDeniedError):
        worker.run(conversation.id, turn.id)
    claimed = repository.turn(conversation.id, turn.id)
    assert claimed.status == "generating" and claimed.revision == 2 and claimed.job is not None
    assert claimed.result_hash is None and claimed.questions == () and claimed.proposal_id is None
    with secured.access.authenticated("reader-token"):
        assert app.get_turn(conversation.id, turn.id) == claimed
        assert app.messages(conversation.id) == original_messages
    assert modeling.get(conversation.business_id) == unchanged
    assert modeling.proposals(conversation.business_id) == ()
    assert modeling.versions(conversation.business_id) == ()
    with pytest.raises(AccessDeniedError):
        worker.run(conversation.id, turn.id)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(replace(policy, id=uuid4()) for policy in original_policies),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        worker.run(conversation.id, turn.id)
    assert repository.turn(conversation.id, turn.id) == claimed
    assert model.requests == 1
