"""Current authority remains required for model text and immutable historical responses."""

from uuid import UUID, uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_router_security import RecordingIntent, RouterScenario, make_router_scenario
from test_agent_router_security import multi_routing as multi_routing
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.context import LayeredContext
from agent_platform_api.agent.router import AgentRouter, IntentClassification
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_clarification_without_selected_choices_cannot_reveal_revoked_context_from_history(
    routing_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = make_router_scenario(
        routing_database, entry_authority, entry_authority.assembly.frozen
    )
    source, owner = entry_authority.assembly.source, entry_authority.assembly.source.other
    turns = ConversationTurns(PostgresTurnRepository(routing_database), scenario.conversations)
    turn = turns.send(
        scenario.conversation.id,
        MessageRequest(
            expected_conversation_revision=1,
            idempotency_key="clarification-history",
            text="Which current capability can help?",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    model = RecordingIntent(
        IntentClassification(clarification="Do you mean the capability described in this context?")
    )
    repository = PostgresRoutingRepository(routing_database)
    service = ConversationRouting(
        repository,
        turns,
        AgentRouter(scenario.conversations, scenario.queries, model),
        model_evidence="test_adapter",
    )
    response = service.run(turn.id)
    assert response.decision.outcome == "clarification_required"
    assert response.decision.choices == () and response.decision.clarification is not None
    assert len(model.contexts) == 1 and len(model.contexts[0].layers[2].items) == 1
    claim = repository.claim_for_turn(turn.id)
    assert claim is not None and len(claim.allowed) == 1
    history = turns.repository.history(turn.id)
    assignment = next(
        item
        for item in entry_authority.business_roles.list_user_assignments(owner.id)
        if item.role_id == source.role_id
    )
    entry_authority.business_roles.revoke_assignment(source.role_id, assignment.id)

    with pytest.raises(AccessDeniedError):
        service.get(scenario.conversation.id, turn.id, subject=owner, trace_id=uuid4())
    with pytest.raises(AccessDeniedError):
        service.run(turn.id)
    assert len(model.contexts) == 1
    assert repository.response(turn.id) == response
    assert repository.claim_for_turn(turn.id) == claim
    assert turns.repository.history(turn.id) == history


def test_model_clarification_cannot_echo_a_candidate_revoked_during_model_latency(
    routing_database: str, multi_routing: tuple[RouterScenario, tuple[UUID, ...]]
) -> None:
    scenario, publications = multi_routing
    source = scenario.authority.assembly.source
    turns = ConversationTurns(PostgresTurnRepository(routing_database), scenario.conversations)
    turn = turns.send(
        scenario.conversation.id,
        MessageRequest(
            expected_conversation_revision=1,
            idempotency_key="clarification-race",
            text="Help select a current capability",
        ),
        subject=source.other,
        trace_id=uuid4(),
    )

    class RevokedContextIntent:
        def classify(self, context: LayeredContext) -> IntentClassification:
            require_standalone_dispatch()
            assert tuple(item.reference.publication_id for item in context.layers[2].items) == (
                publications[0],
                publications[1],
            )
            source.services.publications.disable(
                publications[0], subject=source.subject, trace_id=uuid4()
            )
            return IntentClassification(
                clarification=f"Choose the now-hidden capability {context.layers[2].items[0].name}"
            )

    repository = PostgresRoutingRepository(routing_database)
    service = ConversationRouting(
        repository,
        turns,
        AgentRouter(scenario.conversations, scenario.queries, RevokedContextIntent()),
        model_evidence="test_adapter",
    )
    response = service.run(turn.id)
    assert response.decision.outcome == "no_match"
    assert response.decision.choices == () and response.decision.clarification is None
    assert response.text == "当前没有匹配的可用能力，请补充你的需求。"
    assert repository.response(turn.id) == response
    assert (
        source.services.publications.resolve_available(publications[1]).declaration.name
        == "Unfamiliar query 0"
    )
