"""Human confirmation and independently signed Gateway admission are distinct HTTP seams."""

import hashlib
import hmac
import json
from uuid import UUID

import pytest
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_conversation_action_confirmation import StartActionScenario
from test_conversation_action_execution import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_execution import (
    action_execution_database as action_execution_database,
)
from test_conversation_action_execution import agent_database as agent_database
from test_conversation_action_execution import conversation_database as conversation_database
from test_conversation_action_execution import database as database
from test_conversation_action_execution import entry_database as entry_database
from test_conversation_action_execution import modeling_database as modeling_database
from test_conversation_action_execution import publication_database as publication_database
from test_conversation_action_execution import routing_database as routing_database
from test_conversation_action_execution import runtime_database as runtime_database
from test_conversation_action_execution import start_action_scenario as start_action_scenario
from test_conversation_action_execution import turn_database as turn_database

from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def action_callback_headers(
    payload: dict[str, object], execution_id: str, trace_id: str
) -> list[tuple[bytes, bytes]]:
    timestamp = "1790200000"
    canonical = "\n".join(
        (
            "platform-dsh-forward/1",
            timestamp,
            "POST",
            "/internal/agent-invocations/execute",
            execution_id,
            trace_id,
            "action",
            hashlib.sha256(json.dumps(payload).encode()).hexdigest(),
        )
    ).encode()
    return [
        (b"x-platform-forward-timestamp", timestamp.encode()),
        (b"x-platform-execution-id", execution_id.encode()),
        (b"x-platform-trace-id", trace_id.encode()),
        (b"x-platform-invocation-mode", b"action"),
        (
            b"x-platform-forward-signature",
            hmac.new(bytes(range(32)), canonical, hashlib.sha256).hexdigest().encode(),
        ),
    ]


def test_http_action_requires_explicit_owner_confirmation_then_signed_forward(
    action_execution_database: str,
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    assert action_execution_database == scenario.dsn
    IdentityService(PostgresIdentityRepository(scenario.dsn)).bind_identity(
        platform_user_id=scenario.source.other.id,
        issuer="https://http.example.test",
        subject="admin",
    )
    authority = scenario.source.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            SyntheticVerifier(),
            authority.authorization,
        )
    )
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn),
        scenario.routing,
        scenario.projection,
    )
    execution = ConversationActionExecution(
        PostgresActionExecutionRepository(scenario.dsn), confirmations
    )
    app.state.conversation_actions = confirmations
    app.state.conversation_action_execution = execution
    app.state.gateway_forward_verifier = GatewayForwardVerifier(
        bytes(range(32)), clock=lambda: 1790200000.0
    )
    scenario.routing.run(scenario.turn.id)
    runtime = scenario.source.services.testing.queries.human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    path = f"/v1/conversations/{scenario.conversation.id}/turns/{scenario.turn.id}/action-offers"
    body: dict[str, object] = {
        "publication_id": str(scenario.publication_id),
        "target": {"kind": "start", "deployment_id": str(scenario.deployment_id)},
        "fields": {str(scenario.source.version.blueprint.fields[0].id): "Explicit HTTP input"},
        "expected_conversation_revision": scenario.conversation.revision,
        "idempotency_key": "http-offer",
    }
    assert access_request(app, "POST", path, body)[0] == 401
    assert access_request(app, "POST", path, body, bearer("reader-token"))[0] == 403
    status, offer = access_request(app, "POST", path, body, bearer("admin-token"))
    assert status == 201 and isinstance(offer, dict)
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    confirm_path = f"/v1/conversation-action-offers/{offer['id']}/confirm"
    confirm: dict[str, object] = {
        "offer_hash": offer["integrity_hash"],
        "expected_conversation_revision": scenario.conversation.revision,
        "idempotency_key": "http-confirm",
    }
    assert access_request(app, "POST", confirm_path, confirm, bearer("admin-token"))[0] == 422
    confirm["confirmed"] = True
    assert access_request(app, "POST", confirm_path, confirm, bearer("reader-token"))[0] == 403
    status, invocation = access_request(app, "POST", confirm_path, confirm, bearer("admin-token"))
    assert status == 201 and isinstance(invocation, dict)
    assert invocation["owner_id"] == str(scenario.source.other.id)
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    for field in ("actor_id", "result", "execution_id", "command_id"):
        assert (
            access_request(
                app, "POST", confirm_path, {**confirm, field: "forged"}, bearer("admin-token")
            )[0]
            == 422
        )
    callback = "/internal/agent-invocations/execute"
    payload = {"invocation_ref": invocation["id"]}
    assert access_request(app, "POST", callback, payload, bearer("admin-token"))[0] == 401
    headers = action_callback_headers(
        payload, str(invocation["execution_id"]), str(invocation["trace_id"])
    )
    status, receipt = access_request(app, "POST", callback, payload, headers)
    assert status == 200 and isinstance(receipt, dict)
    assert receipt["mode"] == "action" and receipt["invocation_ref"] == invocation["id"]
    assert isinstance(receipt["result"], dict) and receipt["result"]["state"] == "pending"
    assert access_request(app, "POST", callback, payload, headers) == (200, receipt)
    assert len(runtime.list_instances()) == len(before[0]) + 1
    link = execution.repository.get(UUID(str(invocation["id"])))
    assert runtime.receipt(link.command_id).state == "pending"
    receipt_path = f"/v1/conversation-action-invocations/{invocation['id']}/receipt"
    assert access_request(app, "GET", receipt_path, headers=bearer("admin-token")) == (200, receipt)
    assert access_request(app, "GET", receipt_path, headers=bearer("reader-token"))[0] == 403
    assert (
        app.openapi()["components"]["schemas"]["ActionConfirmationRequest"]["additionalProperties"]
        is False
    )
