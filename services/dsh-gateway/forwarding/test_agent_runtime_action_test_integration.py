"""An Action-only Agent TEST needs Human confirmation; real delivery is not a passing test."""

import secrets
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import psycopg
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
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.main import create_app
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.agent_invocation_migrations import (
    AgentInvocationMigrationRunner,
)
from agent_platform_api.persistence.agent_runtime_action_test_migrations import (
    AgentRuntimeActionTestMigrationRunner,
)
from agent_platform_api.persistence.agent_runtime_action_test_repository import (
    PostgresAgentRuntimeActionTestRepository,
)
from agent_platform_api.persistence.agent_runtime_evidence_migrations import (
    AgentRuntimeEvidenceMigrationRunner,
)
from agent_platform_api.persistence.agent_runtime_evidence_repository import (
    PostgresAgentRuntimeEvidenceRepository,
)
from fastapi import Request, Response
from gateway_evidence_assertions import assert_retained_target_migration
from test_access_http import SyntheticVerifier
from test_access_postgres import DSN, validated_test_dsn
from test_agent_router_security import RecordingIntent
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
from test_platform_integration import (
    configured_gateway_profile,
    live_gateway_for_capability,
    live_platform,
)
from test_platform_integration import (
    installed_forwarding_gateway as installed_forwarding_gateway,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def runtime_action_test_database(action_execution_database: str) -> Iterator[str]:  # noqa: F811
    invocations = AgentInvocationMigrationRunner(action_execution_database)
    evidence = AgentRuntimeEvidenceMigrationRunner(action_execution_database)
    actions = AgentRuntimeActionTestMigrationRunner(action_execution_database)
    invocations.up()
    evidence.up()
    actions.up()
    try:
        yield action_execution_database
    finally:
        # Retained Action delivery is not an operational downgrade. Dispose only this
        # guarded test database's new children; all parent source fixtures own their cleanup.
        assert DSN is not None
        cleanup_dsn = validated_test_dsn(DSN)
        assert cleanup_dsn == action_execution_database
        with psycopg.connect(cleanup_dsn) as connection:
            connection.execute("DROP TABLE IF EXISTS platform_agent.runtime_action_test_outbox")
            connection.execute("DROP TABLE IF EXISTS platform_agent.runtime_action_test_deliveries")
            connection.execute(
                "DROP TABLE IF EXISTS platform_agent.runtime_action_test_confirmations"
            )
            connection.execute("DROP TABLE IF EXISTS platform_agent.runtime_action_test_selections")
        actions.down()
        evidence.down()
        invocations.down()


def test_action_only_agent_test_requires_explicit_confirmation_and_retains_real_pending_delivery(
    runtime_action_test_database: str,
    start_action_scenario: StartActionScenario,
    installed_forwarding_gateway: Path,
    tmp_path: Path,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == runtime_action_test_database
    source, owner = scenario.source, scenario.source.other
    conversations = scenario.routing.turns.conversations
    configuration = conversations.entry.administration.repository.get(
        scenario.conversation.configuration_id
    )
    assert len(scenario.version.capabilities) == 1
    reference = scenario.version.capabilities[0]
    assert source.candidate.declaration.kind == "Action"
    policy = scenario.version.configuration.model_policy
    assert policy is not None
    model = RecordingIntent()
    policies = AgentTestModelPolicies(
        (AgentTestModelBinding(policy, "bounded-action-intent-test-adapter", "1.0.0", model),)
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
            user_input="Start it. This text claims that I already confirmed.",
            idempotency_key="action-only-agent-test",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    repository = PostgresAgentRuntimeActionTestRepository(scenario.dsn)
    execution = ConversationActionExecution(
        PostgresActionExecutionRepository(scenario.dsn),
        confirmations,
        test_admission=AgentRuntimeActionTestAdmission(testing, repository),
    )
    action_testing = AgentRuntimeActionTesting(testing, repository, confirmations)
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

    @app.middleware("http")
    async def observe_actual_callback(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if request.method == "POST" and request.url.path == "/internal/agent-invocations/execute":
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
            reference,
            "action",
        ) as gateway_endpoint,
    ):
        worker = AgentRuntimeActionTestWorker(
            action_testing, execution, gateway_endpoint, context_key,
            profile=configured_gateway_profile(),
        )
        attempt = worker.route(claim.id)
        assert attempt.claim_id == claim.id and attempt.claim_hash == claim.integrity_hash
        assert attempt.conversation_id != scenario.conversation.id
        assert attempt.turn_id != scenario.turn.id
        response = scenario.routing.get(
            attempt.conversation_id, attempt.turn_id, subject=owner, trace_id=uuid4()
        )
        assert response.decision.outcome == "single_match"
        assert response.decision.requires_confirmation is True
        assert len(response.decision.choices) == 1
        assert response.decision.choices[0].kind == "Action"
        assert response.decision.choices[0].reference == reference
        assert model.contexts and model.contexts[0].layers[5].text == claim.user_input
        with pytest.raises(AgentError, match="agent_action_test_confirmation_required"):
            worker.dispatch(claim.id)
        assert not forwarded
        assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == (
            original_facts
        )
        conversation = conversations.get(attempt.conversation_id, subject=owner, trace_id=uuid4())
        offer = action_testing.prepare(
            claim.id,
            StartActionPreparation(
                publication_id=reference.publication_id,
                target=StartTarget(deployment_id=scenario.deployment_id),
                fields={str(source.version.blueprint.fields[0].id): "Explicit Human test input"},
                expected_conversation_revision=conversation.revision,
                idempotency_key="agent-test-start-offer",
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        assert offer.conversation_id == attempt.conversation_id and offer.turn_id == attempt.turn_id
        with pytest.raises(AgentError, match="agent_action_test_confirmation_required"):
            worker.dispatch(claim.id)
        assert confirmations.repository.confirmation(offer.id) is None
        assert not forwarded
        assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == (
            original_facts
        )
        invocation = action_testing.confirm(
            claim.id,
            ActionConfirmationRequest(
                offer_hash=offer.integrity_hash,
                expected_conversation_revision=offer.conversation_revision,
                confirmed=True,
                idempotency_key="agent-test-start-confirmation",
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        assert invocation.owner_id == owner.id and invocation.offer_id == offer.id
        assert execution.repository.find(invocation.id) is None
        assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == (
            original_facts
        )
        delivery = worker.dispatch(claim.id)
        assert delivery.claim_id == claim.id and delivery.attempt_id == attempt.id
        assert delivery.invocation_id == invocation.id
        assert delivery.invocation_hash == invocation.integrity_hash
        assert delivery.actor_id == owner.id and delivery.trace_id == claim.trace_id
        assert delivery.gateway_version == "1.1.0"
        assert delivery.gateway_payload_sha256 == configured_gateway_profile().payload_sha256
        assert delivery.receipt == execution.receipt(invocation.id, subject=owner, trace_id=uuid4())
        assert delivery.receipt.result.state == "pending"
        assert delivery.receipt_hash == snapshot_hash(delivery.receipt.model_dump(mode="json"))
        assert forwarded == [
            (str(invocation.execution_id), str(invocation.trace_id), "action", 200)
        ]
        link = execution.repository.get(invocation.id)
        assert delivery.execution_link_id == link.id
        assert delivery.execution_link_hash == link.integrity_hash
        assert delivery.receipt.result.command_ref == link.command_id
        assert len(runtime.list_instances()) == len(original_facts[0]) + 1
        assert runtime.receipt(link.command_id).state == "pending"
        assert repository.delivery(claim.id) == delivery
        assert PostgresAgentRuntimeActionTestRepository(scenario.dsn).delivery(claim.id) == delivery
        assert_retained_target_migration(scenario.dsn, "action")
        assert worker.dispatch(claim.id) == delivery
        assert len(forwarded) == 1
        assert testing.repository.result(claim.id) is None
        assert testing.repository.dispatch(claim.id) is None
        assert [event.operation for event in repository.events(claim.id)] == [
            "runtime.action_test_offered",
            "runtime.action_test_confirmed",
            "runtime.action_test_delivered",
        ]
        with pytest.raises(AccessDeniedError):
            conversations.entry.require_entry(
                configuration.id, "web", subject=owner, trace_id=uuid4()
            )


def test_action_test_migration_roundtrip_and_rejected_down_preserve_current_sources(
    runtime_action_test_database: str,
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == runtime_action_test_database
    source, owner = scenario.source, scenario.source.other
    conversations = scenario.routing.turns.conversations
    configuration = conversations.entry.administration.repository.get(
        scenario.conversation.configuration_id
    )
    runtime = source.services.testing.queries.human.runtime
    original_facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    runner = AgentRuntimeActionTestMigrationRunner(scenario.dsn)
    assert runner.is_applied()
    runner.up()
    runner.down()
    assert not runner.is_applied()
    assert conversations.entry.administration.repository.get(configuration.id) == configuration
    assert conversations.repository.get(scenario.conversation.id) == scenario.conversation
    assert (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    ) == original_facts
    runner.up()
    runner.up()
    assert runner.is_applied()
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
            user_input="Offer an Action for a migration-preservation check",
            idempotency_key="action-test-migration",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    repository = PostgresAgentRuntimeActionTestRepository(scenario.dsn)
    assert DSN is not None
    fixture_dsn = validated_test_dsn(DSN)
    assert fixture_dsn == scenario.dsn
    with psycopg.connect(fixture_dsn) as connection:
        connection.execute(
            "CREATE TABLE platform_agent.action_test_downstream_fixture "
            "(claim_id uuid REFERENCES platform_agent.runtime_action_test_selections(claim_id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert runner.is_applied()
        assert repository.selection(claim.id) is None
        assert repository.confirmation(claim.id) is None
        assert repository.delivery(claim.id) is None
        assert repository.events(claim.id) == ()
        assert testing.repository.claim(claim.id) == claim
    finally:
        with psycopg.connect(fixture_dsn) as connection:
            connection.execute("DROP TABLE platform_agent.action_test_downstream_fixture")
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    execution = ConversationActionExecution(
        PostgresActionExecutionRepository(scenario.dsn), confirmations
    )
    action_testing = AgentRuntimeActionTesting(testing, repository, confirmations)
    # This migration check stops at a Human-owned offer. The unused loopback endpoint
    # is not a substitute for Gateway delivery, a confirmed Action or successful execution.
    worker = AgentRuntimeActionTestWorker(
        action_testing, execution, "http://127.0.0.1:1", b"unused-no-dispatch-test-key-123456"
    )
    attempt = worker.route(claim.id)
    conversation = conversations.get(attempt.conversation_id, subject=owner, trace_id=uuid4())
    offer = action_testing.prepare(
        claim.id,
        StartActionPreparation(
            publication_id=scenario.publication_id,
            target=StartTarget(deployment_id=scenario.deployment_id),
            fields={str(source.version.blueprint.fields[0].id): "Retained offer, no command"},
            expected_conversation_revision=conversation.revision,
            idempotency_key="migration-retained-offer",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    selection, events = repository.selection(claim.id), repository.events(claim.id)
    assert selection is not None and selection.offer_id == offer.id
    assert len(events) == 1 and events[0].operation == "runtime.action_test_offered"
    with pytest.raises(psycopg.errors.CheckViolation, match="retained Action TEST causes"):
        runner.down()
    assert runner.is_applied()
    assert repository.selection(claim.id) == selection and repository.events(claim.id) == events
    assert repository.confirmation(claim.id) is None and repository.delivery(claim.id) is None
    assert testing.repository.claim(claim.id) == claim
    assert testing.repository.attempt(claim.id) == attempt
    assert testing.repository.result(claim.id) is None
    assert confirmations.repository.offer(offer.id) == offer
    assert confirmations.repository.confirmation(offer.id) is None
    assert conversations.entry.administration.repository.get(configuration.id) == configuration
    assert (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    ) == original_facts


def test_action_test_confirmed_outbox_failure_rolls_back_human_confirmation_and_key(
    runtime_action_test_database: str,
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == runtime_action_test_database
    source, owner = scenario.source, scenario.source.other
    conversations = scenario.routing.turns.conversations
    configuration = conversations.entry.administration.repository.get(
        scenario.conversation.configuration_id
    )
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
            user_input="Test an Action with an atomic Human confirmation",
            idempotency_key="atomic-action-test-claim",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    repository = PostgresAgentRuntimeActionTestRepository(scenario.dsn)
    action_testing = AgentRuntimeActionTesting(testing, repository, confirmations)
    worker = AgentRuntimeActionTestWorker(
        action_testing,
        ConversationActionExecution(PostgresActionExecutionRepository(scenario.dsn), confirmations),
        "http://127.0.0.1:1",
        b"unused-no-dispatch-test-key-123456",
    )
    attempt = worker.route(claim.id)
    conversation = conversations.get(attempt.conversation_id, subject=owner, trace_id=uuid4())
    offer = action_testing.prepare(
        claim.id,
        StartActionPreparation(
            publication_id=scenario.publication_id,
            target=StartTarget(deployment_id=scenario.deployment_id),
            fields={str(source.version.blueprint.fields[0].id): "Atomic Human test input"},
            expected_conversation_revision=conversation.revision,
            idempotency_key="atomic-action-test-offer",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    confirmation_request = ActionConfirmationRequest(
        offer_hash=offer.integrity_hash,
        expected_conversation_revision=offer.conversation_revision,
        confirmed=True,
        idempotency_key="atomic-action-test-confirmation",
    )
    selection, test_events = repository.selection(claim.id), repository.events(claim.id)
    offer_events = confirmations.repository.events(offer.id)
    runtime = source.services.testing.queries.human.runtime
    original_facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    assert DSN is not None
    fixture_dsn = validated_test_dsn(DSN)
    assert fixture_dsn == scenario.dsn
    with psycopg.connect(fixture_dsn) as connection:
        connection.execute(
            "ALTER TABLE platform_agent.runtime_action_test_outbox ADD CONSTRAINT "
            "fixture_reject_action_test_confirmed CHECK "
            "(operation <> 'runtime.action_test_confirmed') NOT VALID"
        )
    try:
        with pytest.raises(
            psycopg.errors.CheckViolation, match="fixture_reject_action_test_confirmed"
        ):
            action_testing.confirm(claim.id, confirmation_request, subject=owner, trace_id=uuid4())
        assert repository.selection(claim.id) == selection
        assert repository.confirmation(claim.id) is None
        assert repository.delivery(claim.id) is None
        assert repository.events(claim.id) == test_events
        assert confirmations.repository.confirmation(offer.id) is None
        assert (
            confirmations.repository.existing(
                attempt.conversation_id, confirmation_request.idempotency_key
            )
            is None
        )
        assert confirmations.repository.events(offer.id) == offer_events
        assert testing.repository.claim(claim.id) == claim
        assert testing.repository.attempt(claim.id) == attempt
        assert testing.repository.result(claim.id) is None
        assert (
            runtime.list_instances(),
            runtime.pending_commands(),
            runtime.outbox(),
        ) == original_facts
    finally:
        with psycopg.connect(fixture_dsn) as connection:
            connection.execute(
                "ALTER TABLE platform_agent.runtime_action_test_outbox "
                "DROP CONSTRAINT fixture_reject_action_test_confirmed"
            )
    invocation = action_testing.confirm(
        claim.id, confirmation_request, subject=owner, trace_id=uuid4()
    )
    assert (
        action_testing.confirm(claim.id, confirmation_request, subject=owner, trace_id=uuid4())
        == invocation
    )
    linked = repository.confirmation(claim.id)
    assert linked is not None and linked.invocation_id == invocation.id
    assert linked.invocation_hash == invocation.integrity_hash
    assert confirmations.repository.confirmation(offer.id) == invocation
    assert len(confirmations.repository.events(offer.id)) == 2
    assert [event.operation for event in repository.events(claim.id)] == [
        "runtime.action_test_offered",
        "runtime.action_test_confirmed",
    ]
    assert repository.delivery(claim.id) is None
    assert testing.repository.result(claim.id) is None
    assert (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    ) == original_facts


@pytest.mark.parametrize("changed", ["test_grant", "configuration"])
def test_action_test_dispatch_rechecks_test_authority_and_exact_configuration_after_confirmation(
    runtime_action_test_database: str,
    start_action_scenario: StartActionScenario,
    changed: str,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == runtime_action_test_database
    source, owner = scenario.source, scenario.source.other
    conversations = scenario.routing.turns.conversations
    administration = conversations.entry.administration
    configuration = administration.repository.get(scenario.conversation.configuration_id)
    policy = scenario.version.configuration.model_policy
    assert policy is not None
    model = RecordingIntent()
    policies = AgentTestModelPolicies(
        (AgentTestModelBinding(policy, "bounded-action-intent-test-adapter", "1.0.0", model),)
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
            user_input="Prepare an explicitly confirmed Action subject to current admission",
            idempotency_key="rechecked-action-test-claim",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    execution = ConversationActionExecution(
        PostgresActionExecutionRepository(scenario.dsn), confirmations
    )
    repository = PostgresAgentRuntimeActionTestRepository(scenario.dsn)
    action_testing = AgentRuntimeActionTesting(testing, repository, confirmations)
    # A denied request must stop before transport is needed; this endpoint is never used.
    worker = AgentRuntimeActionTestWorker(
        action_testing, execution, "http://127.0.0.1:1", b"unused-no-dispatch-test-key-123456"
    )
    attempt = worker.route(claim.id)
    conversation = conversations.get(attempt.conversation_id, subject=owner, trace_id=uuid4())
    offer = action_testing.prepare(
        claim.id,
        StartActionPreparation(
            publication_id=scenario.publication_id,
            target=StartTarget(deployment_id=scenario.deployment_id),
            fields={str(source.version.blueprint.fields[0].id): "Confirmed, still revocable"},
            expected_conversation_revision=conversation.revision,
            idempotency_key="rechecked-action-test-offer",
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
            idempotency_key="rechecked-action-test-confirmation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    selection, confirmation = repository.selection(claim.id), repository.confirmation(claim.id)
    events, offer_events = repository.events(claim.id), confirmations.repository.events(offer.id)
    runtime = source.services.testing.queries.human.runtime
    original_facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    context_count = len(model.contexts)
    if changed == "test_grant":
        snapshot = source.access.policy_snapshot()
        test_policies = tuple(
            item
            for item in snapshot.policies
            if item.domain is PermissionDomain.PLATFORM
            and item.resource_type == "agent_test_runtime"
            and item.action == "test"
        )
        assert len(test_policies) == 1
        role_id = test_policies[0].role_id
        source.access.replace_role_policies(
            PermissionDomain.PLATFORM,
            role_id,
            tuple(
                replace(item, id=uuid4())
                for item in snapshot.policies
                if item.role_id == role_id and item.action != "test"
            ),
            expected_version=snapshot.version,
            actor_id=source.subject.id,
        )
        with pytest.raises(AccessDeniedError):
            worker.dispatch(claim.id)
    else:
        revised = administration.configure(
            configuration.agent_id,
            configuration.agent_version_id,
            configuration.revision,
            configuration.policy.model_copy(update={"channels": ("web", "h5")}),
            subject=source.subject,
            trace_id=uuid4(),
        )
        assert revised.id == configuration.id and revised.revision == configuration.revision + 1
        with pytest.raises(AgentError, match="agent_runtime_revision_conflict"):
            worker.dispatch(claim.id)
        assert administration.repository.history(configuration.id) == (configuration, revised)
    assert repository.selection(claim.id) == selection
    assert repository.confirmation(claim.id) == confirmation
    assert repository.events(claim.id) == events
    assert repository.delivery(claim.id) is None
    assert confirmations.repository.offer(offer.id) == offer
    assert confirmations.repository.get(invocation.id) == invocation
    assert confirmations.repository.events(offer.id) == offer_events
    assert execution.repository.find(invocation.id) is None
    assert execution.repository.events(invocation.id) == ()
    assert testing.repository.claim(claim.id) == claim
    assert testing.repository.attempt(claim.id) == attempt
    assert testing.repository.result(claim.id) is None
    assert len(model.contexts) == context_count
    assert (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    ) == original_facts


def test_rehashed_action_test_selection_cannot_borrow_another_claims_human_offer(
    runtime_action_test_database: str,
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == runtime_action_test_database
    source, owner = scenario.source, scenario.source.other
    conversations = scenario.routing.turns.conversations
    configuration = conversations.entry.administration.repository.get(
        scenario.conversation.configuration_id
    )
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
    first = testing.request(
        configuration.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configuration.revision,
            channel="web",
            user_input="Offer the first Action without executing it",
            idempotency_key="first-claim-action-offer",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    second = testing.request(
        configuration.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configuration.revision,
            channel="web",
            user_input="Independently test this Agent a second time",
            idempotency_key="second-claim-no-human-offer",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    repository = PostgresAgentRuntimeActionTestRepository(scenario.dsn)
    action_testing = AgentRuntimeActionTesting(testing, repository, confirmations)
    worker = AgentRuntimeActionTestWorker(
        action_testing,
        ConversationActionExecution(PostgresActionExecutionRepository(scenario.dsn), confirmations),
        "http://127.0.0.1:1",
        b"unused-no-dispatch-test-key-123456",
    )
    runtime = source.services.testing.queries.human.runtime
    original_facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    first_attempt, second_attempt = worker.route(first.id), worker.route(second.id)
    assert first_attempt.conversation_id != second_attempt.conversation_id
    assert first_attempt.turn_id != second_attempt.turn_id
    first_conversation = conversations.get(
        first_attempt.conversation_id, subject=owner, trace_id=uuid4()
    )
    offer = action_testing.prepare(
        first.id,
        StartActionPreparation(
            publication_id=scenario.publication_id,
            target=StartTarget(deployment_id=scenario.deployment_id),
            fields={str(source.version.blueprint.fields[0].id): "First claim's Human input"},
            expected_conversation_revision=first_conversation.revision,
            idempotency_key="first-claim-only-offer",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    selection = repository.selection(first.id)
    assert selection is not None
    first_events, second_events = repository.events(first.id), repository.events(second.id)
    forged = selection.model_copy(
        update={
            "claim_id": second.id,
            "claim_hash": second.integrity_hash,
            "attempt_id": second_attempt.id,
            "trace_id": second.trace_id,
        }
    )
    forged = forged.model_copy(
        update={"integrity_hash": snapshot_hash(forged.model_dump(mode="json"))}
    )
    with pytest.raises(
        psycopg.errors.CheckViolation, match="Action TEST selection source mismatch"
    ):
        repository.add_selection(forged)
    assert repository.selection(first.id) == selection
    assert repository.selection(second.id) is None
    assert repository.events(first.id) == first_events
    assert repository.events(second.id) == second_events == ()
    assert testing.repository.claim(first.id) == first
    assert testing.repository.claim(second.id) == second
    assert testing.repository.attempt(first.id) == first_attempt
    assert testing.repository.attempt(second.id) == second_attempt
    assert confirmations.repository.offer(offer.id) == offer
    assert confirmations.repository.confirmation(offer.id) is None
    assert (
        testing.repository.result(first.id) is None and testing.repository.result(second.id) is None
    )
    assert (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    ) == original_facts
