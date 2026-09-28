"""Conversation source activation can roll back only before retained Runtime effects exist."""

from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN, validated_test_dsn
from test_conversation_action_confirmation import StartActionScenario
from test_conversation_action_execution import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_execution import (
    action_execution_database as action_execution_database,
)
from test_conversation_action_execution import agent_database as agent_database
from test_conversation_action_execution import conversation_database as conversation_database
from test_conversation_action_execution import database as database
from test_conversation_action_execution import entry_database as entry_database
from test_conversation_action_execution import modeling_database as modeling_database
from test_conversation_action_execution import publication_database as publication_database
from test_conversation_action_execution import routing_database as routing_database
from test_conversation_action_execution import runtime_database as runtime_database
from test_conversation_action_execution import start_action_scenario as start_action_scenario
from test_conversation_action_execution import turn_database as turn_database
from test_conversation_action_migrations import confirmed_start

from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_migrations import (
    ActionExecutionMigrationRunner,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_execution_source_rollback_round_trips_before_effects_and_retains_confirmed_runtime_facts(
    action_execution_database: str,
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == action_execution_database
    runner = ActionExecutionMigrationRunner(scenario.dsn)
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    repository = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(repository, confirmations)
    offer, invocation = confirmed_start(scenario)
    confirmation_events = confirmations.repository.events(offer.id)
    human = scenario.source.services.testing.queries.human
    runtime = human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    runner.up()
    runner.up()
    assert runner.is_applied()
    assert repository.find(invocation.id) is None

    runner.down()
    assert not runner.is_applied()
    assert confirmations.repository.get(invocation.id) == invocation
    assert confirmations.repository.offer(offer.id) == offer
    assert confirmations.repository.events(offer.id) == confirmation_events
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    # The rollback restores the old database source contract as well as removing its own
    # association tables. The trusted method cannot silently bypass that old source guard.
    with pytest.raises(psycopg.errors.CheckViolation, match="instances_source_check"):
        RuntimeService(runtime, human.versions).start_from_conversation(
            BusinessStart(
                deployment_id=scenario.deployment_id,
                source="conversation",
                fields=offer.request.fields,
                idempotency_key="rolled-back-source-denied",
            ),
            actor_id=invocation.owner_id,
            trace_id=invocation.trace_id,
            confirmation_ref=invocation.id,
        )
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before

    runner.up()
    assert runner.is_applied()
    assert repository.find(invocation.id) is None
    pending = execution.execute(
        VerifiedForward(
            invocation_ref=invocation.id,
            execution_id=invocation.execution_id,
            trace_id=invocation.trace_id,
            mode="action",
        )
    )
    link, events = repository.get(invocation.id), repository.events(invocation.id)
    retained = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    with pytest.raises(psycopg.DatabaseError, match="retain Conversation start facts"):
        runner.down()
    assert runner.is_applied()
    runner.up()
    assert repository.get(invocation.id) == link
    assert repository.events(invocation.id) == events
    assert confirmations.repository.get(invocation.id) == invocation
    assert confirmations.repository.events(offer.id) == confirmation_events
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == retained
    assert (
        execution.receipt(invocation.id, subject=scenario.source.other, trace_id=uuid4()) == pending
    )


def test_standalone_trusted_start_cannot_commit_an_orphan_even_with_a_real_confirmation(
    action_execution_database: str,
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == action_execution_database
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    repository = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(repository, confirmations)
    offer, invocation = confirmed_start(scenario)
    human = scenario.source.services.testing.queries.human
    runtime = human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    # Even valid source facts and the exact future idempotency key are insufficient when
    # the owning transaction omits the immutable confirmation -> S3 command association.
    with pytest.raises(
        psycopg.errors.CheckViolation,
        match="stored confirmed Conversation start association required",
    ):
        RuntimeService(runtime, human.versions).start_from_conversation(
            BusinessStart(
                deployment_id=scenario.deployment_id,
                source="conversation",
                fields=offer.request.fields,
                idempotency_key="conversation-action:" + str(invocation.id),
            ),
            actor_id=invocation.owner_id,
            trace_id=invocation.trace_id,
            confirmation_ref=invocation.id,
        )
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    assert repository.find(invocation.id) is None
    assert repository.events(invocation.id) == ()
    assert confirmations.repository.get(invocation.id) == invocation
    # The failed orphan transaction did not consume that key or leave a dispatchable
    # command. The owning application can subsequently enqueue this exact confirmation.
    pending = execution.execute(
        VerifiedForward(
            invocation_ref=invocation.id,
            execution_id=invocation.execution_id,
            trace_id=invocation.trace_id,
            mode="action",
        )
    )
    assert pending.result.state == "pending"
    link = repository.get(invocation.id)
    assert pending.result.command_ref == link.command_id
    assert runtime.instance(link.instance_id).fields == offer.request.fields
    assert len(runtime.list_instances()) == len(before[0]) + 1
    assert len(repository.events(invocation.id)) == 1


def test_unknown_execution_reference_blocks_rollback_atomically_without_removing_source_guards(
    action_execution_database: str,
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == action_execution_database
    runner = ActionExecutionMigrationRunner(scenario.dsn)
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    repository = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(repository, confirmations)
    offer, invocation = confirmed_start(scenario)
    confirmation_events = confirmations.repository.events(offer.id)
    runtime = scenario.source.services.testing.queries.human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    # This fixture-owned foreign reference tests the rollback contract without manufacturing
    # a product association. No CASCADE may remove a consumer unknown to this migration.
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN)) as connection:
        connection.execute(
            "CREATE TABLE platform_business.action_execution_rollback_probe "
            "(id uuid REFERENCES platform_agent.action_executions(id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert runner.is_applied()
        assert repository.find(invocation.id) is None
        assert repository.events(invocation.id) == ()
        assert confirmations.repository.get(invocation.id) == invocation
        assert confirmations.repository.offer(offer.id) == offer
        assert confirmations.repository.events(offer.id) == confirmation_events
        assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    finally:
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute("DROP TABLE platform_business.action_execution_rollback_probe")
    # Earlier DROP statements were rolled back too: the same source remains usable with
    # its guarded command association and atomic execution outbox after the failed down.
    pending = execution.execute(
        VerifiedForward(
            invocation_ref=invocation.id,
            execution_id=invocation.execution_id,
            trace_id=invocation.trace_id,
            mode="action",
        )
    )
    assert pending.result.state == "pending"
    link = repository.get(invocation.id)
    assert pending.result.command_ref == link.command_id
    assert len(repository.events(invocation.id)) == 1
    assert runtime.instance(link.instance_id).source == "conversation"
