"""Cancellation/failure concern the response attempt, never an implicit Business retry."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_router_security import RouterScenario, make_router_scenario
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.context import LayeredContext
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.router import AgentRouter, IntentClassification, IntentProvider
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import ConversationTurn, MessageRequest
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.routing_migrations import RoutingMigrationRunner
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class RoutingAttempt:
    scenario: RouterScenario
    turns: ConversationTurns
    turn: ConversationTurn
    repository: PostgresRoutingRepository

    def service(self, model: IntentProvider) -> ConversationRouting:
        return ConversationRouting(
            self.repository,
            self.turns,
            AgentRouter(self.scenario.conversations, self.scenario.queries, model),
            model_evidence="test_adapter",
        )


@pytest.fixture
def attempt(routing_database: str, entry_authority: EntryAuthorityScenario) -> RoutingAttempt:
    scenario = make_router_scenario(
        routing_database, entry_authority, entry_authority.assembly.frozen
    )
    turns = ConversationTurns(PostgresTurnRepository(routing_database), scenario.conversations)
    turn = turns.send(
        scenario.conversation.id,
        MessageRequest(
            expected_conversation_revision=1,
            idempotency_key="response-attempt",
            text="Find current work; this is not permission to execute an action",
        ),
        subject=scenario.authority.assembly.source.other,
        trace_id=uuid4(),
    )
    return RoutingAttempt(scenario, turns, turn, PostgresRoutingRepository(routing_database))


class ModelBoundaryIntent:
    """Explicit model test adapter with an independent change during its latency boundary."""

    def __init__(self, during_model: Callable[[], None]) -> None:
        self.during_model = during_model
        self.requests = 0

    def classify(self, context: LayeredContext) -> IntentClassification:
        require_standalone_dispatch()
        self.requests += 1
        self.during_model()
        return IntentClassification(
            matching_publication_ids=tuple(
                item.reference.publication_id for item in context.layers[2].items
            )
        )


def test_cancellation_during_model_latency_preserves_claim_without_response_or_redispatch(
    attempt: RoutingAttempt,
) -> None:
    owner = attempt.scenario.authority.assembly.source.other
    conversation_id, turn_id = attempt.scenario.conversation.id, attempt.turn.id
    runtime = attempt.scenario.queries.queries.human.runtime
    facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())

    def cancel() -> None:
        cancelled = attempt.turns.cancel(
            conversation_id, turn_id, 2, subject=owner, trace_id=uuid4()
        )
        assert cancelled.status == "cancelled" and cancelled.revision == 3

    model = ModelBoundaryIntent(cancel)
    service = attempt.service(model)
    with pytest.raises(AgentError, match="turn_cancelled"):
        service.run(turn_id)
    claim = attempt.repository.claim_for_turn(turn_id)
    assert claim is not None and claim.owner_id == owner.id
    assert attempt.repository.response(turn_id) is None
    assert [item.status for item in attempt.turns.repository.history(turn_id)] == [
        "accepted",
        "routing",
        "cancelled",
    ]
    assert [item.operation for item in attempt.turns.repository.events(turn_id)] == [
        "turn.accepted",
        "turn.routing",
        "turn.cancelled",
    ]
    with pytest.raises(AgentError, match="routing_already_claimed"):
        service.run(turn_id)
    with pytest.raises(AgentError, match="routing_response_unavailable"):
        service.get(conversation_id, turn_id, subject=owner, trace_id=uuid4())
    assert model.requests == 1 and attempt.repository.claim_for_turn(turn_id) == claim
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == facts


def test_empty_routing_rollback_restores_accepted_cancel_lifecycle_and_reapplication_works(
    routing_database: str, attempt: RoutingAttempt
) -> None:
    owner = attempt.scenario.authority.assembly.source.other
    conversation_id = attempt.scenario.conversation.id
    runner = RoutingMigrationRunner(routing_database)
    assert runner.is_applied()
    runner.down()
    assert not runner.is_applied()
    assert attempt.turns.repository.history(attempt.turn.id) == (attempt.turn,)
    cancelled = attempt.turns.cancel(
        conversation_id, attempt.turn.id, 1, subject=owner, trace_id=uuid4()
    )
    assert cancelled.status == "cancelled" and cancelled.revision == 2
    assert [item.operation for item in attempt.turns.repository.events(attempt.turn.id)] == [
        "turn.accepted",
        "turn.cancelled",
    ]
    runner.up()
    assert runner.is_applied()
    next_turn = attempt.turns.send(
        conversation_id,
        MessageRequest(
            expected_conversation_revision=1,
            idempotency_key="after-reapply",
            text="Find current work after migration reapplication",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    model = ModelBoundaryIntent(lambda: None)
    response = attempt.service(model).run(next_turn.id)
    assert response.decision.outcome == "single_match" and model.requests == 1
    assert attempt.turns.repository.get(attempt.turn.id) == cancelled


def test_populated_routing_rollback_fails_closed_and_retains_all_historical_facts(
    routing_database: str, attempt: RoutingAttempt
) -> None:
    owner = attempt.scenario.authority.assembly.source.other
    model = ModelBoundaryIntent(lambda: None)
    service = attempt.service(model)
    response = service.run(attempt.turn.id)
    claim = attempt.repository.claim_for_turn(attempt.turn.id)
    history = attempt.turns.repository.history(attempt.turn.id)
    runner = RoutingMigrationRunner(routing_database)
    with pytest.raises(psycopg.DatabaseError, match="retain routing history"):
        runner.down()
    assert runner.is_applied()
    assert attempt.repository.response(attempt.turn.id) == response
    assert attempt.repository.claim_for_turn(attempt.turn.id) == claim
    assert attempt.turns.repository.history(attempt.turn.id) == history
    assert (
        service.get(
            attempt.scenario.conversation.id, attempt.turn.id, subject=owner, trace_id=uuid4()
        )
        == response
    )
    runner.up()
    assert service.run(attempt.turn.id) == response and model.requests == 1


def test_provider_fault_records_only_a_failed_response_attempt_and_never_automatically_retries(
    attempt: RoutingAttempt,
) -> None:
    owner = attempt.scenario.authority.assembly.source.other
    conversation_id, turn_id = attempt.scenario.conversation.id, attempt.turn.id
    runtime = attempt.scenario.queries.queries.human.runtime
    facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())

    def fault() -> None:
        raise RuntimeError("test adapter failure; untrusted diagnostic must not become a response")

    model = ModelBoundaryIntent(fault)
    service = attempt.service(model)
    with pytest.raises(RuntimeError, match="test adapter failure"):
        service.run(turn_id)
    claim = attempt.repository.claim_for_turn(turn_id)
    assert claim is not None and claim.evidence_kind == "test_adapter"
    assert attempt.repository.response(turn_id) is None
    failed = attempt.turns.get(conversation_id, turn_id, subject=owner, trace_id=uuid4())
    assert failed.status == "failed" and failed.revision == 3
    assert [item.status for item in attempt.turns.repository.history(turn_id)] == [
        "accepted",
        "routing",
        "failed",
    ]
    assert [item.operation for item in attempt.turns.repository.events(turn_id)] == [
        "turn.accepted",
        "turn.routing",
        "turn.failed",
    ]
    with pytest.raises(AgentError, match="routing_already_claimed"):
        service.run(turn_id)
    with pytest.raises(AgentError, match="routing_response_unavailable"):
        service.get(conversation_id, turn_id, subject=owner, trace_id=uuid4())
    with pytest.raises(AgentError, match="turn_not_cancellable"):
        attempt.turns.cancel(conversation_id, turn_id, 3, subject=owner, trace_id=uuid4())
    assert model.requests == 1 and attempt.repository.claim_for_turn(turn_id) == claim
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == facts
