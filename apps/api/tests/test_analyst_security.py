from dataclasses import dataclass, replace
from uuid import uuid4

import psycopg
import pytest
from pydantic import TypeAdapter, ValidationError
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_proposal import WorkflowModel
from test_analyst_service import QuestionModel, grant_modeling
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystConfirmationRequest,
    AnalystConversation,
    AnalystError,
    AnalystGenerationResult,
    AnalystMessageRequest,
    AnalystResponse,
    AnalystStart,
    AnalystTurn,
    Questions,
)
from agent_platform_api.analyst.model import AnalystModelRunner
from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.domain import DataScope, PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import Metadata
from agent_platform_api.business.errors import RevisionConflict
from agent_platform_api.business.proposals import Interview, SetMetadata
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class AnalystScenario:
    app: AnalystApplication
    modeling: ModelingApplication
    repository: PostgresAnalystRepository
    conversation: AnalystConversation
    turn: AnalystTurn
    result: AnalystGenerationResult


@pytest.fixture
def analyst(analyst_database: str, secured: SecuredHttp) -> AnalystScenario:
    grant_modeling(secured)
    modeling = ModelingApplication(
        secured.access, ModelingService(PostgresBusinessRepository(analyst_database))
    )
    repository = PostgresAnalystRepository(analyst_database)
    app = AnalystApplication(modeling, repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Security facts",
                goal="Retain explicit authority",
                channel="web",
                idempotency_key="security-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="security-message",
                text="Review a reference",
            ),
        )
        job = app.prepare_generation(conversation.id, turn.id)
    assert isinstance(turn, AnalystTurn)
    result = AnalystModelRunner().generate(job, WorkflowModel(secured.admin_id))
    return AnalystScenario(app, modeling, repository, conversation, turn, result)


def revoke(secured: SecuredHttp, action: str) -> None:
    role = next(role for role in secured.roles.list_roles() if role.code == "analyst-modeler")
    retained = tuple(
        replace(policy, id=uuid4())
        for policy in secured.store.policy_snapshot().policies
        if policy.role_id == role.id and policy.action != action
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        retained,
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )


