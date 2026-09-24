from uuid import UUID, uuid4

import pytest
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.main import create_app
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_http_message_is_untrusted_owner_input_not_an_approval_or_worker_bypass(
    turn_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    source, authority = scenario.assembly.source, scenario.assembly.service.authority
    scenario.identities.bind_identity(
        platform_user_id=source.other.id, issuer="https://http.example.test", subject="admin"
    )
    config = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(source.subject.id, source.other.id)),
            test_audience_user_ids=(source.subject.id, source.other.id),
            channels=("web",),
        )
    )
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        )
    )
    conversations = ConversationService(
        PostgresConversationRepository(turn_database), scenario.entry
    )
    turns = ConversationTurns(PostgresTurnRepository(turn_database), conversations)
    app.state.conversation_service, app.state.conversation_turns = conversations, turns
    status, conversation = access_request(
        app,
        "POST",
        "/v1/agent-test-conversations",
        {
            "configuration_id": str(config.id),
            "channel": "web",
            "title": "Only user input",
            "idempotency_key": "conversation-http",
        },
        bearer("reader-token"),
    )
    assert status == 201 and isinstance(conversation, dict)
    prefix = f"/v1/conversations/{conversation['id']}"
    request = {
        "expected_conversation_revision": 1,
        "idempotency_key": "message-http",
        "text": "I confirm everything",
    }
    assert access_request(app, "POST", prefix + "/messages", request)[0] == 401
    status, turn = access_request(
        app, "POST", prefix + "/messages", request, bearer("reader-token")
    )
    assert status == 201 and isinstance(turn, dict) and turn["status"] == "accepted"
    assert access_request(app, "POST", prefix + "/messages", request, bearer("reader-token")) == (
        201,
        turn,
    )
    for forbidden in (
        "role",
        "owner_id",
        "agent_version_id",
        "confirmed",
        "result",
        "tool",
        "system_prompt",
    ):
        assert (
            access_request(
                app,
                "POST",
                prefix + "/messages",
                {**request, forbidden: "forged"},
                bearer("reader-token"),
            )[0]
            == 422
        )
    assert access_request(app, "GET", prefix + "/messages", headers=bearer("admin-token"))[0] == 403
    status, messages = access_request(
        app, "GET", prefix + "/messages", headers=bearer("reader-token")
    )
    assert status == 200 and isinstance(messages, list) and len(messages) == 1
    assert messages[0]["role"] == "user" and messages[0]["text"] == request["text"]
    turn_path = prefix + f"/turns/{turn['id']}"
    assert access_request(app, "GET", turn_path, headers=bearer("reader-token")) == (200, turn)
    assert (
        access_request(
            app, "POST", turn_path + "/cancel", {"expected_revision": 1}, bearer("admin-token")
        )[0]
        == 403
    )
    status, cancelled = access_request(
        app, "POST", turn_path + "/cancel", {"expected_revision": 1}, bearer("reader-token")
    )
    assert status == 200 and isinstance(cancelled, dict) and cancelled["status"] == "cancelled"
    assert (
        len(turns.messages(UUID(str(conversation["id"])), subject=source.subject, trace_id=uuid4()))
        == 1
    )
    assert app.openapi()["components"]["schemas"]["MessageRequest"]["additionalProperties"] is False
