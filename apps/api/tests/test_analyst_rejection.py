from dataclasses import replace
from uuid import uuid4

import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_security import AnalystScenario
from test_analyst_security import analyst as analyst
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.domain import (
    AnalystConfirmationRequest,
    AnalystError,
    AnalystGenerationContext,
    AnalystMessageRequest,
    AnalystRejectionRequest,
    StructuredInterview,
)
from agent_platform_api.analyst.model import AnalystModelRunner
from agent_platform_api.authorization.domain import DataScope, PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Metadata
from agent_platform_api.business.errors import ModelingError, RevisionConflict
from agent_platform_api.business.proposals import Interview, SetMetadata

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


class RevisedNameModel:
    """Test Model Port produces a new proposal, never mutating an accepted Draft."""

    def analyze(self, context: AnalystGenerationContext) -> StructuredInterview:
        return StructuredInterview(
            interview=Interview(
                statement=context.message.text,
                operations=(
                    SetMetadata(
                        value=Metadata(name="Revised discovery", purpose="A different direction")
                    ),
                ),
            )
        )


def test_owner_rejects_exact_pending_proposal_and_new_message_revises_without_erasing_history(
    analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    app, conversation, turn = analyst.app, analyst.conversation, analyst.turn
    modeling = analyst.modeling.service
    with secured.access.authenticated("reader-token"):
        app.complete_generation(conversation.id, turn.id, analyst.result)
        proposal = app.get_proposal(conversation.id, turn.id)
        unchanged = modeling.get(conversation.business_id)
        history = modeling.history(conversation.business_id)
        messages = app.messages(conversation.id)
        completed_turn = app.get_turn(conversation.id, turn.id)
    request = AnalystRejectionRequest(
        proposal_id=proposal.id,
        expected_conversation_revision=1,
        expected_business_revision=1,
    )

    # Even an independently authorized modeler cannot reject another owner's proposal.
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
        app.reject(conversation.id, turn.id, request)

    with secured.access.authenticated("reader-token"):
        with pytest.raises(AnalystError, match="analyst_conversation_revision_conflict"):
            app.reject(
                conversation.id,
                turn.id,
                request.model_copy(update={"expected_conversation_revision": 2}),
            )
        with pytest.raises(RevisionConflict):
            app.reject(
                conversation.id,
                turn.id,
                request.model_copy(update={"expected_business_revision": 2}),
            )
        with pytest.raises(AnalystError, match="analyst_proposal_correlation_conflict"):
            app.reject(
                conversation.id, turn.id, request.model_copy(update={"proposal_id": uuid4()})
            )
        assert app.get_proposal(conversation.id, turn.id) == proposal
        rejected = app.reject(conversation.id, turn.id, request)
        assert rejected.status == "rejected" and rejected.id == proposal.id
        assert rejected.proposed == proposal.proposed and rejected.diff == proposal.diff
        assert app.get_proposal(conversation.id, turn.id) == rejected
        assert modeling.get(conversation.business_id) == unchanged
        assert modeling.history(conversation.business_id) == history
        assert app.messages(conversation.id) == messages
        assert app.get_turn(conversation.id, turn.id) == completed_turn
        rejection_events = tuple(
            event
            for event in modeling.events(conversation.business_id)
            if event.operation == "proposal.rejected"
        )
        assert len(rejection_events) == 1
        assert rejection_events[0].actor_id == secured.reader_id
        with pytest.raises(ModelingError, match="proposal_closed"):
            app.reject(conversation.id, turn.id, request)
        with pytest.raises(ModelingError, match="proposal_closed"):
            app.confirm(
                conversation.id,
                turn.id,
                AnalystConfirmationRequest(
                    proposal_id=proposal.id,
                    expected_conversation_revision=1,
                    expected_business_revision=1,
                    idempotency_key="cannot-confirm-rejection",
                ),
            )
        revised_turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="revise-after-reject",
                text="Keep the draft unchanged and propose a different discovery goal.",
            ),
        )
        job = app.prepare_generation(conversation.id, revised_turn.id)
    generated = AnalystModelRunner().generate(job, RevisedNameModel())
    with secured.access.authenticated("reader-token"):
        app.complete_generation(conversation.id, revised_turn.id, generated)
        revised = app.get_proposal(conversation.id, revised_turn.id)
        assert revised.id != proposal.id and revised.status == "pending"
        assert revised.base_revision == 1
        assert revised.proposed.metadata.name == "Revised discovery"
        assert app.get_proposal(conversation.id, turn.id) == rejected
        assert modeling.get(conversation.business_id) == unchanged
        assert len(modeling.proposals(conversation.business_id)) == 2
