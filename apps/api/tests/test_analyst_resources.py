from uuid import UUID

import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_proposal import WorkflowModel
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystBindingRequest,
    AnalystConfirmationRequest,
    AnalystMessageRequest,
    AnalystRevisionRequest,
    AnalystStart,
    ProviderAnalystContext,
    StructuredInterview,
)
from agent_platform_api.analyst.model import AnalystGenerationContext, AnalystModelRunner
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.errors import ModelingError, RevisionConflict
from agent_platform_api.business.proposals import Interview, SetWorkflow
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


class RoleWorkflowModel(WorkflowModel):
    def __init__(self, reviewer_id: UUID, role_need: str) -> None:
        super().__init__(reviewer_id)
        self.role_need = role_need

    def analyze(
        self, context: AnalystGenerationContext | ProviderAnalystContext
    ) -> StructuredInterview:
        source = super().analyze(context)
        operations = tuple(
            SetWorkflow(
                value=operation.value.model_copy(
                    update={
                        "nodes": tuple(
                            node.model_copy(update={"role_need": self.role_need})
                            if node.kind == "human_task"
                            else node
                            for node in operation.value.nodes
                        )
                    }
                )
            )
            if isinstance(operation, SetWorkflow)
            else operation
            for operation in source.interview.operations
        )
        return StructuredInterview(
            interview=Interview(statement=context.message.text, operations=operations)
        )


def test_exact_human_binding_changes_real_readiness_and_explicit_freeze_retains_s2_version(
    analyst_database: str, secured: SecuredHttp
) -> None:
    grant_modeling(secured)
    roles = BusinessRoleService(PostgresBusinessRoleRepository(analyst_database))
    role = roles.create_role(code="analyst-reviewers", name="Existing analyst reviewers")
    original_roles = roles.list_roles()
    modeling = ModelingService(
        PostgresBusinessRepository(analyst_database),
        catalog=PostgresModelingResourceCatalog(analyst_database),
    )
    app = AnalystApplication(
        ModelingApplication(secured.access, modeling), PostgresAnalystRepository(analyst_database)
    )
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="New governed workflow",
                goal="Review a reference with an existing role",
                channel="web",
                idempotency_key="governed-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                text="Capture a reference and review it using our existing reviewers.",
                idempotency_key="governed-message",
            ),
        )
        job = app.prepare_generation(conversation.id, turn.id)
    result = AnalystModelRunner().generate(job, RoleWorkflowModel(secured.admin_id, role.name))
    with secured.access.authenticated("reader-token"):
        app.complete_generation(conversation.id, turn.id, result)
        proposal = app.get_proposal(conversation.id, turn.id)
        app.confirm(
            conversation.id,
            turn.id,
            AnalystConfirmationRequest(
                proposal_id=proposal.id,
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="governed-confirm",
            ),
        )
        assert not app.readiness(conversation.id).test_ready
        with pytest.raises(ModelingError, match="test_ready_required"):
            app.freeze(
                conversation.id,
                AnalystRevisionRequest(
                    expected_conversation_revision=1, expected_business_revision=2
                ),
            )
        resolution = app.resources(conversation.id, ResourceKind.ROLE, role.name)
        assert resolution.state == "candidate" and len(resolution.candidates) == 1
        resource = resolution.candidates[0]
        assert resource.id == role.id and resource.evidence_origin == "authoritative"
        request = AnalystBindingRequest(
            expected_conversation_revision=1,
            expected_business_revision=2,
            requirement_id=proposal.proposed.requirements[0].id,
            resource_id=resource.id,
            resource_version=resource.version,
        )
        bound = app.bind(conversation.id, request)
        assert bound.revision == 3
        assert bound.blueprint.bindings[0].confirmed_by == secured.reader_id
        with pytest.raises(RevisionConflict):
            app.bind(conversation.id, request)
        assert app.readiness(conversation.id).test_ready
        freeze = AnalystRevisionRequest(
            expected_conversation_revision=1, expected_business_revision=3
        )
        version = app.freeze(conversation.id, freeze)
        assert version.status == "Frozen" and version.business_id == conversation.business_id
        assert version.revision == 3 and version.actor_id == secured.reader_id
        assert app.freeze(conversation.id, freeze) == version
        assert modeling.version(conversation.business_id, version.id) == version
    assert roles.list_roles() == original_roles
