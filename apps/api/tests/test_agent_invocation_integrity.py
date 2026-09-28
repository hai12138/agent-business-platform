"""Exact stored invocation sources, immutable receipts and atomic migration boundaries."""

from dataclasses import dataclass
from typing import LiteralString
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
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_agent_router import SelectPresentedIntent
from test_agent_router_security import RouterScenario, make_router_scenario
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.agent.invocation_domain import AgentInvocation, AgentInvocationReceipt
from agent_platform_api.agent.invocations import AgentInvocationService, QueryInvocationRequest
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.routing_domain import AssistantResponse
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.agent_invocation_migrations import (
    AgentInvocationMigrationRunner,
)
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class InvocationScenario:
    source: RouterScenario
    turns: ConversationTurns
    routing: ConversationRouting
    response: AssistantResponse
    repository: PostgresAgentInvocationRepository
    service: AgentInvocationService
    invocation: AgentInvocation

    def prepare(self, key: str) -> AgentInvocation:
        return self.service.prepare_query(
            self.invocation.conversation_id,
            self.invocation.turn_id,
            self.invocation.request.model_copy(update={"idempotency_key": key}),
            subject=self.source.authority.assembly.source.other,
            trace_id=uuid4(),
        )

    def execute(self) -> AgentInvocationReceipt:
        return self.service.execute(
            VerifiedForward(
                invocation_ref=self.invocation.id,
                execution_id=self.invocation.execution_id,
                trace_id=self.invocation.trace_id,
                mode="query",
            )
        )


