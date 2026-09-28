import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_rejection import RevisedNameModel
from test_analyst_security import AnalystScenario
from test_analyst_security import analyst as analyst
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.domain import AnalystTurn
from agent_platform_api.analyst.model import AnalystModelRunner
from agent_platform_api.business.proposals import Proposal

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_http_owner_rejects_proposal_and_continues_with_new_pending_revision(
    analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    app, conversation, turn = analyst.app, analyst.conversation, analyst.turn
    secured.app.state.analyst_application = app
    with secured.access.authenticated("reader-token"):
        app.complete_generation(conversation.id, turn.id, analyst.result)
        proposal = app.get_proposal(conversation.id, turn.id)
    initial = analyst.modeling.service.get(conversation.business_id)
    base = f"/v1/analyst-conversations/{conversation.id}"
    turn_path = base + f"/turns/{turn.id}"
    headers = bearer("reader-token")
    body = {
        "proposal_id": str(proposal.id),
        "expected_conversation_revision": 1,
        "expected_business_revision": 1,
    }
    status, response = access_request(secured.app, "POST", turn_path + "/reject", body, headers)
    assert status == 200, response
    rejected = Proposal.model_validate(response)
    assert rejected.id == proposal.id and rejected.status == "rejected"
    status, response = access_request(
        secured.app, "GET", turn_path + "/proposal", headers=headers
    )
    assert status == 200 and Proposal.model_validate(response) == rejected
    assert analyst.modeling.service.get(conversation.business_id) == initial
    assert (
        access_request(
            secured.app,
            "POST",
            turn_path + "/reject",
            {**body, "actor_id": str(secured.admin_id)},
            headers,
        )[0]
        == 422
    )
    assert (
        access_request(
            secured.app,
            "POST",
            turn_path + "/reject",
            {**body, "expected_business_revision": 2},
            headers,
        )[0]
        == 409
    )
    assert access_request(secured.app, "POST", turn_path + "/reject", body, headers)[0] == 422
    assert (
        access_request(
            secured.app, "POST", turn_path + "/reject", body, bearer("admin-token")
        )[0]
        == 403
    )
    status, response = access_request(
        secured.app,
        "POST",
        base + "/messages",
        {
            "expected_conversation_revision": 1,
            "expected_business_revision": 1,
            "idempotency_key": "http-revise-after-rejection",
            "text": "Propose a different direction without changing the accepted facts.",
        },
        headers,
    )
    assert status == 202, response
    revised_turn = AnalystTurn.model_validate(response)
    with secured.access.authenticated("reader-token"):
        job = app.prepare_generation(conversation.id, revised_turn.id)
    generated = AnalystModelRunner().generate(job, RevisedNameModel())
    with secured.access.authenticated("reader-token"):
        app.complete_generation(conversation.id, revised_turn.id, generated)
    status, response = access_request(
        secured.app,
        "GET",
        base + f"/turns/{revised_turn.id}/proposal",
        headers=headers,
    )
    assert status == 200, response
    revised = Proposal.model_validate(response)
    assert revised.id != rejected.id and revised.status == "pending"
    assert revised.proposed.metadata.name == "Revised discovery"
    assert analyst.modeling.service.get(conversation.business_id) == initial
    assert (
        access_request(
            secured.app,
            "POST",
            base + f"/turns/{revised_turn.id}/complete-generation",
            generated.model_dump(mode="json"),
            headers,
        )[0]
        == 403
    )
