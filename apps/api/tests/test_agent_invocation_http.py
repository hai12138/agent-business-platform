"""Only a correlated authenticated Gateway can execute an admitted Query reference."""

import hashlib
import hmac
import json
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
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_agent_router import SelectPresentedIntent
from test_agent_router_security import make_router_scenario
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.agent.invocations import AgentInvocationService
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.main import create_app
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def callback_headers(
    payload: dict[str, object], execution_id: str, trace_id: str
) -> list[tuple[bytes, bytes]]:
    timestamp = "1790200000"
    body = json.dumps(payload).encode("utf-8")
    canonical = "\n".join(
        (
            "platform-dsh-forward/1",
            timestamp,
            "POST",
            "/internal/agent-invocations/execute",
            execution_id,
            trace_id,
            "query",
            hashlib.sha256(body).hexdigest(),
        )
    ).encode()
    return [
        (b"x-platform-forward-timestamp", timestamp.encode()),
        (b"x-platform-execution-id", execution_id.encode()),
        (b"x-platform-trace-id", trace_id.encode()),
        (b"x-platform-invocation-mode", b"query"),
        (
            b"x-platform-forward-signature",
            hmac.new(bytes(range(32)), canonical, hashlib.sha256).hexdigest().encode(),
        ),
    ]


def test_http_query_prepare_owner_read_and_signed_callback_share_retained_correlation(
    agent_invocation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = make_router_scenario(
        agent_invocation_database, entry_authority, entry_authority.assembly.frozen
    )
    source = scenario.authority.assembly.source
    entry_authority.identities.bind_identity(
        platform_user_id=source.other.id, issuer="https://http.example.test", subject="admin"
    )
    authority = entry_authority.assembly.service.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        )
    )
    turns = ConversationTurns(
        PostgresTurnRepository(agent_invocation_database), scenario.conversations
    )
    turn = turns.send(
        scenario.conversation.id,
        MessageRequest(
            expected_conversation_revision=1, idempotency_key="http-input", text="Find current work"
        ),
        subject=source.other,
        trace_id=uuid4(),
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(agent_invocation_database),
        turns,
        AgentRouter(scenario.conversations, scenario.queries, SelectPresentedIntent()),
        model_evidence="test_adapter",
    )
    response = routing.run(turn.id)
    repository = PostgresAgentInvocationRepository(agent_invocation_database)
    app.state.agent_invocations = AgentInvocationService(repository, routing, scenario.queries)
    app.state.gateway_forward_verifier = GatewayForwardVerifier(
        bytes(range(32)), clock=lambda: 1790200000.0
    )
    path = f"/v1/conversations/{scenario.conversation.id}/turns/{turn.id}/query-invocations"
    request = {
        "publication_id": str(entry_authority.assembly.publication.id),
        "idempotency_key": "http-query-once",
    }
    assert access_request(app, "POST", path, request)[0] == 401
    status, intent = access_request(app, "POST", path, request, bearer("admin-token"))
    assert status == 201 and isinstance(intent, dict)
    assert intent["owner_id"] == str(source.other.id) and intent["response_id"] == str(response.id)
    assert access_request(app, "POST", path, request, bearer("reader-token"))[0] == 403
    for field in ("owner_id", "mode", "result", "confirmed", "execution_id"):
        assert (
            access_request(app, "POST", path, {**request, field: "forged"}, bearer("admin-token"))[
                0
            ]
            == 422
        )
    callback = "/internal/agent-invocations/execute"
    payload = {"invocation_ref": intent["id"]}
    assert access_request(app, "POST", callback, payload)[0] == 401
    assert access_request(app, "POST", callback, payload, bearer("admin-token"))[0] == 401
    headers = callback_headers(payload, str(intent["execution_id"]), str(intent["trace_id"]))
    status, result = access_request(app, "POST", callback, payload, headers)
    assert status == 200 and isinstance(result, dict)
    assert result["invocation_ref"] == intent["id"] and result["mode"] == "query"
    assert result["contract"] == "platform-agent-invocation/1"
    assert access_request(app, "POST", callback, payload, headers) == (200, result)
    receipt_path = f"/v1/agent-invocations/{intent['id']}/receipt"
    assert access_request(app, "GET", receipt_path, headers=bearer("admin-token")) == (200, result)
    assert access_request(app, "GET", receipt_path, headers=bearer("reader-token"))[0] == 403
    retained = repository.receipt(UUID(str(intent["id"])))
    assert retained is not None and retained.model_dump(mode="json") == result
    # A valid transport MAC with the wrong persisted execution correlation is not authority.
    wrong = callback_headers(payload, str(uuid4()), str(intent["trace_id"]))
    assert access_request(app, "POST", callback, payload, wrong)[0] == 409
    assert repository.receipt(UUID(str(intent["id"]))) == retained
    assert (
        app.openapi()["components"]["schemas"]["QueryInvocationRequest"]["additionalProperties"]
        is False
    )
