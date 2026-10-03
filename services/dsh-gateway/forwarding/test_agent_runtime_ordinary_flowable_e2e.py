"""Ordinary Portal entry through real Flowable, after explicit TEST evidence and availability.

Real components: PostgreSQL, pinned forwarding Gateway 1.1.0, Platform services, and the
already running Flowable. Substitutes, isolated to this test: SyntheticVerifier for OIDC and
a marker test_adapter for intent selection. The adapter does not establish model quality.

Query TEST evidence only unlocks availability. Start and Task Action each have their own
Human confirmation, Gateway delivery, and Flowable command. A candidate TEST conversation
and a direct My Work submit are not the paths under test.
"""

import os
import secrets
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationRequest,
    StartActionPreparation,
    TaskActionPreparation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_dispatch import ConversationActionDispatcher
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.action_intents import StartActionInput, TaskActionInput
from agent_platform_api.agent.action_projection import (
    BusinessActionProjection,
    StartTarget,
    TaskTarget,
)
from agent_platform_api.agent.availability import AgentRuntimeAvailability
from agent_platform_api.agent.availability_domain import AgentRuntimeDeployRequest
from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.context import LayeredContext
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.entry import AgentEntryService, AgentRuntimeAdministration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.agent.invocations import AgentInvocationService
from agent_platform_api.agent.model_policy import (
    AgentTestModelBinding,
    AgentTestModelPolicies,
)
from agent_platform_api.agent.router import AgentRouter, IntentClassification
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.runtime_evidence import AgentRuntimeTesting
from agent_platform_api.agent.runtime_evidence_domain import AgentRuntimeTestRequest
from agent_platform_api.agent.runtime_evidence_worker import AgentRuntimeTestWorker
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.agent_availability_migrations import (
    AgentAvailabilityMigrationRunner,
)
from agent_platform_api.persistence.agent_availability_repository import (
    PostgresAgentAvailabilityRepository,
)
from agent_platform_api.persistence.agent_entry_repository import (
    PostgresAgentEntryRepository,
)
from agent_platform_api.persistence.agent_invocation_migrations import (
    AgentInvocationMigrationRunner,
)
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.agent_runtime_evidence_migrations import (
    AgentRuntimeEvidenceMigrationRunner,
)
from agent_platform_api.persistence.agent_runtime_evidence_repository import (
    PostgresAgentRuntimeEvidenceRepository,
)
from agent_platform_api.persistence.conversation_repository import (
    PostgresConversationRepository,
)
from agent_platform_api.persistence.conversation_task_action_migrations import (
    ConversationTaskActionMigrationRunner,
)
from agent_platform_api.persistence.identity_repository import (
    PostgresIdentityRepository,
)
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.runtime_diagnostics import (
    PostgresRuntimeDiagnostics,
)
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from agent_platform_api.role.service import PlatformRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.task_observer import TaskObserver
from gateway_evidence_assertions import assert_retained_target_migration
from publication_fixtures import publication_scenario
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN, validated_test_dsn
from test_agent_assembly import assembly_service, grant_agent_authoring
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
from test_platform_integration import (
    configured_gateway_profile,
    http_json,
    live_gateway_for_bindings,
    live_platform,
)
from test_platform_integration import (
    installed_forwarding_gateway as installed_forwarding_gateway,
)
from workflow_adapter import WorkflowEngineAdapter

pytestmark = pytest.mark.integration

FLOWABLE_URL = "http://127.0.0.1:18090/flowable-rest/service"


class MarkerIntent:
    """Selects one presented capability from a test marker. Not a language-quality model."""

    def classify(self, context: LayeredContext) -> IntentClassification:
        text = context.layers[5].text
        items = context.layers[2].items
        if "query-evidence" in text:
            chosen = [item for item in items if item.kind == "Query"]
        elif "start-process" in text:
            chosen = [item for item in items if item.name == "Start workflow"]
        elif "complete-review" in text:
            chosen = [item for item in items if item.name == "Complete review"]
        else:
            chosen = []
        if len(chosen) != 1:
            return IntentClassification()
        return IntentClassification(
            matching_publication_ids=(chosen[0].reference.publication_id,)
        )


