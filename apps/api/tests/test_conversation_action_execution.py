"""A verified forward resolves a stored Human cause before using the original S3 command."""

from collections.abc import Iterator
from dataclasses import replace
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN, validated_test_dsn
from test_agent_action_projection import ProjectionEngine
from test_conversation_action_confirmation import StartActionScenario
from test_conversation_action_confirmation import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_confirmation import agent_database as agent_database
from test_conversation_action_confirmation import conversation_database as conversation_database
from test_conversation_action_confirmation import database as database
from test_conversation_action_confirmation import entry_database as entry_database
from test_conversation_action_confirmation import modeling_database as modeling_database
from test_conversation_action_confirmation import publication_database as publication_database
from test_conversation_action_confirmation import routing_database as routing_database
from test_conversation_action_confirmation import runtime_database as runtime_database
from test_conversation_action_confirmation import start_action_scenario as start_action_scenario
from test_conversation_action_confirmation import turn_database as turn_database
from test_conversation_action_migrations import confirmed_start

from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_migrations import (
    ActionExecutionMigrationRunner,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.runtime.admission import DispatchAdmission
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import (
    BusinessInstance,
    BusinessStart,
    RuntimeValidationError,
)
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def action_execution_database(action_confirmation_database: str) -> Iterator[str]:  # noqa: F811
    runner = ActionExecutionMigrationRunner(action_confirmation_database)
    runner.up()
    try:
        yield action_confirmation_database
    finally:
        # Actual conversation starts cannot operationally downgrade into an api/admin-only
        # schema. Only this isolated fixture's new children are disposed. The parent Runtime
        # fixture later removes its own facts/tables; no existing source is rewritten here.
        assert DSN is not None
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "DROP TRIGGER IF EXISTS conversation_start_association "
                "ON platform_runtime.instances"
            )
            connection.execute("DROP TABLE IF EXISTS platform_agent.action_execution_outbox")
            connection.execute("DROP TABLE IF EXISTS platform_agent.action_executions")
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_agent.action_execution_source_guard()"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_agent.action_execution_event_guard()"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_runtime.conversation_start_guard()"
            )


