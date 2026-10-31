from uuid import UUID

import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_business_postgres import modeling_database as modeling_database
from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystConfirmationRequest,
    AnalystMessageRequest,
    AnalystStart,
    ProviderAnalystContext,
    StructuredInterview,
)
from agent_platform_api.analyst.model import AnalystGenerationContext, AnalystModelRunner
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.proposals import Interview
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


class WorkflowModel:
    """Test language boundary emits only the closed S2 interview, never a confirmation."""

    def __init__(self, reviewer_id: UUID) -> None:
        self.reviewer_id = reviewer_id

    def analyze(
        self, context: AnalystGenerationContext | ProviderAnalystContext
    ) -> StructuredInterview:
        data = runtime_blueprint_payload()
        data["runtime_definition"]["human_tasks"][0]["assignment"]["user_ids"] = [
            str(self.reviewer_id)
        ]
        return StructuredInterview(
            interview=Interview.model_validate(
                {
                    "statement": context.message.text,
                    "operations": [
                        {
                            "kind": "set_data_schema",
                            "fields": data["fields"],
                            "ui_fields": data["ui_fields"],
                        },
                        {"kind": "set_workflow", "value": data["workflow"]},
                        {
                            "kind": "set_status_model",
                            "statuses": data["statuses"],
                            "transitions": [],
                        },
                        {"kind": "set_runtime_definition", "value": data["runtime_definition"]},
                    ],
                }
            )
        )


def test_model_interview_is_pending_until_exact_human_confirmation(
    analyst_database: str, secured: SecuredHttp
) -> None:
    grant_modeling(secured)
    modeling = ModelingService(PostgresBusinessRepository(analyst_database))
    repository = PostgresAnalystRepository(analyst_database)
    app = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    with secured.access.authenticated("reader-token"):
        conversation = app.start(
            AnalystStart(
                name="Previously unknown workflow",
                goal="Capture a reference and have an explicitly selected person review it",
                channel="h5",
                idempotency_key="proposal-start",
            )
        )
        turn = app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                text="Capture a reference, then ask the selected reviewer to complete the review.",
                idempotency_key="proposal-message",
            ),
        )
        job = app.prepare_generation(conversation.id, turn.id)
    result = AnalystModelRunner().generate(job, WorkflowModel(secured.admin_id))
    with secured.access.authenticated("reader-token"):
        completed = app.complete_generation(conversation.id, turn.id, result)
        proposal = app.get_proposal(conversation.id, turn.id)
        assert completed.status == "proposal" and completed.proposal_id == proposal.id
        assert proposal.status == "pending" and proposal.base_revision == 1
        assert proposal.business_id == conversation.business_id
        assert {item.section for item in proposal.diff} >= {
            "fields",
            "workflow",
            "statuses",
            "runtime_definition",
        }
        assert modeling.get(conversation.business_id).revision == 1
        assert modeling.get(conversation.business_id).blueprint.workflow is None
        confirmed = app.confirm(
            conversation.id,
            turn.id,
            AnalystConfirmationRequest(
                proposal_id=proposal.id,
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="explicit-human-confirmation",
            ),
        )
        assert confirmed.actor_id == secured.reader_id
        assert confirmed.proposal_id == proposal.id
        assert confirmed.business_revision == 2
        business = modeling.get(conversation.business_id)
        assert business.revision == 2 and business.blueprint.schema_version == "4"
        assert business.blueprint.runtime_definition is not None
        assert business.blueprint.runtime_definition.human_tasks[0].node_id == "review"
        assert app.get_proposal(conversation.id, turn.id).status == "confirmed"
        assert modeling.versions(business.id) == ()
