"""Exact Agent TEST admission is repeated at the actual signed callback, not just preflight."""

import secrets
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import uuid4

import pytest
from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationRequest,
    StartActionPreparation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.action_projection import StartTarget
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.runtime_action_test_admission import AgentRuntimeActionTestAdmission
from agent_platform_api.agent.runtime_action_test_worker import AgentRuntimeActionTestWorker
from agent_platform_api.agent.runtime_action_testing import AgentRuntimeActionTesting
from agent_platform_api.agent.runtime_evidence import AgentRuntimeTesting
from agent_platform_api.agent.runtime_evidence_domain import AgentRuntimeTestRequest
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.main import create_app
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.agent_runtime_action_test_repository import (
    PostgresAgentRuntimeActionTestRepository,
)
from agent_platform_api.persistence.agent_runtime_evidence_repository import (
    PostgresAgentRuntimeEvidenceRepository,
)
from fastapi import Request, Response
from test_access_http import SyntheticVerifier
from test_agent_router_security import RecordingIntent
from test_agent_runtime_action_test_integration import (
    action_confirmation_database as action_confirmation_database,
)
from test_agent_runtime_action_test_integration import (
    action_execution_database as action_execution_database,
)
from test_agent_runtime_action_test_integration import agent_database as agent_database
from test_agent_runtime_action_test_integration import (
    conversation_database as conversation_database,
)
from test_agent_runtime_action_test_integration import database as database
from test_agent_runtime_action_test_integration import entry_database as entry_database
from test_agent_runtime_action_test_integration import modeling_database as modeling_database
from test_agent_runtime_action_test_integration import publication_database as publication_database
from test_agent_runtime_action_test_integration import routing_database as routing_database
from test_agent_runtime_action_test_integration import (
    runtime_action_test_database as runtime_action_test_database,
)
from test_agent_runtime_action_test_integration import runtime_database as runtime_database
from test_agent_runtime_action_test_integration import (
    start_action_scenario as start_action_scenario,
)
from test_agent_runtime_action_test_integration import turn_database as turn_database
from test_conversation_action_confirmation import StartActionScenario
from test_platform_integration import (
    installed_forwarding_gateway as installed_forwarding_gateway,
)
from test_platform_integration import live_gateway_for_capability, live_platform

pytestmark = pytest.mark.integration


def test_actual_action_callback_rechecks_exact_claim_when_configuration_changes_in_flight(
    runtime_action_test_database: str,
    start_action_scenario: StartActionScenario,
    installed_forwarding_gateway: Path,
    tmp_path: Path,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == runtime_action_test_database
    source, owner = scenario.source, scenario.source.other
    conversations = scenario.routing.turns.conversations
    administration = conversations.entry.administration
    configuration = administration.repository.get(scenario.conversation.configuration_id)
    policy = scenario.version.configuration.model_policy
    assert policy is not None
    policies = AgentTestModelPolicies(
        (
            AgentTestModelBinding(
                policy, "bounded-action-intent-test-adapter", "1.0.0", RecordingIntent()
            ),
        )
    )
    testing = AgentRuntimeTesting(
        PostgresAgentRuntimeEvidenceRepository(scenario.dsn),
        conversations.entry,
        source.services.publications,
        policies,
    )
    claim = testing.request(
        configuration.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configuration.revision,
            channel="web",
            user_input="Start the selected Action after I confirm it",
            idempotency_key="midflight-action-test-claim",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    repository = PostgresAgentRuntimeActionTestRepository(scenario.dsn)
    action_testing = AgentRuntimeActionTesting(testing, repository, confirmations)
    execution_repository = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(
        execution_repository,
        confirmations,
        test_admission=AgentRuntimeActionTestAdmission(testing, repository),
    )
    authority = source.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            SyntheticVerifier(),
            authority.authorization,
        )
    )
    context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
    app.state.conversation_actions = confirmations
    app.state.conversation_action_execution = execution
    app.state.gateway_forward_verifier = GatewayForwardVerifier(forward_key)
    forwarded: list[tuple[str, str, str, int]] = []
    changed_revisions: list[int] = []

    @app.middleware("http")
    async def change_configuration_before_actual_callback(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        is_callback = (
            request.method == "POST" and request.url.path == "/internal/agent-invocations/execute"
        )
        if is_callback and not changed_revisions:
            # Simulate a concurrent, independently authorized administrative change after
            # standalone preflight, before the real signed callback's command transaction.
            changed = administration.configure(
                configuration.agent_id,
                configuration.agent_version_id,
                configuration.revision,
                configuration.policy.model_copy(update={"channels": ("web", "h5")}),
                subject=source.subject,
                trace_id=uuid4(),
            )
            changed_revisions.append(changed.revision)
        response = await call_next(request)
        if is_callback:
            forwarded.append(
                (
                    request.headers.get("x-platform-execution-id", ""),
                    request.headers.get("x-platform-trace-id", ""),
                    request.headers.get("x-platform-invocation-mode", ""),
                    response.status_code,
                )
            )
        return response

    runtime = source.services.testing.queries.human.runtime
    original_facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    with (
        live_platform(app) as platform_endpoint,
        live_gateway_for_capability(
            installed_forwarding_gateway,
            tmp_path,
            platform_endpoint,
            context_key,
            forward_key,
            scenario.version.capabilities[0],
            "action",
        ) as gateway_endpoint,
    ):
        worker = AgentRuntimeActionTestWorker(
            action_testing, execution, gateway_endpoint, context_key
        )
        attempt = worker.route(claim.id)
        conversation = conversations.get(attempt.conversation_id, subject=owner, trace_id=uuid4())
        offer = action_testing.prepare(
            claim.id,
            StartActionPreparation(
                publication_id=scenario.publication_id,
                target=StartTarget(deployment_id=scenario.deployment_id),
                fields={str(source.version.blueprint.fields[0].id): "Current configuration only"},
                expected_conversation_revision=conversation.revision,
                idempotency_key="midflight-action-test-offer",
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        invocation = action_testing.confirm(
            claim.id,
            ActionConfirmationRequest(
                offer_hash=offer.integrity_hash,
                expected_conversation_revision=offer.conversation_revision,
                confirmed=True,
                idempotency_key="midflight-action-test-confirmation",
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        # Current guarded preflight passes. Only the actual network callback sees revision+1.
        assert execution.admit_dispatch(invocation.id) == invocation
        assert not changed_revisions and not forwarded
        events = repository.events(claim.id)
        with pytest.raises(AgentError, match="agent_action_test_delivery_unproven"):
            worker.dispatch(claim.id)
        assert changed_revisions == [configuration.revision + 1]
        assert forwarded == [
            (str(invocation.execution_id), str(invocation.trace_id), "action", 409)
        ]
        assert execution_repository.find(invocation.id) is None
        assert execution_repository.events(invocation.id) == ()
        assert repository.delivery(claim.id) is None
        assert repository.events(claim.id) == events
        assert testing.repository.claim(claim.id) == claim
        assert testing.repository.attempt(claim.id) == attempt
        assert testing.repository.result(claim.id) is None
        assert confirmations.repository.offer(offer.id) == offer
        assert confirmations.repository.get(invocation.id) == invocation
        assert (
            runtime.list_instances(),
            runtime.pending_commands(),
            runtime.outbox(),
        ) == original_facts
        # Omitting the Port cannot turn a persisted TEST association into an ordinary Action.
        unconfigured = ConversationActionExecution(execution_repository, confirmations)
        with pytest.raises(AccessDeniedError):
            unconfigured.admit_dispatch(invocation.id)
        assert execution_repository.find(invocation.id) is None
