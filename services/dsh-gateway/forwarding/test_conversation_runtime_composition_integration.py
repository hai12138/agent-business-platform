"""The opt-in normal Runtime graph shares exact policy and public services without enabling it."""

from uuid import UUID, uuid4

import pytest
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelPolicies
from agent_platform_api.agent.runtime_composition import build_agent_runtime_services
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.main import create_app
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_agent_runtime_evidence import (
    agent_runtime_evidence_database as agent_runtime_evidence_database,
)
from test_agent_runtime_evidence_integration import (
    live_agent_runtime_test as live_agent_runtime_test,
)
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_runtime_http_integration import OrdinaryRuntimeHttp
from test_conversation_runtime_http_integration import (
    ordinary_runtime_http as ordinary_runtime_http,
)
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_platform_integration import installed_forwarding_gateway as installed_forwarding_gateway
from test_runtime_postgres import runtime_database as runtime_database

pytestmark = pytest.mark.integration


def test_explicit_runtime_composition_keeps_http_worker_and_query_preparation_on_one_current_graph(
    agent_runtime_evidence_database: str, ordinary_runtime_http: OrdinaryRuntimeHttp
) -> None:
    previous = ordinary_runtime_http
    live, app = previous.live, previous.app
    authority = live.scenario.authority
    source, owner = authority.assembly.source, authority.assembly.source.other
    configuration = authority.administration.repository.get(live.claim.configuration_id)
    runtime = live.scenario.queries.queries.human.runtime
    facts = runtime.list_instances(), runtime.pending_commands(), runtime.outbox()
    configuration_history = authority.administration.repository.history(configuration.id)
    availability_history = previous.availability.repository.history(configuration.id)
    evidence_events = live.testing.repository.events(live.claim.id)
    policies_before = source.access.policy_snapshot()
    assert len(live.model.contexts) == len(live.forwarded) == 1

    services = build_agent_runtime_services(
        agent_runtime_evidence_database, source.services, authority.administration, live.policies
    )

    assert authority.administration.repository.history(configuration.id) == configuration_history
    assert previous.availability.repository.history(configuration.id) == availability_history
    assert live.testing.repository.events(live.claim.id) == evidence_events
    assert source.access.policy_snapshot() == policies_before
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == facts
    assert len(live.model.contexts) == len(live.forwarded) == 1
    assert (
        services.entry.require_entry(configuration.id, "web", subject=owner, trace_id=uuid4()).mode
        == "runtime"
    )
    app.state.conversation_service = services.conversations
    app.state.conversation_turns = services.turns
    app.state.conversation_interactions = services.interactions
    app.state.agent_invocations = services.invocations
    headers = bearer("admin-token")
    status, conversation = access_request(
        app,
        "POST",
        "/v1/conversations",
        {
            "configuration_id": str(configuration.id),
            "channel": "web",
            "title": "One explicitly configured Runtime graph",
            "idempotency_key": "composed-runtime-conversation",
        },
        headers,
    )
    assert status == 201 and isinstance(conversation, dict) and conversation["mode"] == "runtime"
    prefix = f"/v1/conversations/{conversation['id']}"
    status, turn = access_request(
        app,
        "POST",
        prefix + "/messages",
        {
            "expected_conversation_revision": 1,
            "idempotency_key": "composed-runtime-message",
            "text": "Show the work currently visible to me.",
        },
        headers,
    )
    assert status == 201 and isinstance(turn, dict) and turn["status"] == "accepted"
    response = services.worker.run_once(limit=10)[0]
    assert response.owner_id == owner.id and response.turn_id == UUID(str(turn["id"]))
    path = prefix + f"/turns/{turn['id']}"
    status, interaction = access_request(app, "GET", path + "/interaction", headers=headers)
    assert status == 200 and isinstance(interaction, dict)
    assert interaction["response"] == response.model_dump(mode="json")
    status, invocation = access_request(
        app,
        "POST",
        path + "/query-invocations",
        {
            "publication_id": str(authority.assembly.publication.id),
            "idempotency_key": "composed-query-intent-only",
        },
        headers,
    )
    assert status == 201 and isinstance(invocation, dict)
    stored = services.invocations.repository.get(UUID(str(invocation["id"])))
    assert stored.owner_id == owner.id and stored.response_id == response.id
    assert stored.mode == "query"
    assert services.invocations.repository.receipt(stored.id) is None
    assert services.worker.run_once(limit=10) == ()
    assert len(live.model.contexts) == 2 and len(live.forwarded) == 1
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == facts
    # Missing exact operator bindings do not silently inherit the prior graph's model.
    unconfigured = build_agent_runtime_services(
        agent_runtime_evidence_database,
        source.services,
        authority.administration,
        AgentTestModelPolicies(()),
    )
    with pytest.raises(AgentError, match="agent_model_policy_unresolved"):
        unconfigured.entry.require_entry(configuration.id, "web", subject=owner, trace_id=uuid4())
    assert previous.availability.repository.history(configuration.id) == availability_history
    assert live.testing.repository.events(live.claim.id) == evidence_events
    assert source.access.policy_snapshot() == policies_before


