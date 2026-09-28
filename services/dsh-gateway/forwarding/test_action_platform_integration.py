"""Real pinned Gateway Action admission; Workflow effect uses an explicit external test Port."""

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
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from test_access_http import SyntheticVerifier
from test_agent_action_projection import ProjectionEngine
from test_conversation_action_confirmation import StartActionScenario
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
from test_conversation_action_execution import (
    start_action_scenario as start_action_scenario,
)
from test_conversation_action_execution import turn_database as turn_database
from test_conversation_action_migrations import confirmed_start
from test_platform_integration import http_json, live_gateway, live_platform
from test_platform_integration import (
    installed_forwarding_gateway as installed_forwarding_gateway,
)

pytestmark = pytest.mark.integration


def test_real_gateway_action_admission_retains_one_command_and_reads_current_s3_outcome(
    installed_forwarding_gateway: Path,
    action_execution_database: str,
    start_action_scenario: StartActionScenario,
    tmp_path: Path,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == action_execution_database
    owner = scenario.source.other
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
    instances = runtime.list_instances()
    assert execution.repository.find(invocation.id) is None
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
        assert transport.status == "success" and transport.outcome_unknown is False
        pending = execution.receipt(invocation.id, subject=owner, trace_id=uuid4())
        assert pending.result.state == "pending"
        assert transport.data == pending.model_dump(mode="json")
        link = execution.repository.get(invocation.id)
        assert len(runtime.list_instances()) == len(instances) + 1
        engine = ProjectionEngine(runtime.deployment(scenario.deployment_id).process_key)
        assert (
            RuntimeDispatcher(runtime, engine, human.authorization, admission=execution)
            .dispatch(link.command_id)
            .state
            == "succeeded"
        )
        current = execution.receipt(invocation.id, subject=owner, trace_id=uuid4())
        assert current.result.state == "succeeded" and current.result_ref == pending.result_ref
        # The Gateway's retained transport receipt stays pending. Business state is the current
        # S3 command, never a replay of that earlier forwarding acknowledgment.
        assert dispatcher.dispatch(invocation.id) == transport
        assert http_json(
            platform_endpoint + f"/v1/conversation-action-invocations/{invocation.id}/receipt",
            token="admin-token",
        ) == current.model_dump(mode="json")
        assert len(engine.instances) == 1
        assert len(runtime.list_instances()) == len(instances) + 1
        assert http_json(gateway_endpoint + "/health")["active_executions"] == 0
    assert confirmations.repository.get(invocation.id) == invocation
