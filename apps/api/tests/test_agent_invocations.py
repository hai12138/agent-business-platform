"""A Gateway receives a persisted reference, never caller-supplied execution authority."""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_router import SelectPresentedIntent
from test_agent_router_security import make_router_scenario
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.action_projection import BusinessActionProjection
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.agent.invocations import AgentInvocationService, QueryInvocationRequest
from agent_platform_api.agent.operations import ConversationOperationRecovery, RetainedQuery
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.action_confirmation_migrations import (
    ActionConfirmationMigrationRunner,
)
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.agent_invocation_migrations import (
    AgentInvocationMigrationRunner,
)
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.conversation_operations_repository import (
    PostgresConversationOperationsRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from agent_platform_api.runtime.query_models import InstancePage

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def agent_invocation_database(routing_database: str) -> Iterator[str]:
    runner = AgentInvocationMigrationRunner(routing_database)
    runner.up()
    try:
        yield routing_database
    finally:
        runner.down()


def test_query_forwarding_uses_one_owner_bound_persisted_intent_and_retained_result(
    agent_invocation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = make_router_scenario(
        agent_invocation_database, entry_authority, entry_authority.assembly.frozen
    )
    source = scenario.authority.assembly.source
    owner = source.other
    turns = ConversationTurns(
        PostgresTurnRepository(agent_invocation_database), scenario.conversations
    )
    turn = turns.send(
        scenario.conversation.id,
        MessageRequest(
            expected_conversation_revision=1,
            idempotency_key="query-message",
            text="Find current work",
        ),
        subject=owner,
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
    service = AgentInvocationService(repository, routing, scenario.queries)
    request = QueryInvocationRequest(
        publication_id=entry_authority.assembly.publication.id, idempotency_key="query-once"
    )
    intent = service.prepare_query(
        scenario.conversation.id, turn.id, request, subject=owner, trace_id=uuid4()
    )
    assert intent.response_id == response.id and intent.owner_id == owner.id
    assert intent.mode == "query" and intent.turn_id == turn.id
    assert (
        service.prepare_query(
            scenario.conversation.id, turn.id, request, subject=owner, trace_id=uuid4()
        )
        == intent
    )
    runtime = scenario.queries.queries.human.runtime
    facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    callback = VerifiedForward(
        invocation_ref=intent.id,
        execution_id=intent.execution_id,
        trace_id=intent.trace_id,
        mode="query",
    )
    result = service.execute(callback)
    assert result.invocation_ref == intent.id and result.execution_id == intent.execution_id
    assert result.trace_id == intent.trace_id and result.result.kind == "query"
    assert isinstance(result.result.data, InstancePage) and result.result.data.items == ()
    assert service.execute(callback) == result
    assert repository.receipt(intent.id) == result
    assert service.receipt(intent.id, subject=owner, trace_id=uuid4()) == result
    with pytest.raises(AccessDeniedError):
        service.receipt(intent.id, subject=source.subject, trace_id=uuid4())
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == facts
    migration = ActionConfirmationMigrationRunner(agent_invocation_database)
    migration.up()
    try:
        actions = ConversationActions(
            PostgresActionConfirmationRepository(agent_invocation_database),
            routing,
            BusinessActionProjection(
                source.services.publications, scenario.queries.queries, scenario.queries.authority
            ),
        )
        recovery = ConversationOperationRecovery(
            PostgresConversationOperationsRepository(agent_invocation_database),
            actions,
            ConversationActionExecution(
                PostgresActionExecutionRepository(agent_invocation_database), actions
            ),
            service,
        )
        recovered = recovery.list(
            scenario.conversation.id, turn.id, subject=owner, trace_id=uuid4()
        )
        assert recovered.next_offset is None and len(recovered.items) == 1
        operation = recovered.items[0]
        assert isinstance(operation, RetainedQuery)
        assert operation.invocation == intent and operation.receipt == result
        with pytest.raises(AccessDeniedError):
            recovery.list(
                scenario.conversation.id, turn.id, subject=source.subject, trace_id=uuid4()
            )
        assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == facts
    finally:
        migration.down()
