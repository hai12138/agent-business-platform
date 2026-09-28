"""Exact Query targets are current S3 projections, not model-invented identifiers."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from uuid import UUID, uuid4

import psycopg
import pytest
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN, validated_test_dsn
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_agent_router import SelectPresentedIntent
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries, QueryInput
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationRequest
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.entry import AgentEntryService, AgentRuntimeAdministration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.agent.invocations import AgentInvocationService
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.main import create_app
from agent_platform_api.persistence.agent_entry_repository import PostgresAgentEntryRepository
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.targeted_invocation_migrations import (
    TargetedInvocationMigrationRunner,
)
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.query_models import InstanceDetail, TaskInteraction
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.tasks import TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class TargetedQueryScenario:
    source: PublicationScenario
    publication_id: UUID
    target_id: UUID
    conversations: ConversationService
    conversation: Conversation
    queries: BusinessCapabilityQueries
    router: AgentRouter


@pytest.fixture
def targeted_invocation_database(agent_invocation_database: str) -> Iterator[str]:
    runner = TargetedInvocationMigrationRunner(agent_invocation_database)
    runner.up()
    try:
        yield agent_invocation_database
    finally:
        # Only the validated disposable fixture owns these new guards/references. The parent
        # 0037 fixture removes its invocation facts; operational down never does this.
        assert DSN is not None
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "DROP TRIGGER IF EXISTS query_receipt_target ON platform_agent.query_receipts"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_agent.query_receipt_target_guard()"
            )
            connection.execute(
                "DROP TRIGGER IF EXISTS invocation_target ON platform_agent.invocations"
            )
            connection.execute("DROP FUNCTION IF EXISTS platform_agent.invocation_target_guard()")
            connection.execute(
                "ALTER TABLE platform_agent.invocations DROP COLUMN IF EXISTS target_task_id, "
                "DROP COLUMN IF EXISTS target_instance_id"
            )


def targeted_scenario(dsn: str, operation: str) -> TargetedQueryScenario:
    source = publication_scenario(dsn, operation=operation, scope=DataScope.SELF_OWNED)
    services, owner = source.services, source.subject
    human = services.testing.queries.human
    commands = RuntimeService(human.runtime, human.versions)
    deployment = commands.deploy(
        source.version.business_id,
        source.version.id,
        actor_id=owner.id,
        key="target-query-deploy",
        trace_id=uuid4(),
    )
    worker = RuntimeDispatcher(
        human.runtime,
        ExternalEngine(human.runtime.deployment(deployment.target_id).process_key),
        human.authorization,
    )
    assert worker.dispatch(deployment.id).state == "succeeded"
    applicant = owner
    if operation == "task":
        BusinessRoleService(PostgresBusinessRoleRepository(dsn)).assign_user(
            source.role_id, source.other.id
        )
        applicant = source.other
    started = commands.start(
        BusinessStart(
            deployment_id=deployment.target_id,
            source="admin_test",
            idempotency_key="target-query-start",
            fields={str(source.version.blueprint.fields[0].id): "Retained visible fact"},
        ),
        actor_id=applicant.id,
        trace_id=uuid4(),
    )
    assert worker.dispatch(started.id).state == "succeeded"
    target_id = started.target_id
    if operation == "task":
        task = human.observe(
            started.target_id,
            TaskObservation(
                engine_task_id="target-query-task",
                process_instance_id="process-1",
                definition_id="definition-1",
                node_id="review",
            ),
            trace_id=uuid4(),
        )
        target_id = task.id
    services.testing.query(
        source.candidate.id, QueryInput(target_id=target_id), subject=owner, trace_id=uuid4()
    )
    publication = services.publications.publish(
        source.candidate.id, subject=owner, trace_id=uuid4()
    )
    grant_agent_authoring(dsn, source)
    assembly = assembly_service(dsn, source)
    draft = assembly.create(
        AgentConfiguration(
            name="Exact authorized query",
            instruction="Read the selected current target.",
            publication_ids=(publication.id,),
            model_policy=ResourceReference(resource_id=uuid4(), version="test-policy/1"),
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    version = assembly.freeze(draft.id, draft.revision, subject=owner, trace_id=uuid4())
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    role = roles.create_role(code="target-query-test", name="Explicit candidate TEST")
    roles.assign_user(role.id, owner.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("deploy", "test")
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=owner.id,
    )
    administration = AgentRuntimeAdministration(
        PostgresAgentEntryRepository(dsn),
        assembly.repository,
        assembly.authority,
        PostgresBusinessRoleRepository(dsn),
    )
    config = administration.configure(
        draft.id,
        version.id,
        0,
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web",),
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    conversations = ConversationService(
        PostgresConversationRepository(dsn), AgentEntryService(administration)
    )
    conversation = conversations.create_test(
        ConversationRequest(
            configuration_id=config.id,
            channel="web",
            title="Exact query",
            idempotency_key="target-query-conversation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    queries = BusinessCapabilityQueries(
        services.publications, services.testing.queries, services.testing.authorization
    )
    return TargetedQueryScenario(
        source,
        publication.id,
        target_id,
        conversations,
        conversation,
        queries,
        AgentRouter(conversations, queries, SelectPresentedIntent()),
    )


@pytest.mark.parametrize("operation", ["instance", "task"])
def test_exact_query_routing_exposes_only_authorized_projection_and_no_effects(
    agent_invocation_database: str,
    operation: str,
) -> None:
    scenario = targeted_scenario(agent_invocation_database, operation)
    source, owner = scenario.source, scenario.source.subject
    runtime = scenario.queries.queries.human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    context = scenario.router.prepare(
        scenario.conversation.id, "Read this current fact", subject=owner, trace_id=uuid4()
    )
    assert tuple(item.reference.publication_id for item in context.layers[2].items) == (
        scenario.publication_id,
    )
    assert len(context.layers[3].items) == 1
    projection = context.layers[3].items[0].projection
    assert isinstance(projection, (InstanceDetail, TaskInteraction))
    assert (
        projection.task.id if isinstance(projection, TaskInteraction) else projection.summary.id
    ) == scenario.target_id
    assert len(projection.fields) == 1 and projection.fields[0].value == "Retained visible fact"
    decision = scenario.router.route(
        scenario.conversation.id, "Read it", subject=owner, trace_id=uuid4()
    )
    assert decision.outcome == "single_match" and not decision.requires_confirmation
    snapshot = source.access.policy_snapshot()
    source.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        source.role_id,
        tuple(
            replace(policy, id=uuid4())
            for policy in snapshot.policies
            if policy.domain is PermissionDomain.BUSINESS
            and policy.role_id == source.role_id
            and policy.resource_type != "business_capability"
        ),
        expected_version=snapshot.version,
        actor_id=owner.id,
    )
    hidden = scenario.router.prepare(
        scenario.conversation.id, "Use old authority", subject=owner, trace_id=uuid4()
    )
    assert hidden.layers[2].items == () and hidden.layers[3].items == ()
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before


@pytest.mark.parametrize("operation", ["instance", "task"])
def test_targeted_query_invocation_pins_target_and_returns_currently_visible_retained_receipt(
    targeted_invocation_database: str,
    operation: str,
) -> None:
    from agent_platform_api.agent.invocation_domain import TargetedQueryInvocationRequest

    dsn = targeted_invocation_database
    scenario = targeted_scenario(dsn, operation)
    owner = scenario.source.subject
    turns = ConversationTurns(PostgresTurnRepository(dsn), scenario.conversations)
    turn = turns.send(
        scenario.conversation.id,
        MessageRequest(
            expected_conversation_revision=1, idempotency_key="query-message", text="Read it"
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(dsn), turns, scenario.router, model_evidence="test_adapter"
    )
    response = routing.run(turn.id)
    assert response.decision.outcome == "single_match"
    repository = PostgresAgentInvocationRepository(dsn)
    service = AgentInvocationService(repository, routing, scenario.queries)
    request = TargetedQueryInvocationRequest(
        publication_id=scenario.publication_id,
        target_id=scenario.target_id,
        idempotency_key="query-exact-once",
    )
    invocation = service.prepare_query(
        scenario.conversation.id, turn.id, request, subject=owner, trace_id=uuid4()
    )
    assert invocation.request == request and repository.get(invocation.id) == invocation
    assert (
        service.prepare_query(
            scenario.conversation.id, turn.id, request, subject=owner, trace_id=uuid4()
        )
        == invocation
    )
    runtime = scenario.queries.queries.human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    forward = VerifiedForward(
        invocation_ref=invocation.id,
        execution_id=invocation.execution_id,
        trace_id=invocation.trace_id,
        mode="query",
    )
    receipt = service.execute(forward)
    projection = receipt.result.data
    assert isinstance(projection, (InstanceDetail, TaskInteraction))
    assert (
        projection.task.id if isinstance(projection, TaskInteraction) else projection.summary.id
    ) == scenario.target_id
    assert len(projection.fields) == 1 and projection.fields[0].value == "Retained visible fact"
    assert service.execute(forward) == receipt
    assert service.receipt(invocation.id, subject=owner, trace_id=uuid4()) == receipt
    assert repository.receipt(invocation.id) == receipt
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    authority = scenario.queries.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        )
    )
    app.state.agent_invocations = service
    path = f"/v1/conversations/{scenario.conversation.id}/turns/{turn.id}/query-invocations"
    body = request.model_dump(mode="json")
    assert access_request(app, "POST", path, body)[0] == 401
    assert access_request(app, "POST", path, body, bearer("reader-token")) == (
        201,
        invocation.model_dump(mode="json"),
    )
    assert (
        access_request(
            app, "POST", path, {**body, "owner_id": str(owner.id)}, bearer("reader-token")
        )[0]
        == 422
    )
    receipt_path = f"/v1/agent-invocations/{invocation.id}/receipt"
    assert access_request(app, "GET", receipt_path, headers=bearer("reader-token")) == (
        200,
        receipt.model_dump(mode="json"),
    )
    forged = invocation.model_copy(
        update={
            "id": uuid4(),
            "execution_id": uuid4(),
            "request": request.model_copy(
                update={"target_id": uuid4(), "idempotency_key": "forged-target"}
            ),
        }
    )
    forged = forged.model_copy(
        update={
            "request_hash": snapshot_hash(
                {
                    "turn_id": str(forged.turn_id),
                    "response_hash": forged.response_hash,
                    "request": forged.request.model_dump(mode="json"),
                }
            )
        }
    )
    forged = forged.model_copy(
        update={"integrity_hash": snapshot_hash(forged.model_dump(mode="json"))}
    )
    with pytest.raises(psycopg.IntegrityError):
        repository.save(forged)
    assert repository.existing(scenario.conversation.id, "forged-target") is None
    assert repository.get(invocation.id) == invocation
    assert repository.receipt(invocation.id) == receipt
    another = service.prepare_query(
        scenario.conversation.id,
        turn.id,
        request.model_copy(update={"idempotency_key": "receipt-target"}),
        subject=owner,
        trace_id=uuid4(),
    )
    wrong_projection = projection.model_copy(
        update={"summary": projection.summary.model_copy(update={"id": uuid4()})}
    )
    wrong_receipt = receipt.model_copy(
        update={
            "invocation_ref": another.id,
            "execution_id": another.execution_id,
            "trace_id": another.trace_id,
            "result_ref": uuid4(),
            "result": receipt.result.model_copy(update={"data": wrong_projection}),
        }
    )
    with pytest.raises(psycopg.IntegrityError):
        repository.save_receipt(wrong_receipt)
    assert repository.receipt(another.id) is None
    assert (
        service.execute(
            VerifiedForward(
                invocation_ref=another.id,
                execution_id=another.execution_id,
                trace_id=another.trace_id,
                mode="query",
            )
        ).result.data
        == projection
    )
    with pytest.raises(AccessDeniedError):
        service.receipt(invocation.id, subject=scenario.source.other, trace_id=uuid4())
    runner = TargetedInvocationMigrationRunner(dsn)
    runner.up()
    with pytest.raises(psycopg.DatabaseError, match="retain targeted Query history"):
        runner.down()
    assert runner.is_applied() and repository.get(invocation.id) == invocation
    assert repository.receipt(invocation.id) == receipt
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
        actor_id=owner.id,
    )
    with pytest.raises(AccessDeniedError):
        service.receipt(invocation.id, subject=owner, trace_id=uuid4())
    with pytest.raises(AccessDeniedError):
        service.execute(forward)
    assert access_request(app, "GET", receipt_path, headers=bearer("reader-token"))[0] == 403
    with pytest.raises(AccessDeniedError):
        service.prepare_query(
            scenario.conversation.id, turn.id, request, subject=owner, trace_id=uuid4()
        )
    assert repository.receipt(invocation.id) == receipt
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before


def test_target_migration_empty_up_down_up_and_unknown_reference_refusal(
    targeted_invocation_database: str,
) -> None:
    runner = TargetedInvocationMigrationRunner(targeted_invocation_database)
    runner.up()
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN)) as connection:
        connection.execute(
            "CREATE VIEW platform_agent.query_target_rollback_probe AS "
            "SELECT target_instance_id FROM platform_agent.invocations"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert runner.is_applied()
    finally:
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute("DROP VIEW platform_agent.query_target_rollback_probe")
    runner.down()
    assert not runner.is_applied()
    runner.up()