@pytest.fixture
def ordinary_runtime_database(action_execution_database: str) -> Iterator[str]:
    task_actions = ConversationTaskActionMigrationRunner(action_execution_database)
    invocations = AgentInvocationMigrationRunner(action_execution_database)
    evidence = AgentRuntimeEvidenceMigrationRunner(action_execution_database)
    availability = AgentAvailabilityMigrationRunner(action_execution_database)
    task_actions.up()
    invocations.up()
    evidence.up()
    availability.up()
    try:
        yield action_execution_database
    finally:
        availability.down()
        evidence.down()
        invocations.down()
        assert DSN is not None
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "DROP TRIGGER IF EXISTS conversation_task_association "
                "ON platform_runtime.command_admissions"
            )
            connection.execute(
                "DROP TRIGGER IF EXISTS task_action_execution_source "
                "ON platform_agent.action_executions"
            )
            connection.execute(
                "DROP TRIGGER IF EXISTS action_execution_operation "
                "ON platform_agent.action_executions"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_agent.conversation_task_admission_guard()"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_agent.task_action_execution_source_guard()"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_agent.action_execution_operation_guard()"
            )
            connection.execute(
                "DROP TRIGGER IF EXISTS task_action_confirmation_source "
                "ON platform_agent.action_confirmations"
            )
            connection.execute(
                "DROP TRIGGER IF EXISTS task_action_offer_source ON platform_agent.action_offers"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_agent.task_action_confirmation_source_guard()"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_agent.task_action_offer_source_guard()"
            )


