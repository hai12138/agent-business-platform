"""Task Action migration preserves existing S3 facts and refuses to erase retained causes."""

from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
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
from agent_platform_api.persistence.conversation_task_action_migrations import (
    ConversationTaskActionMigrationRunner,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_task_action_migration_round_trip_preserves_s3_history_and_refuses_retained_causes(
    task_action_scenario: TaskActionScenario,
) -> None:
    scenario = task_action_scenario
    queries = scenario.source.services.testing.queries
    runtime = queries.human.runtime
    task = queries.human.tasks.task(scenario.task.id)
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    my_work = queries.my_work(scenario.source.subject)
    publications = scenario.source.services.publications.repository
    publication = publications.publication(scenario.publication_id)
    publication_events = publications.events(scenario.source.candidate.id)
    runner = ConversationTaskActionMigrationRunner(scenario.dsn)
    runner.up()
    assert runner.is_applied()
    runner.down()
    assert not runner.is_applied()
    assert queries.human.tasks.task(task.id) == task
    assert queries.my_work(scenario.source.subject) == my_work
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    assert publications.publication(scenario.publication_id) == publication
    assert publications.events(scenario.source.candidate.id) == publication_events
    runner.up()
    runner.up()
    assert runner.is_applied()
    confirmations, offer, invocation = confirmed_task(scenario)
    confirmation_events = confirmations.repository.events(offer.id)
    with pytest.raises(
        psycopg.DatabaseError, match="retain Conversation Task Action facts"
    ) as denied:
        runner.down()
    assert denied.value.sqlstate == "P1004"
    assert runner.is_applied()
    assert confirmations.repository.offer(offer.id) == offer
    assert confirmations.repository.get(invocation.id) == invocation
    assert confirmations.repository.events(offer.id) == confirmation_events
    assert queries.human.tasks.task(task.id) == task
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before

    # The failed down did not remove guards, lose the exact Human cause, or consume execution.
    runner.up()
    executions = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(executions, confirmations)
    pending = execution.execute(
        VerifiedForward(
            invocation_ref=invocation.id,
            execution_id=invocation.execution_id,
            trace_id=invocation.trace_id,
            mode="action",
        )
    )
    assert pending.result.state == "pending"
    link, events = executions.get(invocation.id), executions.events(invocation.id)
    retained = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    reserved = queries.human.tasks.task(task.id)
    with pytest.raises(psycopg.DatabaseError, match="retain Conversation Task Action facts"):
        runner.down()
    assert runner.is_applied()
    assert executions.get(invocation.id) == link and executions.events(invocation.id) == events
    assert confirmations.repository.get(invocation.id) == invocation
    assert confirmations.repository.offer(offer.id) == offer
    assert confirmations.repository.events(offer.id) == confirmation_events
    assert queries.human.tasks.task(task.id) == reserved
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == retained
    assert (
        execution.receipt(invocation.id, subject=scenario.source.subject, trace_id=uuid4())
        == pending
    )
