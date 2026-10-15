"""Opt-in Query delivery registration in the source transaction; no worker, Gateway or send."""

from dataclasses import dataclass
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_agent_delivery_migration import agent_database as agent_database
from test_agent_delivery_migration import assembled_agent as assembled_agent
from test_agent_delivery_migration import conversation_database as conversation_database
from test_agent_delivery_migration import database as database
from test_agent_delivery_migration import delivery as delivery
from test_agent_delivery_migration import entry_authority as entry_authority
from test_agent_delivery_migration import entry_database as entry_database
from test_agent_delivery_migration import modeling_database as modeling_database
from test_agent_delivery_migration import publication_database as publication_database
from test_agent_delivery_migration import routing_database as routing_database
from test_agent_delivery_migration import runtime_database as runtime_database
from test_agent_delivery_migration import stored_invocation as stored_invocation
from test_agent_delivery_migration import turn_database as turn_database
from test_agent_invocation_integrity import InvocationScenario
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_agent_router import SelectPresentedIntent

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.delivery_domain import DeliverySource
from agent_platform_api.agent.entry import AgentEntryService
from agent_platform_api.agent.entry_domain import AgentRuntimeConfiguration
from agent_platform_api.agent.invocation_domain import AgentInvocation
from agent_platform_api.agent.invocations import AgentInvocationService, QueryInvocationRequest
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.dsh.profile import FORWARDING_PAYLOAD_SHA256, DshGatewayProfile
from agent_platform_api.persistence.agent_delivery_repository import PostgresDeliveryRegistration
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


class AvailableRuntime:
    """Trusted availability boundary double, never installed by production composition."""

    def require(self, configuration: AgentRuntimeConfiguration) -> None:
        return None


class TamperedTrace(PostgresDeliveryRegistration):
    """Proves the guarded intent shares the source transaction: rejection rolls back the source."""

    def register(self, source: DeliverySource) -> None:
        super().register(source.model_copy(update={"trace_id": uuid4()}))


@dataclass(frozen=True)
class RuntimeQuery:
    dsn: str
    scenario: InvocationScenario
    routing: ConversationRouting
    conversation_id: UUID
    turn_id: UUID

    def prepare(self, key: str, delivery: PostgresDeliveryRegistration | None) -> AgentInvocation:
        service = AgentInvocationService(
            PostgresAgentInvocationRepository(self.dsn, delivery),
            self.routing,
            self.scenario.source.queries,
        )
        return service.prepare_query(
            self.conversation_id,
            self.turn_id,
            QueryInvocationRequest(
                publication_id=self.scenario.invocation.request.publication_id,
                idempotency_key=key,
            ),
            subject=self.scenario.source.authority.assembly.source.other,
            trace_id=uuid4(),
        )


@pytest.fixture
def runtime_query(delivery: tuple[InvocationScenario, str]) -> RuntimeQuery:
    scenario, dsn = delivery
    owner = scenario.source.authority.assembly.source.other
    conversations = ConversationService(
        PostgresConversationRepository(dsn),
        AgentEntryService(scenario.source.authority.administration, AvailableRuntime()),
    )
    conversation = conversations.create(
        ConversationRequest(
            configuration_id=scenario.source.conversation.configuration_id,
            channel="web",
            title="Ordinary runtime delivery",
            idempotency_key="runtime-delivery",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    assert conversation.mode == "runtime"
    turns = ConversationTurns(PostgresTurnRepository(dsn), conversations)
    turn = turns.send(
        conversation.id,
        MessageRequest(
            expected_conversation_revision=conversation.revision,
            idempotency_key="runtime-delivery-message",
            text="Select the current query; no Business action is authorized by this text.",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(dsn),
        turns,
        AgentRouter(conversations, scenario.source.queries, SelectPresentedIntent()),
        model_evidence="test_adapter",
    )
    routing.run(turn.id)
    return RuntimeQuery(dsn, scenario, routing, conversation.id, turn.id)


def intents(dsn: str) -> list[tuple[object, ...]]:
    with psycopg.connect(dsn) as connection:
        return connection.execute(
            "SELECT i.kind,i.invocation_id,i.conversation_id,i.owner_id,i.execution_id,"
            "i.trace_id,i.source_hash,i.gateway_payload_sha256,i.created_at,o.actor_id,o.trace_id"
            " FROM platform_agent_delivery.intents i JOIN platform_agent_delivery.outbox o"
            " ON o.intent_id=i.id AND o.object_id=i.id AND o.event_kind='registered'"
            " ORDER BY i.created_at"
        ).fetchall()


def invocations(dsn: str, *, key: str) -> int:
    with psycopg.connect(dsn) as connection:
        row = connection.execute(
            "SELECT count(*) FROM platform_agent.invocations WHERE key=%s", (key,)
        ).fetchone()
    assert row is not None
    return int(row[0])


def test_runtime_query_registers_one_exact_intent_with_its_outbox(
    runtime_query: RuntimeQuery,
) -> None:
    registration = PostgresDeliveryRegistration(
        runtime_query.dsn, DshGatewayProfile.PLATFORM_FORWARDING
    )
    source = runtime_query.prepare("runtime-query", registration)
    assert intents(runtime_query.dsn) == [
        (
            "query",
            source.id,
            source.conversation_id,
            source.owner_id,
            source.execution_id,
            source.trace_id,
            source.integrity_hash,
            FORWARDING_PAYLOAD_SHA256,
            source.created_at,
            source.owner_id,
            source.trace_id,
        )
    ]
    # Matching original-key replay returns the retained source and never registers it again.
    assert runtime_query.prepare("runtime-query", registration) == source
    assert len(intents(runtime_query.dsn)) == 1


def test_registration_is_off_unless_explicitly_composed(runtime_query: RuntimeQuery) -> None:
    runtime_query.prepare("runtime-query-unregistered", None)
    assert invocations(runtime_query.dsn, key="runtime-query-unregistered") == 1
    assert intents(runtime_query.dsn) == []


def test_candidate_test_conversation_is_never_registered(
    delivery: tuple[InvocationScenario, str],
) -> None:
    scenario, dsn = delivery
    registration = PostgresDeliveryRegistration(dsn, DshGatewayProfile.PLATFORM_FORWARDING)
    service = AgentInvocationService(
        PostgresAgentInvocationRepository(dsn, registration),
        scenario.routing,
        scenario.source.queries,
    )
    service.prepare_query(
        scenario.invocation.conversation_id,
        scenario.invocation.turn_id,
        scenario.invocation.request.model_copy(update={"idempotency_key": "candidate-query"}),
        subject=scenario.source.authority.assembly.source.other,
        trace_id=uuid4(),
    )
    assert invocations(dsn, key="candidate-query") == 1
    assert intents(dsn) == []


def test_rejected_registration_rolls_back_the_source(runtime_query: RuntimeQuery) -> None:
    registration = TamperedTrace(runtime_query.dsn, DshGatewayProfile.PLATFORM_FORWARDING)
    with pytest.raises(psycopg.errors.CheckViolation, match="delivery source required"):
        runtime_query.prepare("runtime-query-rolled-back", registration)
    assert invocations(runtime_query.dsn, key="runtime-query-rolled-back") == 0
    assert intents(runtime_query.dsn) == []


def test_conformance_profile_cannot_be_registered(runtime_query: RuntimeQuery) -> None:
    with pytest.raises(ValueError, match="forwarding_gateway_profile_required"):
        PostgresDeliveryRegistration(runtime_query.dsn, DshGatewayProfile.CONFORMANCE)
