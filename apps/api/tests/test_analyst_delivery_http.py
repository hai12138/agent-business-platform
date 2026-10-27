"""Configured HTTP delivery processes retained jobs, not caller-supplied model results."""

from dataclasses import replace
from uuid import uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_lifecycle import analyst_lifecycle_database as analyst_lifecycle_database
from test_analyst_security import revoke
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_analyst_worker_faults import timeout_attempt as timeout_attempt
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystConversation,
    AnalystGenerationContext,
    AnalystTurn,
    Questions,
)
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.connection import require_standalone_dispatch

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_worker_delivers_committed_http_turn_and_does_not_repeat_completed_generation(
    analyst_lifecycle_database: str, secured: SecuredHttp
) -> None:
    modeling = ModelingService(PostgresBusinessRepository(analyst_lifecycle_database))
    repository = PostgresAnalystRepository(analyst_lifecycle_database)
    analyst = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    grant_modeling(secured)

    class TestModel:
        requests = 0

        def analyze(self, context: AnalystGenerationContext) -> Questions:
            require_standalone_dispatch()
            # Delivery does not inherit the HTTP credential/session as model authority.
            with pytest.raises(AuthenticationError):
                secured.access.current_subject()
            self.requests += 1
            assert context.message.owner_id == secured.reader_id
            assert context.evidence_kind == "test_adapter" and context.pool_kind == "platform_ai"
            return Questions(questions=("Which fields should the request collect?",))

    model = TestModel()
    secured.app.state.analyst_application = analyst
    worker = AnalystGenerationWorker(
        analyst.service,
        secured.store,
        secured.access.directory,
        secured.access.authorization,
        model,
        environment=secured.access.environment,
    )
    status, body = access_request(
        secured.app,
        "POST",
        "/v1/analyst-conversations",
        {
            "name": "HTTP interview",
            "goal": "Discover a new process",
            "channel": "web",
            "idempotency_key": "http-delivery-start",
        },
        bearer("reader-token"),
    )
    assert status == 201
    conversation = AnalystConversation.model_validate(body)
    original_business = modeling.get(conversation.business_id)
    path = f"/v1/analyst-conversations/{conversation.id}"
    message = {
        "text": "Help discover this process",
        "expected_conversation_revision": 1,
        "expected_business_revision": 1,
        "idempotency_key": "http-delivery-message",
    }
    status, body = access_request(
        secured.app, "POST", path + "/messages", message, bearer("reader-token")
    )
    assert status == 202
    accepted = AnalystTurn.model_validate(body)
    assert accepted.status == "accepted"
    assert model.requests == 0
    # A separate Runtime worker observes committed requests, never the HTTP transaction.
    delivered = worker.run_once()
    assert tuple(item.id for item in delivered) == (accepted.id,)
    status, body = access_request(
        secured.app, "GET", path + f"/turns/{accepted.id}", headers=bearer("reader-token")
    )
    assert status == 200
    completed = AnalystTurn.model_validate(body)
    assert completed.id == accepted.id and completed.status == "questions"
    assert completed.questions == ("Which fields should the request collect?",)
    assert completed.owner_id == secured.reader_id
    assert access_request(
        secured.app, "POST", path + "/messages", message, bearer("reader-token")
    ) == (202, completed.model_dump(mode="json"))
    assert worker.run_once() == ()
    assert model.requests == 1
    assert tuple(item.role for item in repository.messages(conversation.id)) == (
        "user",
        "assistant",
    )
    assert modeling.get(conversation.business_id) == original_business
    assert modeling.proposals(conversation.business_id) == ()


def test_delivery_rechecks_current_authority_and_never_requeues_a_failed_attempt(
    timeout_attempt: tuple[
        AnalystApplication, AnalystConversation, AnalystTurn, AnalystGenerationWorker
    ],
    secured: SecuredHttp,
) -> None:
    app, conversation, turn, worker = timeout_attempt
    repository = app.repository
    events = repository.events(conversation.id)
    policies = secured.store.policy_snapshot().policies
    role = next(role for role in secured.roles.list_roles() if role.code == "analyst-modeler")
    with secured.access.authenticated("reader-token"):
        with pytest.raises(RuntimeError, match="standalone"):
            worker.run_once()
    assert repository.turn(conversation.id, turn.id) == turn
    assert repository.events(conversation.id) == events
    revoke(secured, "propose")
    denied = worker.run_once()
    assert denied == () and tuple(item.id for item in denied.rejected) == (turn.id,)
    assert tuple(item.status for item in denied.rejected) == ("rejected",)
    assert repository.turn(conversation.id, turn.id) == turn
    assert repository.events(conversation.id) == events
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(replace(policy, id=uuid4()) for policy in policies if policy.role_id == role.id),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    failed_batch = worker.run_once()
    assert tuple(item.id for item in failed_batch.rejected) == (turn.id,)
    failed = repository.turn(conversation.id, turn.id)
    assert failed.status == "failed" and failed.job is not None
    failed_events = repository.events(conversation.id)
    assert worker.run_once() == ()
    assert repository.turn(conversation.id, turn.id) == failed
    assert repository.events(conversation.id) == failed_events