def test_confirmed_conversation_start_uses_one_guarded_s3_command_and_current_receipt(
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
    human = scenario.source.services.testing.queries.human
    runtime = human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    # The accepted message literally says "I confirm", but neither text nor a guessed Turn
    # reference is the independently stored Human confirmation accepted by this seam.
    with pytest.raises(AgentError, match="action_confirmation_not_found"):
        execution.execute(
            VerifiedForward(
                invocation_ref=scenario.turn.id,
                execution_id=uuid4(),
                trace_id=uuid4(),
                mode="action",
            )
        )
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    offer, invocation = confirmed_start(scenario)
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    # The old public API/source contract does not become a bypass to this trusted path.
    with pytest.raises(RuntimeValidationError, match="start_source_not_enabled"):
        RuntimeService(runtime, human.versions).start(
            BusinessStart(
                deployment_id=scenario.deployment_id,
                source="conversation",
                idempotency_key="not-the-trusted-path",
                fields=offer.request.fields,
            ),
            actor_id=scenario.source.other.id,
            trace_id=uuid4(),
        )
    callback = VerifiedForward(
        invocation_ref=invocation.id,
        execution_id=invocation.execution_id,
        trace_id=invocation.trace_id,
        mode="action",
    )
    pending = execution.execute(callback)
    assert pending.mode == "action" and pending.result.kind == "action"
    assert pending.invocation_ref == invocation.id
    assert (
        pending.execution_id == invocation.execution_id and pending.trace_id == invocation.trace_id
    )
    assert pending.result.state == "pending"
    link = repository.get(invocation.id)
    command = runtime.receipt(link.command_id)
    assert command.id == pending.result.command_ref and command.kind == "start"
    assert command.actor_id == scenario.source.other.id and command.state == "pending"
    instance = runtime.instance(command.target_id)
    assert instance.source == "conversation" and instance.applicant_id == scenario.source.other.id
    assert instance.fields == offer.request.fields
    assert instance.version_id == scenario.source.version.id
    assert instance.business_id == scenario.source.version.business_id
    assert instance.deployment_id == scenario.deployment_id
    assert runtime.admission(command.id) == DispatchAdmission(
        authority="conversation_action", reference_id=invocation.id
    )
    assert execution.execute(callback) == pending
    assert len(runtime.list_instances()) == len(before[0]) + 1
    engine = ProjectionEngine(runtime.deployment(scenario.deployment_id).process_key)
    completed = RuntimeDispatcher(
        runtime, engine, human.authorization, admission=execution
    ).dispatch(command.id)
    assert completed.state == "succeeded" and len(engine.instances) == 1
    result = execution.execute(callback)
    assert result.result.command_ref == command.id and result.result.state == "succeeded"
    assert result.result_ref == pending.result_ref
    assert repository.get(invocation.id) == link
    assert (
        execution.receipt(invocation.id, subject=scenario.source.other, trace_id=uuid4()) == result
    )
    assert len(runtime.list_instances()) == len(before[0]) + 1
    assert len(engine.instances) == 1


def test_current_capability_revocation_blocks_queued_conversation_action_before_engine_write(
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
    callback = VerifiedForward(
        invocation_ref=invocation.id,
        execution_id=invocation.execution_id,
        trace_id=invocation.trace_id,
        mode="action",
    )
    pending = execution.execute(callback)
    link = repository.get(invocation.id)
    events = repository.events(invocation.id)
    human = scenario.source.services.testing.queries.human
    runtime = human.runtime
    instances = runtime.list_instances()
    # Revoke only the currently required capability grant, retaining the owner's Business
    # role, ordinary S3 start grant, Conversation entry grant, and the retained confirmation.
    snapshot = scenario.source.access.policy_snapshot()
    scenario.source.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        scenario.source.role_id,
        tuple(
            replace(policy, id=uuid4())
            for policy in snapshot.policies
            if policy.domain is PermissionDomain.BUSINESS
            and policy.role_id == scenario.source.role_id
            and policy.resource_type != "business_capability"
        ),
        expected_version=snapshot.version,
        actor_id=scenario.source.subject.id,
    )
    with pytest.raises(AccessDeniedError):
        execution.execute(callback)
    with pytest.raises(AccessDeniedError):
        execution.receipt(invocation.id, subject=scenario.source.other, trace_id=uuid4())
    assert runtime.receipt(pending.result.command_ref).state == "pending"
    assert runtime.list_instances() == instances

    engine = ProjectionEngine(runtime.deployment(scenario.deployment_id).process_key)
    denied = RuntimeDispatcher(runtime, engine, human.authorization, admission=execution).dispatch(
        pending.result.command_ref
    )
    assert denied.state == "failed" and denied.error_code == "access_denied"
    assert engine.instances == []
    retained = runtime.instance(link.instance_id)
    assert retained.source == "conversation" and retained.applicant_id == scenario.source.other.id
    assert retained.fields == offer.request.fields
    assert len(runtime.list_instances()) == len(instances)
    assert repository.get(invocation.id) == link
    assert repository.events(invocation.id) == events
    assert confirmations.repository.get(invocation.id) == invocation
    assert confirmations.repository.offer(offer.id) == offer


def test_start_attach_callback_runs_after_the_instance_exists_and_failure_rolls_it_back(
    action_execution_database: str,
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    human = scenario.source.services.testing.queries.human
    runtime = human.runtime
    offer, invocation = confirmed_start(scenario)
    before = (runtime.list_instances(), runtime.pending_commands())
    service = RuntimeService(runtime, human.versions)
    request = BusinessStart(
        deployment_id=scenario.deployment_id,
        source="conversation",
        idempotency_key="attach-callback-" + str(invocation.id),
        fields=offer.request.fields,
    )
    seen: list[UUID] = []

    def fail(instance: BusinessInstance) -> None:
        seen.append(instance.id)
        assert runtime.instance(instance.id).workflow_state == "starting"
        raise AgentError("attach_failed")

    with pytest.raises(AgentError, match="attach_failed"):
        service.start_from_conversation(
            request,
            actor_id=scenario.source.other.id,
            trace_id=uuid4(),
            confirmation_ref=invocation.id,
            attach_files=fail,
        )
    assert (runtime.list_instances(), runtime.pending_commands()) == before
    assert len(seen) == 1
