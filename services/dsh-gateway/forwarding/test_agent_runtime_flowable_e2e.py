"""Runtime Agent start reaches real Flowable and one Human Task completion.

The synthetic Workflow Port tests stay in their own files. This gate fails closed unless the
approved loopback Flowable and pinned forwarding install are configured. It does not start,
restart or delete Compose projects.
"""

import os
import secrets
from pathlib import Path
from uuid import uuid4

import pytest
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_dispatch import ConversationActionDispatcher
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.identity_repository import (
    PostgresIdentityRepository,
)
from agent_platform_api.persistence.runtime_diagnostics import (
    PostgresRuntimeDiagnostics,
)
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.task_observer import TaskObserver
from agent_platform_api.runtime.tasks import TaskActionRequest
from test_access_http import SyntheticVerifier
from test_conversation_action_confirmation import build_start_action_scenario
from test_conversation_action_execution import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_execution import (
    action_execution_database as action_execution_database,
)
from test_conversation_action_execution import agent_database as agent_database
from test_conversation_action_execution import (
    conversation_database as conversation_database,
)
from test_conversation_action_execution import database as database
from test_conversation_action_execution import entry_database as entry_database
from test_conversation_action_execution import modeling_database as modeling_database
from test_conversation_action_execution import (
    publication_database as publication_database,
)
from test_conversation_action_execution import routing_database as routing_database
from test_conversation_action_execution import runtime_database as runtime_database
from test_conversation_action_execution import turn_database as turn_database
from test_conversation_action_migrations import confirmed_start
from test_platform_integration import (
    configured_gateway_profile,
    http_json,
    live_gateway,
    live_platform,
)
from test_platform_integration import (
    installed_forwarding_gateway as installed_forwarding_gateway,
)
from workflow_adapter import WorkflowEngineAdapter

pytestmark = pytest.mark.integration

FLOWABLE_URL = "http://127.0.0.1:18090/flowable-rest/service"


def test_runtime_agent_start_and_task_action_use_real_flowable_once(
    installed_forwarding_gateway: Path,
    action_execution_database: str,
    tmp_path: Path,
) -> None:
    user = os.environ.get("S3_FLOWABLE_USER")
    password = os.environ.get("S3_FLOWABLE_PASSWORD")
    if os.environ.get("S3_FLOWABLE_URL") != FLOWABLE_URL or not user or not password:
        pytest.fail("S3_FLOWABLE_URL/USER/PASSWORD required: real Flowable must not be skipped")
    engine = WorkflowEngineAdapter(FLOWABLE_URL, user, password)
    assert engine.health(str(uuid4())).error is None
    scenario = build_start_action_scenario(action_execution_database, engine=engine)
    owner = scenario.source.other
    assignee = scenario.source.subject
    IdentityService(PostgresIdentityRepository(scenario.dsn)).bind_identity(
        platform_user_id=owner.id,
        issuer="https://http.example.test",
        subject="admin",
    )
    authority = scenario.source.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            SyntheticVerifier(),
            authority.authorization,
        )
    )
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn),
        scenario.routing,
        scenario.projection,
    )
    execution = ConversationActionExecution(
        PostgresActionExecutionRepository(scenario.dsn), confirmations
    )
    _, invocation = confirmed_start(scenario)
    context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
    app.state.conversation_actions = confirmations
    app.state.conversation_action_execution = execution
    app.state.gateway_forward_verifier = GatewayForwardVerifier(forward_key)
    human = scenario.source.services.testing.queries.human
    runtime = human.runtime
    instances_before = len(runtime.list_instances())
    with (
        live_platform(app) as platform_endpoint,
        live_gateway(
            installed_forwarding_gateway,
            tmp_path,
            platform_endpoint,
            context_key,
            forward_key,
            invocation,
        ) as gateway_endpoint,
    ):
        dispatcher = ConversationActionDispatcher(
            execution, gateway_endpoint, context_key, profile=configured_gateway_profile()
        )
        transport = dispatcher.dispatch(invocation.id)
        assert transport.status == "success" and transport.outcome_unknown is False
        pending = execution.receipt(invocation.id, subject=owner, trace_id=uuid4())
        assert pending.result.state == "pending"
        link = execution.repository.get(invocation.id)
        assert len(runtime.list_instances()) == instances_before + 1
        worker = RuntimeDispatcher(runtime, engine, human.authorization, admission=execution)
        started = worker.dispatch(link.command_id)
        assert started.state == "succeeded"
        instance = runtime.instance(link.instance_id)
        assert instance.process_instance_id and instance.workflow_state == "running"
        assert worker.dispatch(link.command_id) == started
        assert (
            runtime.instance(link.instance_id).process_instance_id == instance.process_instance_id
        )
        assert len(runtime.list_instances()) == instances_before + 1
        (task,) = TaskObserver(human, engine).synchronize(instance.id)
        assert task.node_id == "review" and task.engine_task_id
        actions = scenario.source.services.testing.queries.actions
        queries = RuntimeQueries(actions, PostgresRuntimeDiagnostics(scenario.dsn))
        view = queries.interaction(task.id, assignee)
        assert view.task.id == task.id and view.summary.workflow_state == "running"
        assert any(action.action == "complete" and action.enabled for action in view.actions)
        command = actions.submit(
            task.id,
            TaskActionRequest(
                action="complete",
                expected_revision=task.revision,
                idempotency_key="real-flowable-complete-once",
                confirmed=True,
                comment="",
                fields={str(scenario.source.version.blueprint.fields[0].id): "Reviewed reference"},
            ),
            subject=assignee,
            trace_id=uuid4(),
        )
        completed = TaskDispatcher(actions, engine).dispatch(command.id)
        assert completed.state == "succeeded"
        assert TaskDispatcher(actions, engine).dispatch(command.id) == completed
        finished = human.tasks.task(task.id)
        assert finished.state == "completed" and finished.engine_task_id == task.engine_task_id
        timeline = queries.timeline(instance.id, assignee)
        assert timeline.instance_id == instance.id and timeline.events
        current = execution.receipt(invocation.id, subject=owner, trace_id=uuid4())
        assert current.result.state == "succeeded" and current.result.command_ref == link.command_id
        assert dispatcher.dispatch(invocation.id) == transport
        assert (
            runtime.instance(link.instance_id).process_instance_id == instance.process_instance_id
        )
        assert http_json(
            platform_endpoint + f"/v1/conversation-action-invocations/{invocation.id}/receipt",
            token="admin-token",
        )["result"]["state"] == "succeeded"
