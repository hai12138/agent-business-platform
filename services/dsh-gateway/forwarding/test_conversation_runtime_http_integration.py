"""Normal Human HTTP messages and readback; the worker is not an HTTP command."""

from collections.abc import Iterator
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from agent_platform_api.agent.availability import AgentRuntimeAvailability
from agent_platform_api.agent.availability_domain import (
    AgentRuntimeDeployRequest,
    AgentRuntimeDisableRequest,
)
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.entry import AgentEntryService
from agent_platform_api.agent.runtime_interaction import ConversationInteractionService
from agent_platform_api.agent.runtime_worker import ConversationRuntimeWorker
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.main import create_app
from agent_platform_api.persistence.agent_availability_migrations import (
    AgentAvailabilityMigrationRunner,
)
from agent_platform_api.persistence.agent_availability_repository import (
    PostgresAgentAvailabilityRepository,
)
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from fastapi import FastAPI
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
from test_agent_runtime_evidence_integration import LiveAgentRuntimeTest
from test_agent_runtime_evidence_integration import (
    live_agent_runtime_test as live_agent_runtime_test,
)
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_platform_integration import installed_forwarding_gateway as installed_forwarding_gateway
from test_runtime_postgres import runtime_database as runtime_database

pytestmark = pytest.mark.integration


@dataclass(frozen=True)
class OrdinaryRuntimeHttp:
    app: FastAPI
    live: LiveAgentRuntimeTest
    conversations: ConversationService
    turns: ConversationTurns
    worker: ConversationRuntimeWorker
    interactions: ConversationInteractionService
    availability: AgentRuntimeAvailability


@pytest.fixture
def ordinary_runtime_http(
    agent_runtime_evidence_database: str, live_agent_runtime_test: LiveAgentRuntimeTest
) -> Iterator[OrdinaryRuntimeHttp]:
    live = live_agent_runtime_test
    authority = live.scenario.authority
    source = authority.assembly.source
    owner = source.other
    configuration = authority.administration.repository.get(live.claim.configuration_id)
    result = live.worker.run(live.claim.id)
    assert result.coverage.kind == "selected_query" and len(live.forwarded) == 1
    runner = AgentAvailabilityMigrationRunner(agent_runtime_evidence_database)
    runner.up()
    try:
        availability = AgentRuntimeAvailability(
            PostgresAgentAvailabilityRepository(agent_runtime_evidence_database),
            authority.administration,
            live.testing.repository,
            live.worker.invocations.repository,
            live.scenario.queries.publications,
            live.policies,
        )
        availability.deploy(
            configuration.id,
            AgentRuntimeDeployRequest(
                expected_configuration_revision=configuration.revision,
                expected_availability_revision=0,
                result_id=result.id,
            ),
            subject=source.subject,
            trace_id=uuid4(),
        )
        assignment = next(
            item
            for item in authority.platform_roles.list_user_assignments(owner.id)
            if item.role_id == authority.manager_id
        )
        authority.platform_roles.revoke_assignment(authority.manager_id, assignment.id)
        entry = AgentEntryService(authority.administration, availability)
        with pytest.raises(AccessDeniedError):
            entry.require_test_entry(configuration.id, "web", subject=owner, trace_id=uuid4())
        conversations = ConversationService(
            PostgresConversationRepository(agent_runtime_evidence_database), entry
        )
        turns = ConversationTurns(
            PostgresTurnRepository(agent_runtime_evidence_database), conversations
        )
        repository = PostgresRoutingRepository(agent_runtime_evidence_database)
        worker = ConversationRuntimeWorker(repository, turns, live.scenario.queries, live.policies)
        interactions = ConversationInteractionService(
            repository, turns, live.scenario.queries, live.policies
        )
        authority.identities.bind_identity(
            platform_user_id=owner.id, issuer="https://http.example.test", subject="admin"
        )
        access_authority = authority.assembly.service.authority
        app = create_app(
            access_application=AccessApplication(
                access_authority.repository,
                access_authority.directory,
                SyntheticVerifier(),
                access_authority.authorization,
            )
        )
        app.state.conversation_service = conversations
        app.state.conversation_turns = turns
        app.state.conversation_interactions = interactions
        yield OrdinaryRuntimeHttp(
            app, live, conversations, turns, worker, interactions, availability
        )
    finally:
        runner.down()