def test_ordinary_portal_start_and_task_action_use_real_flowable(
    installed_forwarding_gateway: Path,
    ordinary_runtime_database: str,
    tmp_path: Path,
) -> None:
    user = os.environ.get("S3_FLOWABLE_USER")
    password = os.environ.get("S3_FLOWABLE_PASSWORD")
    if os.environ.get("S3_FLOWABLE_URL") != FLOWABLE_URL or not user or not password:
        pytest.fail("S3_FLOWABLE_URL/USER/PASSWORD required: real Flowable must not be skipped")
    dsn = ordinary_runtime_database
    engine = WorkflowEngineAdapter(FLOWABLE_URL, user, password)
    assert engine.health(str(uuid4())).error is None
    source = publication_scenario(dsn, operations=("instances", "start", "task_action"))
    services = source.services
    starter, reviewer = source.other, source.subject
    human = services.testing.queries.human
    runtime = human.runtime
    query_candidate, start_candidate, task_candidate = (
        source.candidate,
        *source.companions,
    )
    field_id = str(source.version.blueprint.fields[0].id)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    publication_test = roles.create_role(code="ordinary-start-test", name="Start publication test")
    roles.assign_user(publication_test.id, starter.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        publication_test.id,
        (
            PermissionPolicy(
                uuid4(),
                publication_test.id,
                PermissionDomain.PLATFORM,
                "test",
                "business_publication",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=reviewer.id,
    )
    deployed = RuntimeService(runtime, human.versions).deploy(
        source.version.business_id,
        source.version.id,
        actor_id=reviewer.id,
        key="ordinary-flowable-deploy",
        trace_id=uuid4(),
    )
    publication_worker = RuntimeDispatcher(
        runtime, engine, human.authorization, admission=services.actions
    )
    assert publication_worker.dispatch(deployed.id).state == "succeeded"
    services.testing.query(query_candidate.id, subject=reviewer, trace_id=uuid4())
    query_publication = services.publications.publish(
        query_candidate.id, subject=reviewer, trace_id=uuid4()
    )
    publication_start = services.actions.enqueue_test(
        start_candidate.id,
        StartActionInput(
            deployment_id=deployed.target_id,
            confirmed=True,
            idempotency_key="ordinary-publication-start",
            fields={field_id: "Publication start evidence"},
        ),
        subject=starter,
        trace_id=uuid4(),
    )
    assert publication_worker.dispatch(publication_start.command_id).state == "succeeded"
    services.action_testing.record(publication_start.id, subject=starter, trace_id=uuid4())
    start_publication = services.publications.publish(
        start_candidate.id, subject=reviewer, trace_id=uuid4()
    )
    publication_instance = runtime.instance(
        runtime.receipt(publication_start.command_id).target_id
    )
    (publication_task,) = TaskObserver(human, engine).synchronize(publication_instance.id)
    publication_task_command = services.actions.enqueue_test(
        task_candidate.id,
        TaskActionInput(
            task_id=publication_task.id,
            action="complete",
            expected_revision=publication_task.revision,
            idempotency_key="ordinary-publication-complete",
            confirmed=True,
            comment="",
            fields={field_id: "Publication task evidence"},
        ),
        subject=reviewer,
        trace_id=uuid4(),
    )
    assert (
        TaskDispatcher(services.testing.queries.actions, engine, admission=services.actions)
        .dispatch(publication_task_command.command_id)
        .state
        == "succeeded"
    )
    services.action_testing.record(
        publication_task_command.id, subject=reviewer, trace_id=uuid4()
    )
    task_publication = services.publications.publish(
        task_candidate.id, subject=reviewer, trace_id=uuid4()
    )
    grant_agent_authoring(dsn, source)
    assembly = assembly_service(dsn, source)
    policy = ResourceReference(resource_id=uuid4(), version="ordinary-marker/1")
    agent = assembly.create(
        AgentConfiguration(
            name="Ordinary runtime agent",
            instruction="Offer the marked capability. The marker is not confirmation.",
            publication_ids=(query_publication.id, start_publication.id, task_publication.id),
            model_policy=policy,
        ),
        subject=reviewer,
        trace_id=uuid4(),
    )
    version = assembly.freeze(agent.id, agent.revision, subject=reviewer, trace_id=uuid4())
    entry_role = roles.create_role(code="ordinary-runtime-entry", name="Ordinary runtime entry")
    roles.assign_user(entry_role.id, reviewer.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        entry_role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                entry_role.id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("test", "deploy")
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=reviewer.id,
    )
    administration = AgentRuntimeAdministration(
        PostgresAgentEntryRepository(dsn),
        assembly.repository,
        assembly.authority,
        PostgresBusinessRoleRepository(dsn),
    )
    configured = administration.configure(
        agent.id,
        version.id,
        0,
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(starter.id, reviewer.id)),
            test_audience_user_ids=(starter.id, reviewer.id),
            channels=("web",),
        ),
        subject=reviewer,
        trace_id=uuid4(),
    )
    availability = AgentRuntimeAvailability(
        PostgresAgentAvailabilityRepository(dsn),
        administration,
        PostgresAgentRuntimeEvidenceRepository(dsn),
        PostgresAgentInvocationRepository(dsn),
        services.publications,
        AgentTestModelPolicies(
            (AgentTestModelBinding(policy, "ordinary-marker-adapter", "1.0.0", MarkerIntent()),)
        ),
    )
    conversations = ConversationService(
        PostgresConversationRepository(dsn), AgentEntryService(administration, availability)
    )
    with pytest.raises(AccessDeniedError):
        conversations.create_test(
            ConversationRequest(
                configuration_id=configured.id,
                channel="web",
                title="Starter has no TEST administration",
                idempotency_key="starter-cannot-use-test-entry",
            ),
            subject=starter,
            trace_id=uuid4(),
        )
    turns = ConversationTurns(PostgresTurnRepository(dsn), conversations)
    projection = BusinessActionProjection(
        services.publications, services.testing.queries, services.testing.authorization
    )
    queries = BusinessCapabilityQueries(
        services.publications, services.testing.queries, services.testing.authorization
    )
    model = availability.model_policies.resolve(
        policy, pool="agent_runtime", task="intent_classification", environment="TEST"
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(dsn),
        turns,
        AgentRouter(conversations, queries, model, actions=projection),
        model_evidence="test_adapter",
    )
    testing = AgentRuntimeTesting(
        availability.evidence,
        conversations.entry,
        services.publications,
        availability.model_policies,
    )
    claim = testing.request(
        configured.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configured.revision,
            channel="web",
            user_input="query-evidence",
            idempotency_key="ordinary-agent-query-evidence",
        ),
        subject=reviewer,
        trace_id=uuid4(),
    )
    invocations = AgentInvocationService(
        PostgresAgentInvocationRepository(dsn), routing, queries
    )
    IdentityService(PostgresIdentityRepository(dsn)).bind_identity(
        platform_user_id=starter.id, issuer="https://http.example.test", subject="admin"
    )
    authority = services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            SyntheticVerifier(),
            authority.authorization,
        )
    )
    app.state.conversation_service = conversations
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(dsn), routing, projection
    )
    execution = ConversationActionExecution(
        PostgresActionExecutionRepository(dsn), confirmations
    )
    app.state.conversation_actions = confirmations
    app.state.conversation_action_execution = execution
    app.state.agent_invocations = invocations
    denied, _ = access_request(
        app,
        "POST",
        "/v1/conversations",
        {
            "configuration_id": str(configured.id),
            "channel": "web",
            "title": "Closed before explicit availability",
            "idempotency_key": "ordinary-before-availability",
        },
        bearer("admin-token"),
    )
    assert denied == 403
    context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
    app.state.gateway_forward_verifier = GatewayForwardVerifier(forward_key)
    capabilities = {item.publication_id: item for item in version.capabilities}
    with (
        live_platform(app) as platform_endpoint,
        live_gateway_for_bindings(
            installed_forwarding_gateway,
            tmp_path,
            platform_endpoint,
            context_key,
            forward_key,
            (
                (capabilities[query_publication.id], "query"),
                (capabilities[start_publication.id], "action"),
                (capabilities[task_publication.id], "action"),
            ),
        ) as gateway_endpoint,
    ):
        evidence = AgentRuntimeTestWorker(
            testing, invocations, gateway_endpoint, context_key,
            profile=configured_gateway_profile(),
        ).run(
            claim.id
        )
        assert evidence.state == "passed" and evidence.coverage.kind == "selected_query"
        assert evidence.gateway_payload_sha256 == configured_gateway_profile().payload_sha256
        assert PostgresAgentRuntimeEvidenceRepository(dsn).result(claim.id) == evidence
        assert_retained_target_migration(dsn, "query")
        assert evidence.coverage.capability == capabilities[query_publication.id]
        assert claim.agent_version_id == version.id and evidence.claim_id == claim.id
        evidence_conversation = conversations.get(
            evidence.conversation_id, subject=reviewer, trace_id=uuid4()
        )
        assert evidence_conversation.mode == "candidate_test"
        still_closed, _ = access_request(
            app,
            "POST",
            "/v1/conversations",
            {
                "configuration_id": str(configured.id),
                "channel": "web",
                "title": "Evidence is not availability",
                "idempotency_key": "ordinary-evidence-is-not-entry",
            },
            bearer("admin-token"),
        )
        assert still_closed == 403
        availability.deploy(
            configured.id,
            AgentRuntimeDeployRequest(
                expected_configuration_revision=configured.revision,
                expected_availability_revision=0,
                result_id=evidence.id,
            ),
            subject=reviewer,
            trace_id=uuid4(),
        )
        opened, starter_body = access_request(
            app,
            "POST",
            "/v1/conversations",
            {
                "configuration_id": str(configured.id),
                "channel": "web",
                "title": "Ordinary start",
                "idempotency_key": "ordinary-portal-start",
            },
            bearer("admin-token"),
        )
        assert opened == 201 and isinstance(starter_body, dict)
        assert starter_body["mode"] == "runtime"
        assert starter_body["id"] != str(evidence.conversation_id)
        listed, portal = access_request(
            app, "GET", "/v1/conversations", headers=bearer("admin-token")
        )
        assert listed == 200 and isinstance(portal, list)
        assert [item["id"] for item in portal if isinstance(item, dict)] == [starter_body["id"]]
        reviewer_opened, reviewer_body = access_request(
            app,
            "POST",
            "/v1/conversations",
            {
                "configuration_id": str(configured.id),
                "channel": "web",
                "title": "Ordinary review",
                "idempotency_key": "ordinary-portal-review",
            },
            bearer("reader-token"),
        )
        assert reviewer_opened == 201 and isinstance(reviewer_body, dict)
        assert reviewer_body["mode"] == "runtime"
        assert reviewer_body["id"] != str(evidence.conversation_id)
        reviewer_portal_status, reviewer_portal = access_request(
            app, "GET", "/v1/conversations", headers=bearer("reader-token")
        )
        assert reviewer_portal_status == 200 and isinstance(reviewer_portal, list)
        reviewer_ids = [item["id"] for item in reviewer_portal if isinstance(item, dict)]
        assert reviewer_body["id"] in reviewer_ids
        assert str(evidence.conversation_id) in reviewer_ids
        assert all(
            item["mode"] == "runtime"
            for item in reviewer_portal
            if isinstance(item, dict) and item["id"] == reviewer_body["id"]
        )
        starter_conversation = conversations.get(
            UUID(str(starter_body["id"])), subject=starter, trace_id=uuid4()
        )
        reviewer_conversation = conversations.get(
            UUID(str(reviewer_body["id"])), subject=reviewer, trace_id=uuid4()
        )
        assert starter_conversation.mode == reviewer_conversation.mode == "runtime"
        starter_turn = turns.send(
            starter_conversation.id,
            MessageRequest(
                expected_conversation_revision=starter_conversation.revision,
                idempotency_key="ordinary-start-message",
                text="start-process",
            ),
            subject=starter,
            trace_id=uuid4(),
        )
        start_route = routing.run(starter_turn.id)
        assert start_route.decision.outcome == "single_match"
        assert start_route.decision.choices[0].kind == "Action"
        assert start_route.decision.choices[0].reference.publication_id == start_publication.id
        instances_before = len(runtime.list_instances())
        start_offer = confirmations.prepare(
            starter_conversation.id,
            starter_turn.id,
            StartActionPreparation(
                publication_id=start_publication.id,
                target=StartTarget(deployment_id=deployed.target_id),
                fields={field_id: "Ordinary start input"},
                expected_conversation_revision=starter_conversation.revision,
                idempotency_key="ordinary-start-offer",
            ),
            subject=starter,
            trace_id=uuid4(),
        )
        assert len(runtime.list_instances()) == instances_before
        start_invocation = confirmations.confirm(
            start_offer.id,
            ActionConfirmationRequest(
                offer_hash=start_offer.integrity_hash,
                expected_conversation_revision=starter_conversation.revision,
                confirmed=True,
                idempotency_key="ordinary-start-confirmation",
            ),
            subject=starter,
            trace_id=uuid4(),
        )
        dispatcher = ConversationActionDispatcher(
            execution, gateway_endpoint, context_key, profile=configured_gateway_profile()
        )
        start_transport = dispatcher.dispatch(start_invocation.id)
        assert start_transport.status == "success" and start_transport.outcome_unknown is False
        pending_start = execution.receipt(start_invocation.id, subject=starter, trace_id=uuid4())
        assert pending_start.result.state == "pending"
        start_link = execution.repository.get(start_invocation.id)
        started = RuntimeDispatcher(
            runtime, engine, human.authorization, admission=execution
        ).dispatch(start_link.command_id)
        assert started.state == "succeeded"
        instance = runtime.instance(start_link.instance_id)
        assert instance.id != publication_instance.id
        assert instance.process_instance_id and instance.workflow_state == "running"
        assert (
            RuntimeDispatcher(runtime, engine, human.authorization, admission=execution).dispatch(
                start_link.command_id
            )
            == started
        )
        assert len(runtime.list_instances()) == instances_before + 1
        (task,) = TaskObserver(human, engine).synchronize(instance.id)
        work = services.testing.queries.my_work(reviewer, business_id=instance.business_id)
        assert any(item.id == task.id for item in work.items)
        my_work = RuntimeQueries(
            services.testing.queries.actions, PostgresRuntimeDiagnostics(dsn)
        ).interaction(task.id, reviewer)
        assert my_work.task.id == task.id and my_work.summary.workflow_state == "running"
        reviewer_turn = turns.send(
            reviewer_conversation.id,
            MessageRequest(
                expected_conversation_revision=reviewer_conversation.revision,
                idempotency_key="ordinary-review-message",
                text="complete-review",
            ),
            subject=reviewer,
            trace_id=uuid4(),
        )
        task_route = routing.run(reviewer_turn.id)
        assert task_route.decision.outcome == "single_match"
        assert task_route.decision.choices[0].reference.publication_id == task_publication.id
        current_review = conversations.get(
            reviewer_conversation.id, subject=reviewer, trace_id=uuid4()
        )
        task_offer = confirmations.prepare(
            reviewer_conversation.id,
            reviewer_turn.id,
            TaskActionPreparation(
                publication_id=task_publication.id,
                target=TaskTarget(task_id=task.id),
                expected_task_revision=task.revision,
                fields={field_id: "Ordinary review input"},
                expected_conversation_revision=current_review.revision,
                idempotency_key="ordinary-task-offer",
            ),
            subject=reviewer,
            trace_id=uuid4(),
        )
        assert isinstance(task_offer.request, TaskActionPreparation)
        assert task_offer.request.target.task_id == my_work.task.id
        task_invocation = confirmations.confirm(
            task_offer.id,
            ActionConfirmationRequest(
                offer_hash=task_offer.integrity_hash,
                expected_conversation_revision=current_review.revision,
                confirmed=True,
                idempotency_key="ordinary-task-confirmation",
            ),
            subject=reviewer,
            trace_id=uuid4(),
        )
        assert task_invocation.id != start_invocation.id
        task_transport = dispatcher.dispatch(task_invocation.id)
        assert task_transport.status == "success" and task_transport.outcome_unknown is False
        pending_task = execution.receipt(task_invocation.id, subject=reviewer, trace_id=uuid4())
        assert pending_task.result.state == "pending"
        task_link = execution.repository.get(task_invocation.id)
        assert task_link.command_id != start_link.command_id
        completed = TaskDispatcher(
            services.testing.queries.actions, engine, admission=execution
        ).dispatch(task_link.command_id)
        assert completed.state == "succeeded"
        assert (
            TaskDispatcher(services.testing.queries.actions, engine, admission=execution).dispatch(
                task_link.command_id
            )
            == completed
        )
        finished = human.tasks.task(task.id)
        assert finished.state == "completed" and finished.engine_task_id == task.engine_task_id
        timeline = RuntimeQueries(
            services.testing.queries.actions, PostgresRuntimeDiagnostics(dsn)
        ).timeline(instance.id, reviewer)
        assert timeline.instance_id == instance.id and timeline.events
        current_start = execution.receipt(start_invocation.id, subject=starter, trace_id=uuid4())
        current_task = execution.receipt(task_invocation.id, subject=reviewer, trace_id=uuid4())
        assert current_start.result.state == "succeeded"
        assert current_start.mode == "action"
        assert current_start.invocation_ref == start_invocation.id
        assert current_start.result.command_ref == start_link.command_id
        assert current_task.result.state == "succeeded"
        assert current_task.invocation_ref == task_invocation.id
        assert current_task.result.command_ref == task_link.command_id
        query_receipt = invocations.receipt(
            evidence.invocation_id, subject=reviewer, trace_id=uuid4()
        )
        assert query_receipt is not None and query_receipt.mode == "query"
        assert query_receipt.invocation_ref == evidence.invocation_id
        assert query_receipt.invocation_ref not in (
            current_start.invocation_ref,
            current_task.invocation_ref,
        )
        assert dispatcher.dispatch(start_invocation.id) == start_transport
        assert dispatcher.dispatch(task_invocation.id) == task_transport
        assert runtime.instance(instance.id).process_instance_id == instance.process_instance_id
        assert (
            http_json(
                platform_endpoint
                + f"/v1/conversation-action-invocations/{start_invocation.id}/receipt",
                token="admin-token",
            )["result"]["state"]
            == "succeeded"
        )
        assert (
            http_json(
                platform_endpoint
                + f"/v1/conversation-action-invocations/{task_invocation.id}/receipt",
                token="reader-token",
            )["result"]["state"]
            == "succeeded"
        )
