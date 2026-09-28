"""The additive Task schema preserves pre-existing Start payloads and execution semantics."""

from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_agent_action_projection import ProjectionEngine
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

from agent_platform_api.agent.action_confirmation_domain import StartActionPreparation
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.conversation_task_action_migrations import (
    ConversationTaskActionMigrationRunner,
)
from agent_platform_api.runtime.admission import DispatchAdmission
from agent_platform_api.runtime.dispatch import RuntimeDispatcher

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_preexisting_start_confirmation_executes_in_task_schema_without_payload_or_hash_changes(
    action_execution_database: str,
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == action_execution_database
    owner = scenario.source.other
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    repository = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(repository, confirmations)
    offer, invocation = confirmed_start(scenario)
    assert isinstance(offer.request, StartActionPreparation)
    offer_bytes, invocation_bytes = offer.model_dump_json(), invocation.model_dump_json()
    events = confirmations.repository.events(offer.id)
    runtime = scenario.source.services.testing.queries.human.runtime
    before = runtime.list_instances()
    runner = ConversationTaskActionMigrationRunner(scenario.dsn)
    assert not runner.is_applied()
    runner.up()
    try:
        assert runner.is_applied()
        assert confirmations.repository.offer(offer.id).model_dump_json() == offer_bytes
        assert confirmations.repository.get(invocation.id).model_dump_json() == invocation_bytes
        assert confirmations.repository.events(offer.id) == events
        assert runtime.list_instances() == before
        callback = VerifiedForward(
            invocation_ref=invocation.id,
            execution_id=invocation.execution_id,
            trace_id=invocation.trace_id,
            mode="action",
        )
        pending = execution.execute(callback)
        assert pending.result.state == "pending" and execution.execute(callback) == pending
        link = repository.get(invocation.id)
        link_bytes = link.model_dump_json()
        instance = runtime.instance(link.instance_id)
        command = runtime.receipt(link.command_id)
        assert command.kind == "start" and command.target_id == instance.id
        assert instance.source == "conversation" and instance.applicant_id == owner.id
        assert instance.deployment_id == scenario.deployment_id
        assert instance.fields == offer.request.fields
        assert len(runtime.list_instances()) == len(before) + 1
        assert runtime.admission(command.id) == DispatchAdmission(
            authority="conversation_action", reference_id=invocation.id
        )
        # Task-only downgrade may retain an existing Start and restores its original schema;
        # it neither reserializes the old cause nor removes the original S3 association.
        runner.down()
        assert not runner.is_applied()
        assert repository.get(invocation.id).model_dump_json() == link_bytes
        assert confirmations.repository.offer(offer.id).model_dump_json() == offer_bytes
        assert confirmations.repository.get(invocation.id).model_dump_json() == invocation_bytes
        assert execution.receipt(invocation.id, subject=owner, trace_id=uuid4()) == pending
        runner.up()
        assert runner.is_applied()
        engine = ProjectionEngine(runtime.deployment(scenario.deployment_id).process_key)
        completed = RuntimeDispatcher(
            runtime,
            engine,
            scenario.source.services.testing.queries.human.authorization,
            admission=execution,
        ).dispatch(command.id)
        assert completed.state == "succeeded" and len(engine.instances) == 1
        current = execution.execute(callback)
        assert current.result.command_ref == command.id and current.result.state == "succeeded"
        assert current.result_ref == pending.result_ref
        assert execution.receipt(invocation.id, subject=owner, trace_id=uuid4()) == current
        assert repository.get(invocation.id).model_dump_json() == link_bytes
        assert confirmations.repository.offer(offer.id).model_dump_json() == offer_bytes
        assert confirmations.repository.get(invocation.id).model_dump_json() == invocation_bytes
        assert confirmations.repository.events(offer.id) == events
        assert len(runtime.list_instances()) == len(before) + 1
        assert len(repository.events(invocation.id)) == 1 and len(engine.instances) == 1
    finally:
        if runner.is_applied():
            runner.down()
