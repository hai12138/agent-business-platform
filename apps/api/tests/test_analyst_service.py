from collections.abc import Iterator
from uuid import uuid4

import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import AnalystMessageRequest, AnalystStart, Questions
from agent_platform_api.analyst.model import AnalystGenerationContext, AnalystModelRunner
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.analyst_migrations import AnalystMigrationRunner
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def analyst_database(modeling_database: str) -> Iterator[str]:
    runner = AnalystMigrationRunner(modeling_database)
    runner.up()
    try:
        yield modeling_database
    finally:
        runner.down()


def grant_modeling(secured: SecuredHttp) -> None:
    role = secured.roles.create_role(code="analyst-modeler", name="Explicit modeling authority")
    secured.roles.assign_user(role.id, secured.reader_id)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                action,
                "business_definition",
                DecisionEffect.ALLOW,
                scope=DataScope.ALL if action == "create" else DataScope.SELF_OWNED,
            )
            for action in ("create", "read", "propose", "confirm", "bind", "freeze")
        ),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )


class QuestionModel:
    """Explicit test Model Port; no claim of production language understanding."""

    def analyze(self, context: AnalystGenerationContext) -> Questions:
        assert context.pool_kind == "platform_ai"
        assert context.task == "business_modeling"
        assert context.message.text == "How should we handle a newly discovered process?"
        return Questions(questions=("What information must the initial request contain?",))


def test_new_business_without_publication_can_receive_a_persisted_dynamic_question(
    analyst_database: str, secured: SecuredHttp
) -> None:
    grant_modeling(secured)
    modeling = ModelingService(PostgresBusinessRepository(analyst_database))
    repository = PostgresAnalystRepository(analyst_database)
    app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="An unfamiliar process",
                goal="Discover its facts through a conversation",
                channel="web",
                idempotency_key="start-1",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="message-1",
                text="How should we handle a newly discovered process?",
            ),
        )
        assert turn.status == "accepted"
        job = app.prepare_generation(conversation.id, turn.id)
    # The model is called only after the authenticated transaction has committed.
    result = AnalystModelRunner().generate(job, QuestionModel())
    with secured.access.authenticated("reader-token"):
        completed = app.complete_generation(conversation.id, turn.id, result)
        assert completed.status == "questions"
        assert completed.questions == ("What information must the initial request contain?",)
        assert completed.evidence_kind == "test_adapter"
        assert app.get_turn(conversation.id, turn.id) == completed
        assert app.get(conversation.id).owner_id == secured.reader_id
        business = modeling.get(conversation.business_id)
        assert business.revision == 1 and business.blueprint.workflow is None
        assert modeling.proposals(business.id) == ()
        assert modeling.versions(business.id) == ()
        assert tuple(message.role for message in app.messages(conversation.id)) == (
            "user",
            "assistant",
        )
