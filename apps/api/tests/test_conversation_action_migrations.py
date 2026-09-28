"""Rollback owns only the new Conversation confirmation facts, never Runtime history."""

from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN, validated_test_dsn
from test_access_postgres import database as database
from test_action_publication_evidence import evidence_database as publication_database  # noqa: F401
from test_agent_assembly import agent_database as agent_database
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_conversation_action_confirmation import StartActionScenario
from test_conversation_action_confirmation import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_confirmation import start_action_scenario as start_action_scenario
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationRequest,
    ActionOffer,
    ConfirmedActionInvocation,
    StartActionPreparation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_projection import StartTarget
from agent_platform_api.persistence.action_confirmation_migrations import (
    ActionConfirmationMigrationRunner,
)
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def confirmed_start(scenario: StartActionScenario) -> tuple[ActionOffer, ConfirmedActionInvocation]:
    owner = scenario.source.other
    scenario.routing.run(scenario.turn.id)
    service = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    offer = service.prepare(
        scenario.conversation.id,
        scenario.turn.id,
        StartActionPreparation(
            publication_id=scenario.publication_id,
            target=StartTarget(deployment_id=scenario.deployment_id),
            fields={str(scenario.source.version.blueprint.fields[0].id): "Retain original input"},
            expected_conversation_revision=scenario.conversation.revision,
            idempotency_key="retained-offer",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    invocation = service.confirm(
        offer.id,
        ActionConfirmationRequest(
            offer_hash=offer.integrity_hash,
            expected_conversation_revision=scenario.conversation.revision,
            confirmed=True,
            idempotency_key="retained-confirmation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    return offer, invocation


def test_confirmation_rollback_is_atomic_restrictive_and_preserves_prior_sources(
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    runner = ActionConfirmationMigrationRunner(scenario.dsn)
    repository = PostgresActionConfirmationRepository(scenario.dsn)
    offer, invocation = confirmed_start(scenario)
    events = repository.events(offer.id)
    runtime = scenario.source.services.testing.queries.human.runtime
    runtime_facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    publications = scenario.source.services.publications.repository
    publication = publications.publication(scenario.publication_id)
    source_events = publications.events(scenario.source.candidate.id)
    runner.up()
    runner.up()
    assert repository.offer(offer.id) == offer
    assert repository.get(invocation.id) == invocation
    # Only a fixture-owned foreign reference is introduced. All normal facts are inspected
    # through public repositories; this is not a SQL backdoor to manufacture product state.
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN)) as connection:
        connection.execute(
            "CREATE TABLE platform_business.confirmation_rollback_probe "
            "(id uuid REFERENCES platform_agent.action_confirmations(id))"
        )
        connection.execute(
            "INSERT INTO platform_business.confirmation_rollback_probe (id) VALUES (%s)",
            (invocation.id,),
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert runner.is_applied()
        assert repository.offer(offer.id) == offer
        assert repository.get(invocation.id) == invocation
        assert repository.events(offer.id) == events
    finally:
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute("DROP TABLE platform_business.confirmation_rollback_probe")
    runner.down()
    assert not runner.is_applied()
    assert publications.publication(scenario.publication_id) == publication
    assert publications.events(scenario.source.candidate.id) == source_events
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == runtime_facts
    assert scenario.routing.turns.repository.get(scenario.turn.id).status == "completed"
    assert scenario.routing.turns.conversations.repository.get(scenario.conversation.id) == (
        scenario.conversation
    )
    runner.up()
    assert runner.is_applied()
    assert (
        repository.existing_offer(scenario.conversation.id, offer.request.idempotency_key) is None
    )
    assert repository.confirmation(offer.id) is None
    assert publications.publication(scenario.publication_id) == publication
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == runtime_facts
