"""A Conversation Task dispatch cause cannot commit without its confirmed association."""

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

from agent_platform_api.agent.action_confirmation_domain import TaskActionPreparation
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.runtime.admission import DispatchAdmission
from agent_platform_api.runtime.tasks import TaskActionRequest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_conversation_task_admission_cannot_commit_without_its_confirmed_execution_link(
    task_action_scenario: TaskActionScenario,
) -> None:
    scenario = task_action_scenario
    confirmations, offer, invocation = confirmed_task(scenario)
    assert isinstance(offer.request, TaskActionPreparation)
    queries = scenario.source.services.testing.queries
    runtime = queries.human.runtime
    repository = PostgresActionExecutionRepository(scenario.dsn)
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    original = queries.human.tasks.task(scenario.task.id)
    confirmation_events = confirmations.repository.events(offer.id)
    key = "conversation-action:" + str(invocation.id)
    assert runtime.existing(invocation.owner_id, key) is None
    action = scenario.source.candidate.mapping.task_action
    assert action is not None
    # Native S3 submission is valid for the Human. Labelling it a Conversation dispatch
    # additionally requires the owning transaction to preserve the actual confirmation link.
    with pytest.raises(
        psycopg.errors.CheckViolation,
        match="stored confirmed Conversation Task association required",
    ):
        with (
            event_context(
                actor_id=invocation.owner_id, actor_kind="human", trace_id=invocation.trace_id
            ),
            repository.transaction(),
        ):
            command = queries.actions.submit(
                original.id,
                TaskActionRequest(
                    action=action,
                    expected_revision=offer.request.expected_task_revision,
                    idempotency_key=key,
                    confirmed=True,
                    target_user_id=offer.request.target_user_id,
                    comment=offer.request.comment,
                    fields=offer.request.fields,
                ),
                subject=scenario.source.subject,
                trace_id=invocation.trace_id,
            )
            runtime.bind_admission(
                command.id,
                DispatchAdmission(authority="conversation_action", reference_id=invocation.id),
            )
    assert queries.human.tasks.task(original.id) == original
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    assert runtime.existing(invocation.owner_id, key) is None
    assert repository.find(invocation.id) is None and repository.events(invocation.id) == ()
    assert confirmations.repository.offer(offer.id) == offer
    assert confirmations.repository.get(invocation.id) == invocation
    assert confirmations.repository.events(offer.id) == confirmation_events
    pending = ConversationActionExecution(repository, confirmations).execute(
        VerifiedForward(
            invocation_ref=invocation.id,
            execution_id=invocation.execution_id,
            trace_id=invocation.trace_id,
            mode="action",
        )
    )
    link = repository.get(invocation.id)
    assert pending.result.state == "pending" and pending.result.command_ref == link.command_id
    assert link.instance_id == original.instance_id
    assert queries.human.tasks.task(original.id).pending_command_id == link.command_id
    assert runtime.receipt(link.command_id).target_id == original.id
    assert runtime.list_instances() == before[0]
    assert len(repository.events(invocation.id)) == 1
