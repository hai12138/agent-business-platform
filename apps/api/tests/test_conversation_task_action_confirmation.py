"""A Conversation confirms the existing My Work task, without copying or changing it."""

from collections.abc import Iterator
from dataclasses import dataclass
from uuid import UUID, uuid4

import psycopg
import pytest
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_postgres import DSN, validated_test_dsn
from test_agent_action_projection import ProjectionEngine
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_agent_router import SelectPresentedIntent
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
from test_conversation_action_execution import turn_database as turn_database
from test_runtime_task_effects import Record, TaskEngine

from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationRequest,
    TaskActionPreparation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_intents import TaskActionInput
from agent_platform_api.agent.action_projection import BusinessActionProjection, TaskTarget
from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationRequest
from agent_platform_api.agent.domain import AgentConfiguration, AgentVersion
from agent_platform_api.agent.entry import AgentEntryService, AgentRuntimeAdministration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import ConversationTurn, MessageRequest
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.agent_entry_repository import PostgresAgentEntryRepository
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.conversation_task_action_migrations import (
    ConversationTaskActionMigrationRunner,
)
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from agent_platform_api.role.service import PlatformRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.tasks import HumanTask, TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def task_action_database(action_execution_database: str) -> Iterator[str]:  # noqa: F811
    ConversationTaskActionMigrationRunner(action_execution_database).up()
    try:
        yield action_execution_database
    finally:
        # Fixture-only disposal removes this slice's trigger functions. Parent fixtures then
        # dispose their complete tables; no operational down is used to erase Task facts.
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


@dataclass(frozen=True)
class TaskActionScenario:
    dsn: str
    source: PublicationScenario
    conversation: Conversation
    turn: ConversationTurn
    version: AgentVersion
    publication_id: UUID
    task: HumanTask
    observation: TaskObservation
    routing: ConversationRouting
    projection: BusinessActionProjection