@pytest.fixture
def stored_invocation(
    agent_invocation_database: str, entry_authority: EntryAuthorityScenario
) -> InvocationScenario:
    source = make_router_scenario(
        agent_invocation_database, entry_authority, entry_authority.assembly.frozen
    )
    owner = source.authority.assembly.source.other
    turns = ConversationTurns(
        PostgresTurnRepository(agent_invocation_database), source.conversations
    )
    turn = turns.send(
        source.conversation.id,
        MessageRequest(
            expected_conversation_revision=1,
            idempotency_key="integrity-message",
            text="Select the current query; no Business action is authorized by this text.",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(agent_invocation_database),
        turns,
        AgentRouter(source.conversations, source.queries, SelectPresentedIntent()),
        model_evidence="test_adapter",
    )
    response = routing.run(turn.id)
    repository = PostgresAgentInvocationRepository(agent_invocation_database)
    service = AgentInvocationService(repository, routing, source.queries)
    invocation = service.prepare_query(
        source.conversation.id,
        turn.id,
        QueryInvocationRequest(
            publication_id=entry_authority.assembly.publication.id,
            idempotency_key="retained-query",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    return InvocationScenario(source, turns, routing, response, repository, service, invocation)


def signed(invocation: AgentInvocation, *, request_hash: bool = True) -> AgentInvocation:
    if request_hash:
        invocation = invocation.model_copy(
            update={
                "request_hash": snapshot_hash(
                    {
                        "turn_id": str(invocation.turn_id),
                        "response_hash": invocation.response_hash,
                        "request": invocation.request.model_dump(mode="json"),
                    }
                )
            }
        )
    return invocation.model_copy(
        update={"integrity_hash": snapshot_hash(invocation.model_dump(mode="json"))}
    )


@pytest.mark.parametrize(
    "forgery",
    [
        "owner",
        "service_identity",
        "response_hash",
        "turn",
        "agent_version",
        "agent_hash",
        "capability_digest",
        "business_hash",
        "request_hash",
        "integrity_hash",
    ],
)
def test_invocation_rejects_forged_sources_without_rewriting_prior_intent(
    stored_invocation: InvocationScenario, forgery: str
) -> None:
    scenario = stored_invocation
    original = scenario.invocation
    proposed = original.model_copy(
        update={
            "id": uuid4(),
            "execution_id": uuid4(),
            "request": original.request.model_copy(update={"idempotency_key": "forged-query"}),
        }
    )
    assembly = scenario.source.authority.assembly
    if forgery == "owner":
        proposed = proposed.model_copy(update={"owner_id": assembly.source.subject.id})
    elif forgery == "service_identity":
        machine = scenario.source.authority.identities.create_service_identity(name="Not a Human")
        proposed = proposed.model_copy(update={"owner_id": machine.id})
    elif forgery == "turn":
        proposed = proposed.model_copy(update={"turn_id": uuid4()})
    elif forgery == "agent_version":
        version = assembly.service.freeze(
            assembly.draft.id,
            assembly.draft.revision,
            subject=assembly.source.subject,
            trace_id=uuid4(),
        )
        proposed = proposed.model_copy(
            update={"agent_version_id": version.id, "agent_hash": version.integrity_hash}
        )
    elif forgery in ("capability_digest", "business_hash"):
        field = "digest" if forgery == "capability_digest" else "business_hash"
        proposed = proposed.model_copy(
            update={"capability": proposed.capability.model_copy(update={field: "0" * 64})}
        )
    elif forgery != "integrity_hash":
        proposed = proposed.model_copy(update={forgery: "0" * 64})
    proposed = signed(proposed, request_hash=forgery != "request_hash")
    if forgery == "integrity_hash":
        proposed = proposed.model_copy(update={"integrity_hash": "0" * 64})
    error = AgentError if forgery in ("request_hash", "integrity_hash") else psycopg.IntegrityError
    with pytest.raises(error):
        scenario.repository.save(proposed)
    with pytest.raises(AgentError, match="agent_invocation_not_found"):
        scenario.repository.get(proposed.id)
    assert scenario.repository.existing(proposed.conversation_id, "forged-query") is None
    assert scenario.repository.get(original.id) == original
    assert scenario.routing.repository.response(original.turn_id) == scenario.response


@pytest.mark.parametrize("field", ["execution_id", "trace_id"])
def test_receipt_rejects_wrong_correlation_and_preserves_exact_idempotent_result(
    stored_invocation: InvocationScenario, field: str
) -> None:
    scenario = stored_invocation
    receipt = scenario.execute()
    with pytest.raises(AgentError, match="agent_invocation_receipt_conflict"):
        scenario.repository.save_receipt(receipt.model_copy(update={field: uuid4()}))
    scenario.repository.save_receipt(receipt)
    assert scenario.repository.receipt(scenario.invocation.id) == receipt
    with pytest.raises(AgentError, match="agent_invocation_receipt_conflict"):
        scenario.repository.save_receipt(receipt.model_copy(update={"result_ref": uuid4()}))
    assert scenario.execute() == receipt


def test_receipt_result_reference_cannot_be_reused_for_another_invocation(
    stored_invocation: InvocationScenario,
) -> None:
    scenario = stored_invocation
    original = scenario.execute()
    other = scenario.prepare("another-query")
    forged = original.model_copy(
        update={
            "invocation_ref": other.id,
            "execution_id": other.execution_id,
            "trace_id": other.trace_id,
        }
    )
    with pytest.raises(psycopg.errors.UniqueViolation):
        scenario.repository.save_receipt(forged)
    assert scenario.repository.receipt(other.id) is None
    assert scenario.repository.receipt(scenario.invocation.id) == original


@pytest.mark.parametrize("operation", ["prepare", "receipt"])
def test_outbox_failure_rolls_back_entire_invocation_or_receipt(
    agent_invocation_database: str, stored_invocation: InvocationScenario, operation: str
) -> None:
    scenario = stored_invocation
    with psycopg.connect(agent_invocation_database) as connection:
        connection.execute(
            "ALTER TABLE platform_agent.invocation_outbox "
            "ADD CONSTRAINT fixture_reject_invocation_event CHECK (false) NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            if operation == "prepare":
                scenario.prepare("event-recovery")
            else:
                scenario.execute()
        assert (
            scenario.repository.existing(scenario.invocation.conversation_id, "event-recovery")
            is None
        )
        assert scenario.repository.receipt(scenario.invocation.id) is None
        assert scenario.repository.get(scenario.invocation.id) == scenario.invocation
    finally:
        with psycopg.connect(agent_invocation_database) as connection:
            connection.execute(
                "ALTER TABLE platform_agent.invocation_outbox "
                "DROP CONSTRAINT fixture_reject_invocation_event"
            )
    if operation == "prepare":
        recovered = scenario.prepare("event-recovery")
        assert scenario.repository.get(recovered.id) == recovered
    else:
        recovered_receipt = scenario.execute()
        assert scenario.repository.receipt(scenario.invocation.id) == recovered_receipt


def test_invocation_receipt_and_event_history_reject_update_delete_and_truncate(
    agent_invocation_database: str, stored_invocation: InvocationScenario
) -> None:
    scenario = stored_invocation
    receipt = scenario.execute()
    statements: tuple[LiteralString, ...] = (
        "UPDATE platform_agent.invocations SET payload=payload WHERE id=%s",
        "DELETE FROM platform_agent.invocations WHERE id=%s",
        "UPDATE platform_agent.query_receipts SET payload=payload WHERE invocation_id=%s",
        "DELETE FROM platform_agent.query_receipts WHERE invocation_id=%s",
        "UPDATE platform_agent.invocation_outbox SET payload=payload WHERE invocation_id=%s",
        "DELETE FROM platform_agent.invocation_outbox WHERE invocation_id=%s",
    )
    for statement in statements:
        with (
            pytest.raises(psycopg.DatabaseError),
            psycopg.connect(agent_invocation_database) as connection,
        ):
            connection.execute(statement, (scenario.invocation.id,))
        assert scenario.repository.get(scenario.invocation.id) == scenario.invocation
        assert scenario.repository.receipt(scenario.invocation.id) == receipt
    with (
        pytest.raises(psycopg.DatabaseError),
        psycopg.connect(agent_invocation_database) as connection,
    ):
        connection.execute(
            "TRUNCATE platform_agent.invocation_outbox, platform_agent.query_receipts, "
            "platform_agent.invocations"
        )
    assert scenario.execute() == receipt


def test_invocation_migration_up_down_up_preserves_routing_turn_and_agent_sources(
    agent_invocation_database: str, stored_invocation: InvocationScenario
) -> None:
    scenario = stored_invocation
    receipt = scenario.execute()
    runner = AgentInvocationMigrationRunner(agent_invocation_database)
    history = scenario.turns.repository.history(scenario.invocation.turn_id)
    runner.up()
    runner.up()
    assert scenario.repository.receipt(scenario.invocation.id) == receipt
    runner.down()
    assert not runner.is_applied()
    assert scenario.routing.repository.response(scenario.invocation.turn_id) == scenario.response
    assert scenario.turns.repository.history(scenario.invocation.turn_id) == history
    assembly = scenario.source.authority.assembly
    assert (
        assembly.service.repository.version(assembly.frozen.agent_id, assembly.frozen.id)
        == assembly.frozen
    )
    runner.up()
    assert runner.is_applied()
    assert (
        scenario.repository.existing(
            scenario.invocation.conversation_id, scenario.invocation.request.idempotency_key
        )
        is None
    )
    scenario.repository.save(scenario.invocation)
    scenario.repository.save_receipt(receipt)
    assert scenario.repository.get(scenario.invocation.id) == scenario.invocation
    assert scenario.repository.receipt(scenario.invocation.id) == receipt


def test_unknown_downstream_receipt_reference_blocks_rollback_atomically(
    agent_invocation_database: str, stored_invocation: InvocationScenario
) -> None:
    scenario = stored_invocation
    receipt = scenario.execute()
    with psycopg.connect(agent_invocation_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.invocation_rollback_probe "
            "(result_ref uuid REFERENCES platform_agent.query_receipts(result_ref))"
        )
        connection.execute(
            "INSERT INTO platform_business.invocation_rollback_probe VALUES (%s)",
            (receipt.result_ref,),
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            AgentInvocationMigrationRunner(agent_invocation_database).down()
        assert AgentInvocationMigrationRunner(agent_invocation_database).is_applied()
        assert scenario.repository.get(scenario.invocation.id) == scenario.invocation
        assert scenario.repository.receipt(scenario.invocation.id) == receipt
        # Successful public mutation proves the earlier Outbox DROP was rolled back too.
        another = scenario.prepare("rollback-retained-outbox")
        assert scenario.repository.get(another.id) == another
    finally:
        with psycopg.connect(agent_invocation_database) as connection:
            connection.execute("DROP TABLE platform_business.invocation_rollback_probe")
