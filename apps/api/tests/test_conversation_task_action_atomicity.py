"""Failed Conversation Task Outbox writes roll back the original task reservation too."""

import psycopg
import pytest
from test_access_postgres import DSN, validated_test_dsn
from test_conversation_task_action_confirmation import TaskActionScenario
from test_conversation_task_action_execution import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_task_action_execution import (
    action_execution_database as action_execution_database,
)
from test_conversation_task_action_execution import agent_database as agent_database
from test_conversation_task_action_execution import confirmed_task
from test_conversation_task_action_execution import conversation_database as conversation_database
from test_conversation_task_action_execution import database as database
from test_conversation_task_action_execution import entry_database as entry_database
from test_conversation_task_action_execution import modeling_database as modeling_database
from test_conversation_task_action_execution import publication_database as publication_database
from test_conversation_task_action_execution import routing_database as routing_database
from test_conversation_task_action_execution import runtime_database as runtime_database
from test_conversation_task_action_execution import task_action_database as task_action_database
from test_conversation_task_action_execution import task_action_scenario as task_action_scenario
from test_conversation_task_action_execution import turn_database as turn_database

from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.runtime.admission import DispatchAdmission

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_failed_task_execution_outbox_rolls_back_original_task_and_does_not_consume_key(
    task_action_scenario: TaskActionScenario,
) -> None:
    scenario = task_action_scenario
    confirmations, offer, invocation = confirmed_task(scenario)
    queries = scenario.source.services.testing.queries
    runtime = queries.human.runtime
    repository = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(repository, confirmations)
    original = queries.human.tasks.task(scenario.task.id)
    my_work = queries.my_work(scenario.source.subject)
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    confirmation_events = confirmations.repository.events(offer.id)
    admissions = {
        event.command_id: runtime.admission(event.command_id)
        for event in runtime.outbox()
        if event.command_id is not None
    }
    publication = scenario.source.services.publications.repository.publication(
        scenario.publication_id
    )
    turn = scenario.routing.turns.repository.get(scenario.turn.id)
    key = "conversation-action:" + str(invocation.id)
    forward = VerifiedForward(
        invocation_ref=invocation.id,
        execution_id=invocation.execution_id,
        trace_id=invocation.trace_id,
        mode="action",
    )
    assert runtime.existing(invocation.owner_id, key) is None
    # This fixture-owned storage fault leaves prior Outbox history valid and does not mock
    # platform services. Every original S3 reservation/event and new association must roll back.
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN)) as connection:
        connection.execute(
            "ALTER TABLE platform_agent.action_execution_outbox ADD CONSTRAINT "
            "conversation_task_outbox_probe CHECK (false) NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation, match="conversation_task_outbox_probe"):
            execution.execute(forward)
        assert queries.human.tasks.task(original.id) == original
        assert queries.my_work(scenario.source.subject) == my_work
        assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
        assert runtime.existing(invocation.owner_id, key) is None
        assert {
            identifier: runtime.admission(identifier) for identifier in admissions
        } == admissions
        assert repository.find(invocation.id) is None and repository.events(invocation.id) == ()
        assert confirmations.repository.offer(offer.id) == offer
        assert confirmations.repository.get(invocation.id) == invocation
        assert confirmations.repository.events(offer.id) == confirmation_events
        assert scenario.routing.turns.repository.get(scenario.turn.id) == turn
        assert (
            scenario.source.services.publications.repository.publication(scenario.publication_id)
            == publication
        )
    finally:
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "ALTER TABLE platform_agent.action_execution_outbox "
                "DROP CONSTRAINT conversation_task_outbox_probe"
            )
    pending = execution.execute(forward)
    assert pending.result.state == "pending" and execution.execute(forward) == pending
    link = repository.get(invocation.id)
    assert (
        pending.result.command_ref == link.command_id and link.instance_id == original.instance_id
    )
    assert queries.human.tasks.task(original.id).pending_command_id == link.command_id
    assert runtime.list_instances() == before[0]
    assert runtime.admission(link.command_id) == DispatchAdmission(
        authority="conversation_action", reference_id=invocation.id
    )
    assert len(repository.events(invocation.id)) == 1
    assert [
        event.event_type for event in runtime.outbox() if event.command_id == link.command_id
    ] == ["task.action_requested"]
