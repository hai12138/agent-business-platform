from uuid import uuid4

import psycopg
import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_security import AnalystScenario
from test_analyst_security import analyst as analyst
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.domain import AnalystConfirmationRequest
from agent_platform_api.business.version import snapshot_hash

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_repository_rejects_conversation_owner_forged_against_s2_business(
    analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    request = analyst.conversation.request.model_copy(update={"idempotency_key": "forged-owner"})
    forged = analyst.conversation.model_copy(
        update={
            "id": uuid4(),
            "owner_id": secured.admin_id,
            "request": request,
            "request_hash": snapshot_hash(request.model_dump(mode="json")),
        }
    )
    with pytest.raises(psycopg.IntegrityError):
        analyst.repository.create(forged)
    assert analyst.repository.existing(secured.admin_id, "forged-owner") is None
    assert analyst.repository.get(analyst.conversation.id) == analyst.conversation
    assert (
        analyst.modeling.service.get(analyst.conversation.business_id).owner_id == secured.reader_id
    )


@pytest.mark.parametrize("field", ["proposal_id", "expected_conversation_revision"])
def test_repository_rejects_confirmation_request_that_disagrees_with_retained_source(
    analyst: AnalystScenario, secured: SecuredHttp, field: str
) -> None:
    conversation, turn = analyst.conversation, analyst.turn
    with secured.access.authenticated("reader-token"):
        analyst.app.complete_generation(conversation.id, turn.id, analyst.result)
        proposal = analyst.app.get_proposal(conversation.id, turn.id)
        original = analyst.app.confirm(
            conversation.id,
            turn.id,
            AnalystConfirmationRequest(
                proposal_id=proposal.id,
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="original-confirmation",
            ),
        )
    events = analyst.repository.events(conversation.id)
    business = analyst.modeling.service.get(conversation.business_id)
    request = original.request.model_copy(
        update={
            "idempotency_key": f"forged-{field}",
            field: uuid4() if field == "proposal_id" else 2,
        }
    )
    forged = original.model_copy(
        update={
            "id": uuid4(),
            "request": request,
            "request_hash": snapshot_hash(
                {"turn_id": str(turn.id), "request": request.model_dump(mode="json")}
            ),
        }
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        analyst.repository.confirm(forged)
    assert analyst.repository.confirmation(conversation.id, request.idempotency_key) is None
    assert (
        analyst.repository.confirmation(conversation.id, original.request.idempotency_key)
        == original
    )
    assert analyst.repository.events(conversation.id) == events
    assert analyst.modeling.service.get(conversation.business_id) == business
