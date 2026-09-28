"""Ordinary Conversation routing uses current availability, never candidate-test authority."""

from uuid import uuid4

import pytest
from agent_platform_api.agent.availability import AgentRuntimeAvailability
from agent_platform_api.agent.availability_domain import AgentRuntimeDeployRequest
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.entry import AgentEntryService
from agent_platform_api.agent.publication import QueryInput
from agent_platform_api.agent.runtime_interaction import ConversationInteractionService
from agent_platform_api.agent.runtime_worker import ConversationRuntimeWorker
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.agent_availability_migrations import (
    AgentAvailabilityMigrationRunner,
)
from agent_platform_api.persistence.agent_availability_repository import (
    PostgresAgentAvailabilityRepository,
)
from agent_platform_api.persistence.conversation_repository import (
    PostgresConversationRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocations import (
    agent_invocation_database as agent_invocation_database,
)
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
from test_platform_integration import (
    installed_forwarding_gateway as installed_forwarding_gateway,
)
from test_runtime_postgres import runtime_database as runtime_database

pytestmark = pytest.mark.integration


def test_ordinary_message_is_routed_by_worker_and_read_as_owner_bound_interaction_without_effects(
    agent_runtime_evidence_database: str, live_agent_runtime_test: LiveAgentRuntimeTest
) -> None:
    live = live_agent_runtime_test
    authority = live.scenario.authority
    source, version = authority.assembly.source, authority.assembly.frozen
    owner = source.other
    configuration = authority.administration.repository.get(live.claim.configuration_id)
    # This is actual pinned Gateway delivery, not a fabricated result/coverage row.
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
        manager_assignment = next(
            item
            for item in authority.platform_roles.list_user_assignments(owner.id)
            if item.role_id == authority.manager_id
        )
        authority.platform_roles.revoke_assignment(authority.manager_id, manager_assignment.id)
        entry = AgentEntryService(authority.administration, availability)
        with pytest.raises(AccessDeniedError):
            entry.require_test_entry(configuration.id, "web", subject=owner, trace_id=uuid4())
        conversations = ConversationService(
            PostgresConversationRepository(agent_runtime_evidence_database), entry
        )
        conversation = conversations.create(
            ConversationRequest(
                configuration_id=configuration.id,
                channel="web",
                title="Ordinary current work",
                idempotency_key="ordinary-runtime-conversation",
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        assert conversation.mode == "runtime"
        turns = ConversationTurns(
            PostgresTurnRepository(agent_runtime_evidence_database), conversations
        )
        turn = turns.send(
            conversation.id,
            MessageRequest(
                expected_conversation_revision=conversation.revision,
                idempotency_key="ordinary-runtime-message",
                text="Show my current work. These words do not confirm an Action.",
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        assert turn.status == "accepted"
        runtime = live.scenario.queries.queries.human.runtime
        original_facts = (
            runtime.list_instances(),
            runtime.pending_commands(),
            runtime.outbox(),
        )
        evidence_events = live.testing.repository.events(live.claim.id)
        routing_repository = PostgresRoutingRepository(agent_runtime_evidence_database)
        worker = ConversationRuntimeWorker(
            routing_repository, turns, live.scenario.queries, live.policies
        )
        interactions = ConversationInteractionService(
            routing_repository, turns, live.scenario.queries, live.policies
        )

        responses = worker.run_once(limit=10)

        assert len(responses) == 1
        response = responses[0]
        assert response.turn_id == turn.id and response.conversation_id == conversation.id
        assert response.owner_id == owner.id and response.business_effect == "none"
        assert response.decision.outcome == "single_match"
        assert not response.decision.requires_confirmation
        interaction = interactions.get(conversation.id, turn.id, subject=owner, trace_id=uuid4())
        assert interaction.response == response
        assert len(interaction.choices) == 1
        choice = interaction.choices[0]
        assert choice.capability.reference == version.capabilities[0]
        assert choice.capability.kind == "Query"
        assert choice.projections == (
            live.scenario.queries.query(
                version.capabilities[0].publication_id,
                QueryInput(),
                subject=owner,
                trace_id=uuid4(),
            ),
        )
        wire = interaction.model_dump(mode="json")
        assert set(wire) == {"response", "choices"}
        assert set(wire["choices"][0]) == {"capability", "projections"}
        assert version.configuration.instruction not in interaction.model_dump_json()
        with pytest.raises(AccessDeniedError):
            interactions.get(conversation.id, turn.id, subject=source.subject, trace_id=uuid4())
        assert turns.get(conversation.id, turn.id, subject=owner, trace_id=uuid4()).status == (
            "completed"
        )
        assert worker.run(turn.id) == response
        assert worker.run_once(limit=10) == ()
        assert len(live.model.contexts) == 2  # One TEST attempt plus one ordinary routing attempt.
        assert len(live.forwarded) == 1  # Normal routing has not dispatched another invocation.
        assert (
            runtime.list_instances(),
            runtime.pending_commands(),
            runtime.outbox(),
        ) == (original_facts)
        assert live.testing.repository.result(live.claim.id) == result
        assert live.testing.repository.events(live.claim.id) == evidence_events
    finally:
        runner.down()