def test_create_app_installs_only_an_explicit_authenticated_runtime_graph_without_gateway_keys(
    agent_runtime_evidence_database: str, ordinary_runtime_http: OrdinaryRuntimeHttp
) -> None:
    live = ordinary_runtime_http.live
    authority = live.scenario.authority
    source, owner = authority.assembly.source, authority.assembly.source.other
    services = build_agent_runtime_services(
        agent_runtime_evidence_database, source.services, authority.administration, live.policies
    )
    access_authority = authority.assembly.service.authority
    access = AccessApplication(
        access_authority.repository,
        access_authority.directory,
        SyntheticVerifier(),
        access_authority.authorization,
    )
    runtime = live.scenario.queries.queries.human.runtime
    facts = runtime.list_instances(), runtime.pending_commands(), runtime.outbox()

    app = create_app(access_application=access, agent_runtime_services=services)

    headers = bearer("admin-token")
    status, conversation = access_request(
        app,
        "POST",
        "/v1/conversations",
        {
            "configuration_id": str(live.claim.configuration_id),
            "channel": "web",
            "title": "Explicit ordinary Runtime application",
            "idempotency_key": "explicit-app-conversation",
        },
        headers,
    )
    assert status == 201 and isinstance(conversation, dict)
    assert conversation["mode"] == "runtime" and conversation["owner_id"] == str(owner.id)
    prefix = f"/v1/conversations/{conversation['id']}"
    status, turn = access_request(
        app,
        "POST",
        prefix + "/messages",
        {
            "expected_conversation_revision": 1,
            "idempotency_key": "explicit-app-message",
            "text": "Show my current work without confirming any action.",
        },
        headers,
    )
    assert status == 201 and isinstance(turn, dict) and turn["status"] == "accepted"
    assert len(live.model.contexts) == 1
    # The configured graph exposes a standalone operator worker, not a public HTTP worker.
    responses = app.state.agent_runtime_services.worker.run_once(limit=10)
    assert len(responses) == 1 and responses[0].turn_id == UUID(str(turn["id"]))
    status, interaction = access_request(
        app, "GET", prefix + f"/turns/{turn['id']}/interaction", headers=headers
    )
    assert status == 200 and isinstance(interaction, dict)
    assert interaction["response"] == responses[0].model_dump(mode="json")
    assert (
        access_request(
            app,
            "POST",
            "/internal/agent-invocations/execute",
            {"invocation_ref": str(uuid4())},
        )[0]
        == 503
    )
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == facts
    assert len(live.model.contexts) == 2 and len(live.forwarded) == 1
    # Operator injection cannot install authenticated Runtime services without access wiring.
    with pytest.raises(ValueError):
        create_app(agent_runtime_services=services)
