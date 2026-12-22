from uuid import uuid4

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
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.main import create_app
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_conversation_http_has_no_actor_nomination_or_runtime_to_test_fallback(
    conversation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    source = scenario.assembly.source
    authority = scenario.assembly.service.authority
    scenario.identities.bind_identity(
        platform_user_id=source.other.id, issuer="https://http.example.test", subject="admin"
    )
    config = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(source.subject.id, source.other.id)),
            test_audience_user_ids=(source.subject.id, source.other.id),
            channels=("web", "h5"),
        )
    )
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            SyntheticVerifier(),
            authority.authorization,
        )
    )
    service = ConversationService(
        PostgresConversationRepository(conversation_database), scenario.entry
    )
    app.state.conversation_service = service
    request = {
        "configuration_id": str(config.id),
        "channel": "web",
        "title": "Only my conversation",
        "idempotency_key": "http-conversation",
    }
    assert access_request(app, "POST", "/v1/conversations", request)[0] == 401
    assert (
        access_request(app, "POST", "/v1/conversations", request, bearer("reader-token"))[0] == 403
    )
    assert service.list_owned(subject=source.subject, trace_id=uuid4()) == ()
    status, created = access_request(
        app, "POST", "/v1/agent-test-conversations", request, bearer("reader-token")
    )
    assert status == 201 and isinstance(created, dict)
    assert created["owner_id"] == str(source.subject.id) and created["mode"] == "candidate_test"
    identifier = created["id"]
    for forbidden in (
        "actor_id",
        "owner_id",
        "mode",
        "agent_version_id",
        "passed",
        "system_prompt",
    ):
        assert (
            access_request(
                app,
                "POST",
                "/v1/agent-test-conversations",
                {**request, forbidden: "forged"},
                bearer("reader-token"),
            )[0]
            == 422
        )
    assert access_request(
        app, "GET", f"/v1/conversations/{identifier}", headers=bearer("reader-token")
    ) == (200, created)
    assert (
        access_request(
            app, "GET", f"/v1/conversations/{identifier}", headers=bearer("admin-token")
        )[0]
        == 403
    )
    assert access_request(app, "GET", "/v1/conversations", headers=bearer("admin-token")) == (
        200,
        [],
    )
    assert (
        access_request(
            app,
            "POST",
            f"/v1/conversations/{identifier}/archive",
            {"expected_revision": 1},
            bearer("admin-token"),
        )[0]
        == 403
    )
    status, archived = access_request(
        app,
        "POST",
        f"/v1/conversations/{identifier}/archive",
        {"expected_revision": 1},
        bearer("reader-token"),
    )
    assert status == 200 and isinstance(archived, dict) and archived["status"] == "archived"
    assert access_request(app, "GET", "/v1/conversations", headers=bearer("reader-token")) == (
        200,
        [],
    )
    assert access_request(
        app, "GET", f"/v1/conversations/{identifier}/revisions", headers=bearer("reader-token")
    ) == (200, [created, archived])
    assert (
        app.openapi()["components"]["schemas"]["ConversationRequest"]["additionalProperties"]
        is False
    )


def test_the_list_route_passes_the_channel_filter_to_the_service() -> None:
    from unittest.mock import Mock

    from agent_platform_api.agent.conversation_api import list_owned

    service, actor = Mock(), Mock()
    service.list_owned.return_value = ()
    list_owned(service, actor, channel=["web", "h5"], order="newest")
    assert service.list_owned.call_args.kwargs["channels"] == ("web", "h5")
    assert service.list_owned.call_args.kwargs["newest"] is True
    list_owned(service, actor)
    assert service.list_owned.call_args.kwargs["channels"] is None
