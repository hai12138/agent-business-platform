"""Human HTTP confirmation -> actual pinned Gateway -> original S3 My Work task.

Only the external Workflow Port and verified OIDC claims are synthetic in this check.
"""

import secrets
from pathlib import Path
from uuid import uuid4

import pytest
from agent_platform_api.agent.action_confirmation_domain import ConfirmedActionInvocation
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
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from test_access_http import SyntheticVerifier, access_request, bearer
from test_conversation_task_action_confirmation import TaskActionScenario
from test_conversation_task_action_execution import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_task_action_execution import (
    action_execution_database as action_execution_database,
)
from test_conversation_task_action_execution import agent_database as agent_database
from test_conversation_task_action_execution import (
    conversation_database as conversation_database,
)
from test_conversation_task_action_execution import database as database
from test_conversation_task_action_execution import entry_database as entry_database
from test_conversation_task_action_execution import modeling_database as modeling_database
from test_conversation_task_action_execution import publication_database as publication_database
from test_conversation_task_action_execution import routing_database as routing_database
from test_conversation_task_action_execution import runtime_database as runtime_database
from test_conversation_task_action_execution import task_action_database as task_action_database
from test_conversation_task_action_execution import task_action_scenario as task_action_scenario
from test_conversation_task_action_execution import turn_database as turn_database
from test_platform_integration import http_json, live_gateway, live_platform
from test_platform_integration import (
    installed_forwarding_gateway as installed_forwarding_gateway,
)
from test_runtime_task_effects import Record, TaskEngine

pytestmark = pytest.mark.integration


def test_real_gateway_task_confirmation_completes_the_same_my_work_task_once(
    installed_forwarding_gateway: Path,
    task_action_scenario: TaskActionScenario,
    tmp_path: Path,
) -> None:
    scenario = task_action_scenario
    owner = scenario.source.subject
    IdentityService(PostgresIdentityRepository(scenario.dsn)).bind_identity(
        platform_user_id=owner.id, issuer="https://http.example.test", subject="admin"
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
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    execution = ConversationActionExecution(
        PostgresActionExecutionRepository(scenario.dsn), confirmations
    )
    context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
    app.state.conversation_actions = confirmations
    app.state.conversation_action_execution = execution
    app.state.gateway_forward_verifier = GatewayForwardVerifier(forward_key)
    queries = scenario.source.services.testing.queries
    runtime = queries.human.runtime
    original = queries.human.tasks.task(scenario.task.id)
    original_instance = runtime.instance(original.instance_id)
    original_instances = tuple(instance.id for instance in runtime.list_instances())
    before = (runtime.pending_commands(), runtime.outbox())
    assert original in queries.my_work(owner).items
    scenario.routing.run(scenario.turn.id)
    path = f"/v1/conversations/{scenario.conversation.id}/turns/{scenario.turn.id}/action-offers"
    body = {
        "publication_id": str(scenario.publication_id),
        "target": {"kind": "task_action", "task_id": str(original.id)},
        "expected_task_revision": original.revision,
        "fields": {str(scenario.source.version.blueprint.fields[0].id): "Reviewed through chat"},
        "comment": "Explicit Human task confirmation",
        "expected_conversation_revision": scenario.conversation.revision,
        "idempotency_key": "real-gateway-task-offer",
    }
    assert access_request(app, "POST", path, body)[0] == 401
    for field, value in (("actor_id", str(owner.id)), ("action", "complete"), ("confirmed", True)):
        assert (
            access_request(app, "POST", path, {**body, field: value}, bearer("admin-token"))[0]
            == 422
        )
    status, offer = access_request(app, "POST", path, body, bearer("admin-token"))
    assert status == 201 and isinstance(offer, dict), offer
    assert offer["request"]["target"] == {"kind": "task_action", "task_id": str(original.id)}
    assert queries.human.tasks.task(original.id) == original
    assert (runtime.pending_commands(), runtime.outbox()) == before
    confirm_path = f"/v1/conversation-action-offers/{offer['id']}/confirm"
    confirm = {
        "offer_hash": offer["integrity_hash"],
        "expected_conversation_revision": scenario.conversation.revision,
        "idempotency_key": "real-gateway-task-confirm",
    }
    assert access_request(app, "POST", confirm_path, confirm, bearer("admin-token"))[0] == 422
    status, result = access_request(
        app, "POST", confirm_path, {**confirm, "confirmed": True}, bearer("admin-token")
    )
    assert status == 201, result
    invocation = ConfirmedActionInvocation.model_validate(result)
    assert invocation.owner_id == owner.id
    assert queries.human.tasks.task(original.id) == original
    assert (runtime.pending_commands(), runtime.outbox()) == before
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
        dispatcher = ConversationActionDispatcher(execution, gateway_endpoint, context_key)
        transport = dispatcher.dispatch(invocation.id)
        assert transport.status == "success" and not transport.outcome_unknown
        pending = execution.receipt(invocation.id, subject=owner, trace_id=uuid4())
        assert pending.result.state == "pending"
        assert transport.data == pending.model_dump(mode="json")
        link = execution.repository.get(invocation.id)
        command = runtime.receipt(link.command_id)
        assert command.kind == "task" and command.target_id == original.id
        assert command.actor_id == owner.id
        assert link.instance_id == original.instance_id
        assert runtime.instance(original.instance_id) == original_instance
        engine = TaskEngine()
        engine.record = Record(
            id=scenario.observation.engine_task_id,
            definition_id=scenario.observation.definition_id,
            instance_id=scenario.observation.process_instance_id,
        )
        worker = TaskDispatcher(queries.actions, engine, admission=execution)
        completed = worker.dispatch(command.id)
        assert completed.state == "succeeded" and engine.writes == 1
        task = queries.human.tasks.task(original.id)
        assert task.id == original.id and task.state == "completed"
        assert task.pending_command_id is None and task in queries.my_work(owner).items
        interaction = queries.interaction(task.id, owner)
        assert interaction.task == task and all(
            not action.enabled for action in interaction.actions
        )
        assert runtime.instance(original.instance_id).source == original_instance.source
        current = execution.receipt(invocation.id, subject=owner, trace_id=uuid4())
        assert current.result.state == "succeeded" and current.result_ref == pending.result_ref
        assert http_json(
            platform_endpoint + f"/v1/conversation-action-invocations/{invocation.id}/receipt",
            token="admin-token",
        ) == current.model_dump(mode="json")
        assert dispatcher.dispatch(invocation.id) == transport
        assert worker.dispatch(command.id) == completed
        assert engine.writes == 1
        assert tuple(instance.id for instance in runtime.list_instances()) == original_instances
        assert len(execution.repository.events(invocation.id)) == 1
        assert http_json(gateway_endpoint + "/health")["active_executions"] == 0
    assert confirmations.repository.get(invocation.id) == invocation