def test_authorized_non_owner_reads_but_cannot_complete_another_owners_conversation(
    analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    role = next(role for role in secured.roles.list_roles() if role.code == "analyst-modeler")
    secured.roles.assign_user(role.id, secured.admin_id)
    policies = tuple(
        replace(policy, id=uuid4(), scope=DataScope.ALL)
        for policy in secured.store.policy_snapshot().policies
        if policy.role_id == role.id
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        policies,
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    with secured.access.authenticated("admin-token"):
        # A8: business read authority opens every conversation read path.
        assert analyst.app.get(analyst.conversation.id) == analyst.conversation
        assert analyst.app.messages(analyst.conversation.id)
        with pytest.raises(AccessDeniedError):
            analyst.app.complete_generation(
                analyst.conversation.id, analyst.turn.id, analyst.result
            )
    assert analyst.modeling.service.proposals(analyst.conversation.business_id) == ()


@pytest.mark.parametrize("revocation", ["disabled", "propose"])
def test_current_human_and_propose_authority_are_rechecked_before_model_completion(
    analyst: AnalystScenario, secured: SecuredHttp, revocation: str
) -> None:
    if revocation == "disabled":
        secured.identities.set_platform_user_status(secured.reader_id, LifecycleStatus.DISABLED)
        failure: type[Exception] = AuthenticationError
    else:
        revoke(secured, "propose")
        failure = AccessDeniedError
    with pytest.raises(failure), secured.access.authenticated("reader-token"):
        analyst.app.complete_generation(analyst.conversation.id, analyst.turn.id, analyst.result)
    assert analyst.repository.turn(analyst.conversation.id, analyst.turn.id).status == "generating"
    assert analyst.modeling.service.proposals(analyst.conversation.business_id) == ()


def test_confirmation_requires_current_grant_even_when_pending_proposal_was_authorized(
    analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    with secured.access.authenticated("reader-token"):
        analyst.app.complete_generation(analyst.conversation.id, analyst.turn.id, analyst.result)
        proposal = analyst.app.get_proposal(analyst.conversation.id, analyst.turn.id)
    revoke(secured, "confirm")
    with secured.access.authenticated("reader-token"), pytest.raises(AccessDeniedError):
        analyst.app.confirm(
            analyst.conversation.id,
            analyst.turn.id,
            AnalystConfirmationRequest(
                proposal_id=proposal.id,
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="denied-confirm",
            ),
        )
    assert analyst.modeling.service.get(analyst.conversation.business_id).revision == 1
    assert (
        analyst.modeling.service.get_proposal(analyst.conversation.business_id, proposal.id).status
        == "pending"
    )


def test_stale_draft_completion_preserves_newer_human_fact_and_creates_no_model_proposal(
    analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    business_id = analyst.conversation.business_id
    with secured.access.authenticated("reader-token"):
        proposal = analyst.modeling.perform(
            "propose",
            business_id,
            lambda actor, trace: analyst.modeling.service.propose(
                business_id,
                1,
                Interview(
                    statement="A separate explicit Human revision",
                    operations=(
                        SetMetadata(value=Metadata(name="Newer", purpose="Authoritative")),
                    ),
                ),
                actor_id=actor,
                trace_id=trace,
            ),
        )
        analyst.modeling.perform(
            "confirm",
            business_id,
            lambda actor, trace: analyst.modeling.service.confirm(
                business_id, proposal.id, 1, actor_id=actor, trace_id=trace
            ),
        )
    with secured.access.authenticated("reader-token"), pytest.raises(RevisionConflict):
        analyst.app.complete_generation(analyst.conversation.id, analyst.turn.id, analyst.result)
    assert analyst.modeling.service.get(business_id).blueprint.metadata.name == "Newer"
    assert len(analyst.modeling.service.proposals(business_id)) == 1


def test_repeat_completion_and_confirmation_are_exact_idempotent_not_new_facts(
    analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    with secured.access.authenticated("reader-token"):
        first = analyst.app.complete_generation(
            analyst.conversation.id, analyst.turn.id, analyst.result
        )
        assert (
            analyst.app.complete_generation(
                analyst.conversation.id, analyst.turn.id, analyst.result
            )
            == first
        )
        assert first.proposal_id is not None
        changed = analyst.result.model_copy(
            update={"response": Questions(questions=("Different result",))}
        )
        with pytest.raises(AnalystError):
            analyst.app.complete_generation(analyst.conversation.id, analyst.turn.id, changed)
        request = AnalystConfirmationRequest(
            proposal_id=first.proposal_id,
            expected_conversation_revision=1,
            expected_business_revision=1,
            idempotency_key="repeat-confirm",
        )
        receipt = analyst.app.confirm(analyst.conversation.id, analyst.turn.id, request)
        assert analyst.app.confirm(analyst.conversation.id, analyst.turn.id, request) == receipt
        with pytest.raises(AnalystError, match="idempotency_conflict"):
            analyst.app.confirm(
                analyst.conversation.id,
                analyst.turn.id,
                request.model_copy(update={"expected_business_revision": 2}),
            )
        assert len(analyst.modeling.service.proposals(analyst.conversation.business_id)) == 1
        assert analyst.modeling.service.get(analyst.conversation.business_id).revision == 2


def test_model_contract_rejects_privileged_fields_and_unknown_operation() -> None:
    parser: TypeAdapter[AnalystResponse] = TypeAdapter(AnalystResponse)
    for output in (
        {"kind": "questions", "questions": ["What is missing?"], "actor_id": str(uuid4())},
        {"kind": "questions", "questions": ["What is missing?"], "confirmed": True},
        {
            "kind": "interview",
            "interview": {
                "statement": "Try to grant access",
                "operations": [{"kind": "create_global_role", "value": {}}],
            },
        },
    ):
        with pytest.raises(ValidationError):
            parser.validate_python(output)


def test_model_runner_rejects_ambient_authorization_transaction(
    analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    turn = analyst.repository.turn(analyst.conversation.id, analyst.turn.id)
    assert isinstance(turn, AnalystTurn) and turn.job is not None
    with (
        secured.access.authenticated("reader-token"),
        pytest.raises(RuntimeError, match="standalone"),
    ):
        AnalystModelRunner().generate(turn.job, QuestionModel())


def test_outbox_failure_rolls_back_s2_proposal_and_analyst_completion_together(
    analyst_database: str, analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    before = analyst.repository.events(analyst.conversation.id)
    # Database failure injection, not an observation of private application state.
    with psycopg.connect(analyst_database) as connection:
        connection.execute(
            "ALTER TABLE platform_business.analyst_outbox ADD CONSTRAINT analyst_test_failure "
            "CHECK (operation <> 'analyst.proposal')"
        )
    try:
        with (
            pytest.raises(psycopg.errors.CheckViolation),
            secured.access.authenticated("reader-token"),
        ):
            analyst.app.complete_generation(
                analyst.conversation.id, analyst.turn.id, analyst.result
            )
    finally:
        with psycopg.connect(analyst_database) as connection:
            connection.execute(
                "ALTER TABLE platform_business.analyst_outbox DROP CONSTRAINT analyst_test_failure"
            )
    assert analyst.modeling.service.proposals(analyst.conversation.business_id) == ()
    assert analyst.repository.turn(analyst.conversation.id, analyst.turn.id).status == "generating"
    assert analyst.repository.events(analyst.conversation.id) == before
