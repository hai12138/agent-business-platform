from collections.abc import Mapping

import pytest
from pydantic import TypeAdapter
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_resources import RoleWorkflowModel
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystConfirmation,
    AnalystConversation,
    AnalystMessage,
    AnalystTurn,
)
from agent_platform_api.analyst.model import AnalystModelRunner
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import Business
from agent_platform_api.business.proposals import Proposal
from agent_platform_api.business.readiness import Readiness
from agent_platform_api.business.resources import Resolution
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_verified_owner_http_can_confirm_bind_and_freeze_without_model_submission(
    analyst_database: str, secured: SecuredHttp
) -> None:
    modeling = ModelingService(
        PostgresBusinessRepository(analyst_database),
        catalog=PostgresModelingResourceCatalog(analyst_database),
    )
    analyst = AnalystApplication(
        ModelingApplication(secured.access, modeling), PostgresAnalystRepository(analyst_database)
    )
    secured.app.state.analyst_application = analyst
    base = "/v1/analyst-conversations"
    start = {
        "name": "HTTP discovered workflow",
        "goal": "Review a reference using our existing reviewers",
        "channel": "h5",
        "idempotency_key": "http-start",
    }
    assert access_request(secured.app, "POST", base, start)[0] == 401
    assert access_request(secured.app, "POST", base, start, bearer("admin-token"))[0] == 403
    grant_modeling(secured)

    def request(
        method: str,
        path: str,
        payload: Mapping[str, object] | None = None,
        expected: int = 200,
    ) -> object:
        status, response = access_request(
            secured.app, method, path, payload, bearer("reader-token")
        )
        assert status == expected, response
        return response

    conversation = AnalystConversation.model_validate(request("POST", base, start, 201))
    assert conversation.owner_id == secured.reader_id
    base += f"/{conversation.id}"
    assert AnalystConversation.model_validate(request("GET", base)) == conversation
    turn = AnalystTurn.model_validate(
        request(
            "POST",
            base + "/messages",
            {
                "expected_conversation_revision": 1,
                "expected_business_revision": 1,
                "idempotency_key": "http-message",
                "text": "Capture a reference and ask our existing reviewers to review it.",
            },
            202,
        )
    )
    assert turn.status == "accepted" and turn.job is None
    turn_path = base + f"/turns/{turn.id}"
    assert AnalystTurn.model_validate(request("GET", turn_path)) == turn
    messages = TypeAdapter(tuple[AnalystMessage, ...]).validate_python(
        request("GET", base + "/messages")
    )
    assert tuple(message.role for message in messages) == ("user",)

    # Model work is a trusted public Port operation after the HTTP transaction ends.
    roles = BusinessRoleService(PostgresBusinessRoleRepository(analyst_database))
    role = roles.create_role(code="http-reviewers", name="Existing HTTP reviewers")
    original_roles = roles.list_roles()
    with secured.access.authenticated("reader-token"):
        job = analyst.prepare_generation(conversation.id, turn.id)
    generated = AnalystModelRunner().generate(job, RoleWorkflowModel(secured.admin_id, role.name))
    with secured.access.authenticated("reader-token"):
        analyst.complete_generation(conversation.id, turn.id, generated)

    proposal = Proposal.model_validate(request("GET", turn_path + "/proposal"))
    assert proposal.status == "pending" and proposal.base_revision == 1
    assert modeling.get(conversation.business_id).revision == 1
    confirmation = AnalystConfirmation.model_validate(
        request(
            "POST",
            turn_path + "/confirm",
            {
                "proposal_id": str(proposal.id),
                "expected_conversation_revision": 1,
                "expected_business_revision": 1,
                "idempotency_key": "http-confirm",
            },
        )
    )
    assert confirmation.actor_id == secured.reader_id and confirmation.business_revision == 2
    assert not Readiness.model_validate(request("GET", base + "/readiness")).test_ready
    resolution = Resolution.model_validate(request("GET", base + "/resources/business_role"))
    assert resolution.state == "candidate" and len(resolution.candidates) == 1
    resource = resolution.candidates[0]
    assert resource.id == role.id and resource.evidence_origin == "authoritative"
    bound = Business.model_validate(
        request(
            "POST",
            base + "/bindings",
            {
                "expected_conversation_revision": 1,
                "expected_business_revision": 2,
                "requirement_id": str(proposal.proposed.requirements[0].id),
                "resource_id": str(resource.id),
                "resource_version": resource.version,
            },
        )
    )
    assert bound.revision == 3 and bound.blueprint.bindings[0].confirmed_by == secured.reader_id
    assert Readiness.model_validate(request("GET", base + "/readiness")).test_ready
    version = BusinessVersion.model_validate(
        request(
            "POST",
            base + "/versions",
            {"expected_conversation_revision": 1, "expected_business_revision": 3},
            201,
        )
    )
    assert version.status == "Frozen" and version.actor_id == secured.reader_id
    assert modeling.version(conversation.business_id, version.id) == version
    assert roles.list_roles() == original_roles
    assert access_request(secured.app, "GET", base, headers=bearer("admin-token"))[0] == 403
    assert (
        access_request(
            secured.app,
            "POST",
            turn_path + "/complete-generation",
            generated.model_dump(mode="json"),
            bearer("reader-token"),
        )[0]
        == 403
    )
