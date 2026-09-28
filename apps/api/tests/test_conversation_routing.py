"""A durable routing response attempt is not a Business execution or Human confirmation."""

from collections.abc import Iterator
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN, validated_test_dsn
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

from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.context import LayeredContext
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.router import AgentRouter, IntentClassification
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.routing_migrations import RoutingMigrationRunner
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def routing_database(turn_database: str) -> Iterator[str]:  # noqa: F811
    runner = RoutingMigrationRunner(turn_database)
    runner.up()
    try:
        yield turn_database
    finally:
        # Populated routing cannot operationally roll back into an accepted-only lifecycle.
        # Dispose only this validated isolated fixture's new children; parent turn fixture
        # removes its own tables. Unknown downstream references still block (no CASCADE).
        assert DSN is not None
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "DROP TRIGGER IF EXISTS routing_turn_completion ON platform_conversation.turns"
            )
            connection.execute("DROP TABLE IF EXISTS platform_conversation.assistant_responses")
            connection.execute("DROP TABLE IF EXISTS platform_conversation.routing_claims")
            connection.execute("DROP FUNCTION IF EXISTS platform_conversation.routing_turn_guard()")
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_conversation.routing_claim_guard()"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_conversation.routing_response_guard()"
            )


class DurableClaimIntent:
    """Explicit local model Port fixture; not real-model quality or production evidence."""

    def __init__(
        self, repository: PostgresRoutingRepository, turns: PostgresTurnRepository, turn_id: UUID
    ) -> None:
        self.repository, self.turns, self.turn_id = repository, turns, turn_id
        self.requests = 0

    def classify(self, context: LayeredContext) -> IntentClassification:
        require_standalone_dispatch()
        self.requests += 1
        claim = self.repository.claim_for_turn(self.turn_id)
        assert claim is not None and claim.evidence_kind == "test_adapter"
        assert self.turns.get(self.turn_id).status == "routing"
        return IntentClassification(
            matching_publication_ids=tuple(
                item.reference.publication_id for item in context.layers[2].items
            )
        )


def test_accepted_turn_has_one_durable_owner_bound_routing_response_without_business_effect(
    routing_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario, source = entry_authority, entry_authority.assembly.source
    owner, other = source.subject, source.other
    configuration = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id, other.id)),
            test_audience_user_ids=(owner.id, other.id),
            channels=("web",),
        )
    )
    conversations = ConversationService(
        PostgresConversationRepository(routing_database), scenario.entry
    )
    conversation = conversations.create_test(
        ConversationRequest(
            configuration_id=configuration.id,
            channel="web",
            title="Persist a suggestion only",
            idempotency_key="routing-conversation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    turns = ConversationTurns(PostgresTurnRepository(routing_database), conversations)
    turn = turns.send(
        conversation.id,
        MessageRequest(
            expected_conversation_revision=conversation.revision,
            idempotency_key="routing-message",
            text="Find the current work. This text is not a confirmed Business action.",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    messages = turns.messages(conversation.id, subject=owner, trace_id=uuid4())
    repository = PostgresRoutingRepository(routing_database)
    intent = DurableClaimIntent(repository, PostgresTurnRepository(routing_database), turn.id)
    queries = BusinessCapabilityQueries(
        source.services.publications,
        source.services.testing.queries,
        source.services.testing.authorization,
    )
    service = ConversationRouting(
        repository,
        turns,
        AgentRouter(conversations, queries, intent),
        model_evidence="test_adapter",
    )
    runtime = queries.queries.human.runtime
    instances, pending, events = (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    )
    response = service.run(turn.id)
    assert response.turn_id == turn.id and response.conversation_id == conversation.id
    assert response.owner_id == owner.id and response.role == "assistant"
    assert response.evidence_kind == "test_adapter" and response.business_effect == "none"
    assert response.decision.outcome == "single_match"
    assert tuple(choice.reference.publication_id for choice in response.decision.choices) == (
        scenario.assembly.publication.id,
    )
    assert response.decision.requires_confirmation is False
    assert response.text == "已识别可用能力；尚未执行业务操作。"
    assert service.get(conversation.id, turn.id, subject=owner, trace_id=uuid4()) == response
    assert repository.response(turn.id) == response
    assert service.run(turn.id) == response and intent.requests == 1
    finished = turns.get(conversation.id, turn.id, subject=owner, trace_id=uuid4())
    assert finished.status == "completed" and finished.revision == 3
    assert [item.status for item in turns.repository.history(turn.id)] == [
        "accepted",
        "routing",
        "completed",
    ]
    assert [item.operation for item in turns.repository.events(turn.id)] == [
        "turn.accepted",
        "turn.routing",
        "turn.completed",
    ]
    assert turns.messages(conversation.id, subject=owner, trace_id=uuid4()) == messages
    with pytest.raises(AccessDeniedError):
        service.get(conversation.id, turn.id, subject=other, trace_id=uuid4())
    assert runtime.list_instances() == instances
    assert runtime.pending_commands() == pending
    assert runtime.outbox() == events
