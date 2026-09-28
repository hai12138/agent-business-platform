"""Only the current owner can cancel or archive through bounded Human HTTP commands."""

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_lifecycle import analyst_lifecycle_database as analyst_lifecycle_database
from test_analyst_service import analyst_database as analyst_database
from test_analyst_service import grant_modeling
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import AnalystConversation, AnalystTurn
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_verified_owner_can_cancel_and_archive_without_erasing_business_or_turn_history(
    analyst_lifecycle_database: str,
    secured: SecuredHttp,
) -> None:
    modeling = ModelingService(
        PostgresBusinessRepository(analyst_lifecycle_database),
        catalog=PostgresModelingResourceCatalog(analyst_lifecycle_database),
    )
    repository = PostgresAnalystRepository(analyst_lifecycle_database)
    analyst = AnalystApplication(ModelingApplication(secured.access, modeling), repository)
    secured.app.state.analyst_application = analyst
    grant_modeling(secured)
    base = "/v1/analyst-conversations"
    status, body = access_request(
        secured.app,
        "POST",
        base,
        {
            "name": "Owner lifecycle",
            "goal": "Discover a new workflow",
            "channel": "h5",
            "idempotency_key": "lifecycle-http",
        },
        bearer("reader-token"),
    )
    assert status == 201
    conversation = AnalystConversation.model_validate(body)
    base += f"/{conversation.id}"
    message = {
        "expected_conversation_revision": 1,
        "expected_business_revision": 1,
        "idempotency_key": "first-message",
        "text": "Capture a reference and request review",
    }
    status, body = access_request(
        secured.app, "POST", base + "/messages", message, bearer("reader-token")
    )
    assert status == 202
    turn = AnalystTurn.model_validate(body)
    before = modeling.get(conversation.business_id)
    retained_messages = repository.messages(conversation.id)
    cancel_path = base + f"/turns/{turn.id}/cancel"
    cancel = {"expected_conversation_revision": 1, "expected_turn_revision": 1}
    assert access_request(secured.app, "POST", cancel_path, cancel)[0] == 401
    assert access_request(secured.app, "POST", cancel_path, cancel, bearer("admin-token"))[0] == 403
    assert (
        access_request(
            secured.app,
            "POST",
            cancel_path,
            {**cancel, "actor_id": str(secured.reader_id)},
            bearer("reader-token"),
        )[0]
        == 422
    )
    status, body = access_request(secured.app, "POST", cancel_path, cancel, bearer("reader-token"))
    assert status == 200, body
    cancelled = AnalystTurn.model_validate(body)
    assert cancelled.id == turn.id and cancelled.status == "cancelled" and cancelled.revision == 2
    archive = {"expected_conversation_revision": 1}
    assert access_request(secured.app, "POST", base + "/archive", archive)[0] == 401
    assert (
        access_request(secured.app, "POST", base + "/archive", archive, bearer("admin-token"))[0]
        == 403
    )
    assert (
        access_request(
            secured.app,
            "POST",
            base + "/archive",
            {**archive, "status": "active"},
            bearer("reader-token"),
        )[0]
        == 422
    )
    status, body = access_request(
        secured.app, "POST", base + "/archive", archive, bearer("reader-token")
    )
    assert status == 200, body
    archived = AnalystConversation.model_validate(body)
    assert (
        archived.id == conversation.id and archived.status == "archived" and archived.revision == 2
    )
    assert access_request(secured.app, "GET", base, headers=bearer("reader-token")) == (
        200,
        archived.model_dump(mode="json"),
    )
    assert (
        access_request(secured.app, "POST", base + "/archive", archive, bearer("reader-token"))
        == (422, {"code": "analyst_conversation_revision_conflict"})
    )
    assert (
        access_request(
            secured.app,
            "POST",
            base + "/messages",
            {**message, "expected_conversation_revision": 2, "idempotency_key": "after-archive"},
            bearer("reader-token"),
        )
        == (422, {"code": "analyst_conversation_not_active"})
    )
    assert modeling.get(conversation.business_id) == before
    assert repository.messages(conversation.id) == retained_messages
    assert repository.turn(conversation.id, turn.id) == cancelled
    assert (
        access_request(
            secured.app, "POST", base + f"/turns/{turn.id}/fail", {}, bearer("reader-token")
        )[0]
        == 403
    )