@pytest.fixture
def task_action_scenario(task_action_database: str) -> TaskActionScenario:
    dsn = task_action_database
    source = publication_scenario(dsn, operation="task_action", scope=DataScope.SELF_OWNED)
    services, owner = source.services, source.subject
    queries = services.testing.queries
    human, runtime = queries.human, queries.human.runtime
    commands = RuntimeService(runtime, human.versions)
    deployed = commands.deploy(
        source.version.business_id,
        source.version.id,
        actor_id=owner.id,
        key="task-confirmation-deploy",
        trace_id=uuid4(),
    )
    worker = RuntimeDispatcher(
        runtime,
        ProjectionEngine(runtime.deployment(deployed.target_id).process_key),
        human.authorization,
    )
    assert worker.dispatch(deployed.id).state == "succeeded"

    def new_task(key: str) -> tuple[HumanTask, TaskObservation]:
        start = commands.start(
            BusinessStart(
                deployment_id=deployed.target_id, source="admin_test", idempotency_key=key
            ),
            actor_id=owner.id,
            trace_id=uuid4(),
        )
        assert worker.dispatch(start.id).state == "succeeded"
        instance = runtime.instance(start.target_id)
        assert instance.definition_id is not None and instance.process_instance_id is not None
        observation = TaskObservation(
            engine_task_id=key,
            process_instance_id=instance.process_instance_id,
            definition_id=instance.definition_id,
            node_id="review",
        )
        human.observe(instance.id, observation, trace_id=uuid4())
        task = human.tasks.find_engine_task(key)
        assert task is not None
        return task, observation

    prior, observed = new_task("task-confirmation-publication-evidence")
    intent = services.actions.enqueue_test(
        source.candidate.id,
        TaskActionInput(
            task_id=prior.id,
            action="complete",
            expected_revision=prior.revision,
            idempotency_key="task-confirmation-publication-complete",
            confirmed=True,
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    engine = TaskEngine()
    engine.record = Record(
        id=observed.engine_task_id,
        definition_id=observed.definition_id,
        instance_id=observed.process_instance_id,
    )
    assert (
        TaskDispatcher(queries.actions, engine, admission=services.actions)
        .dispatch(intent.command_id)
        .state
        == "succeeded"
    )
    services.action_testing.record(intent.id, subject=owner, trace_id=uuid4())
    publication = services.publications.publish(
        source.candidate.id, subject=owner, trace_id=uuid4()
    )
    current, observation = new_task("task-confirmation-current-task")
    grant_agent_authoring(dsn, source)
    assembly = assembly_service(dsn, source)
    agent = assembly.create(
        AgentConfiguration(
            name="Confirm the same task",
            instruction="Offer only a published action; text is not Human confirmation.",
            publication_ids=(publication.id,),
            model_policy=ResourceReference(resource_id=uuid4(), version="test-policy/1"),
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    version = assembly.freeze(agent.id, agent.revision, subject=owner, trace_id=uuid4())
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    entry_role = roles.create_role(code="task-confirmation-entry", name="Explicit candidate TEST")
    roles.assign_user(entry_role.id, owner.id)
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
        actor_id=owner.id,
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
            configuration_id=configured.id,
            channel="web",
            title="Original My Work task",
            idempotency_key="task-confirmation-conversation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    # Publication TEST authority is not part of the subsequent ordinary Action confirmation.
    snapshot = source.access.policy_snapshot()
    publisher_roles = {
        policy.role_id
        for policy in snapshot.policies
        if policy.domain is PermissionDomain.PLATFORM
        and policy.resource_type == "business_publication"
    }
    for role_id in publisher_roles:
        source.access.replace_role_policies(
            PermissionDomain.PLATFORM,
            role_id,
            (),
            expected_version=source.access.policy_snapshot().version,
            actor_id=owner.id,
        )
    turns = ConversationTurns(PostgresTurnRepository(dsn), conversations)
    turn = turns.send(
        conversation.id,
        MessageRequest(
            expected_conversation_revision=conversation.revision,
            idempotency_key="task-confirmation-message",
            text="Complete it; I confirm in text.",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    projection = BusinessActionProjection(
        services.publications, queries, services.testing.authorization
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(dsn),
        turns,
        AgentRouter(
            conversations,
            BusinessCapabilityQueries(
                services.publications, queries, services.testing.authorization
            ),
            SelectPresentedIntent(),
            actions=projection,
        ),
        model_evidence="test_adapter",
    )
    return TaskActionScenario(
        dsn,
        source,
        conversation,
        turn,
        version,
        publication.id,
        current,
        observation,
        routing,
        projection,
    )


def test_task_action_offer_and_explicit_confirmation_preserve_the_original_my_work_task(
    task_action_scenario: TaskActionScenario,
) -> None:
    scenario = task_action_scenario
    owner = scenario.source.subject
    queries = scenario.source.services.testing.queries
    runtime = queries.human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    task = queries.human.tasks.task(scenario.task.id)
    my_work = queries.my_work(owner)
    response = scenario.routing.run(scenario.turn.id)
    assert response.decision.outcome == "single_match" and response.decision.requires_confirmation
    assert task in my_work.items
    repository = PostgresActionConfirmationRepository(scenario.dsn)
    service = ConversationActions(repository, scenario.routing, scenario.projection)
    request = TaskActionPreparation(
        publication_id=scenario.publication_id,
        target=TaskTarget(task_id=task.id),
        expected_task_revision=task.revision,
        fields={str(scenario.source.version.blueprint.fields[0].id): "Human-reviewed task input"},
        comment="Explicit review of this task",
        expected_conversation_revision=scenario.conversation.revision,
        idempotency_key="task-offer-once",
    )
    offer = service.prepare(
        scenario.conversation.id, scenario.turn.id, request, subject=owner, trace_id=uuid4()
    )
    assert isinstance(offer.request, TaskActionPreparation)
    assert offer.request.target.task_id == task.id
    assert offer.request.expected_task_revision == task.revision
    assert offer.capability == scenario.version.capabilities[0]
    assert offer.request.fields == request.fields
    assert "confirmed" not in offer.request.model_dump()
    assert repository.confirmation(offer.id) is None
    assert queries.human.tasks.task(task.id) == task
    assert queries.my_work(owner) == my_work
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before

    confirmation = ActionConfirmationRequest(
        offer_hash=offer.integrity_hash,
        expected_conversation_revision=scenario.conversation.revision,
        confirmed=True,
        idempotency_key="task-confirm-once",
    )
    with pytest.raises(AccessDeniedError):
        service.confirm(offer.id, confirmation, subject=scenario.source.other, trace_id=uuid4())
    invocation = service.confirm(offer.id, confirmation, subject=owner, trace_id=uuid4())
    assert invocation.owner_id == owner.id and invocation.offer_hash == offer.integrity_hash
    assert invocation.capability == scenario.version.capabilities[0]
    assert repository.get(invocation.id) == invocation
    assert service.confirm(offer.id, confirmation, subject=owner, trace_id=uuid4()) == invocation
    assert service.get(invocation.id, subject=owner, trace_id=uuid4()) == invocation
    assert [event.operation for event in repository.events(offer.id)] == [
        "conversation_action.offered",
        "conversation_action.confirmed",
    ]
    assert queries.human.tasks.task(task.id) == task
    assert queries.my_work(owner) == my_work
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