def test_http_ordinary_message_readback_is_current_owner_only_without_worker_or_confirmation(
    ordinary_runtime_http: OrdinaryRuntimeHttp,
) -> None:
    scenario = ordinary_runtime_http
    app, live = scenario.app, scenario.live
    owner = live.scenario.authority.assembly.source.other
    headers = bearer("admin-token")  # Synthetic token label grants no TEST administration.
    status, conversation = access_request(
        app,
        "POST",
        "/v1/conversations",
        {
            "configuration_id": str(live.claim.configuration_id),
            "channel": "web",
            "title": "Ordinary Human request",
            "idempotency_key": "ordinary-http-conversation",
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
            "idempotency_key": "ordinary-http-message",
            "text": "Show my current work; these words cannot confirm an Action.",
        },
        headers,
    )
    assert status == 201 and isinstance(turn, dict) and turn["status"] == "accepted"
    assert len(live.model.contexts) == 1  # HTTP did not call a model.
    response = scenario.worker.run_once(limit=10)[0]
    path = prefix + f"/turns/{turn['id']}/interaction"
    expected = scenario.interactions.get(
        UUID(str(conversation["id"])), UUID(str(turn["id"])), subject=owner, trace_id=uuid4()
    )
    runtime = live.scenario.queries.queries.human.runtime
    facts = runtime.list_instances(), runtime.pending_commands(), runtime.outbox()

    assert access_request(app, "GET", path)[0] == 401
    assert access_request(app, "GET", path, headers=headers) == (
        200,
        expected.model_dump(mode="json"),
    )
    assert expected.response == response
    assert access_request(app, "GET", path, headers=bearer("reader-token"))[0] == 403
    assert access_request(app, "POST", path, {"confirmed": True}, headers)[0] == 403
    assert (
        access_request(
            app, "POST", prefix + f"/turns/{turn['id']}/run", {"result": "forged"}, headers
        )[0]
        == 403
    )
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == facts
    assert len(live.model.contexts) == 2 and len(live.forwarded) == 1
    schema = app.openapi()["components"]["schemas"]["ConversationInteraction"]
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == {"response", "choices"}


def test_disabled_availability_denies_completed_interaction_without_erasing_or_redispatching(
    ordinary_runtime_http: OrdinaryRuntimeHttp,
) -> None:
    scenario = ordinary_runtime_http
    live = scenario.live
    source = live.scenario.authority.assembly.source
    owner = source.other
    conversation = scenario.conversations.create(
        ConversationRequest(
            configuration_id=live.claim.configuration_id,
            channel="web",
            title="Retained ordinary response",
            idempotency_key="runtime-disable-conversation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    turn = scenario.turns.send(
        conversation.id,
        MessageRequest(
            expected_conversation_revision=conversation.revision,
            idempotency_key="runtime-disable-turn",
            text="Show my current work",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    response = scenario.worker.run_once(limit=10)[0]
    path = f"/v1/conversations/{conversation.id}/turns/{turn.id}/interaction"
    headers = bearer("admin-token")
    assert access_request(scenario.app, "GET", path, headers=headers)[0] == 200
    history = scenario.turns.repository.history(turn.id)
    events = scenario.turns.repository.events(turn.id)
    evidence_events = live.testing.repository.events(live.claim.id)
    runtime = live.scenario.queries.queries.human.runtime
    facts = runtime.list_instances(), runtime.pending_commands(), runtime.outbox()
    deployed = scenario.availability.repository.find(conversation.configuration_id)
    assert deployed is not None and deployed.enabled

    disabled = scenario.availability.disable(
        conversation.configuration_id,
        AgentRuntimeDisableRequest(expected_availability_revision=deployed.revision),
        subject=source.subject,
        trace_id=uuid4(),
    )

    assert not disabled.enabled
    assert access_request(scenario.app, "GET", path, headers=headers)[0] == 403
    with pytest.raises(AccessDeniedError):
        scenario.worker.run(turn.id)
    assert scenario.interactions.repository.response(turn.id) == response
    assert scenario.turns.repository.history(turn.id) == history
    assert scenario.turns.repository.events(turn.id) == events
    assert scenario.conversations.repository.get(conversation.id) == conversation
    assert live.testing.repository.events(live.claim.id) == evidence_events
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == facts
    assert len(live.model.contexts) == 2 and len(live.forwarded) == 1
