"""Task routing consumes the same current task projection as My Work, without effects."""

from dataclasses import replace
from uuid import uuid4

import pytest
from publication_fixtures import publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_action_publication_evidence import evidence_database as publication_database  # noqa: F401
from test_agent_action_projection import ProjectionEngine
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_router import SelectPresentedIntent
from test_business_postgres import modeling_database as modeling_database
from test_conversation_service import conversation_database as conversation_database
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import Record, TaskEngine

from agent_platform_api.agent.action_intents import TaskActionInput
from agent_platform_api.agent.action_projection import BusinessActionProjection
from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.entry import AgentEntryService, AgentRuntimeAdministration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.persistence.agent_entry_repository import PostgresAgentEntryRepository
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import PlatformRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.query_models import TaskInteraction
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.tasks import HumanTask, TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_router_exposes_current_my_work_task_and_drops_it_when_action_permission_is_revoked(
    conversation_database: str,
) -> None:
    dsn = conversation_database
    source = publication_scenario(dsn, operation="task_action", scope=DataScope.SELF_OWNED)
    services, owner = source.services, source.subject
    queries = services.testing.queries
    human, runtime = queries.human, queries.human.runtime
    commands = RuntimeService(runtime, human.versions)
    deployment = commands.deploy(
        source.version.business_id,
        source.version.id,
        actor_id=owner.id,
        key="router-task-deployment",
        trace_id=uuid4(),
    )
    worker = RuntimeDispatcher(
        runtime,
        ProjectionEngine(runtime.deployment(deployment.target_id).process_key),
        human.authorization,
    )
    assert worker.dispatch(deployment.id).state == "succeeded"

    def new_task(key: str) -> tuple[HumanTask, TaskObservation]:
        command = commands.start(
            BusinessStart(
                deployment_id=deployment.target_id, source="admin_test", idempotency_key=key
            ),
            actor_id=owner.id,
            trace_id=uuid4(),
        )
        assert worker.dispatch(command.id).state == "succeeded"
        instance = runtime.instance(command.target_id)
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

    prior, observed = new_task("router-publication-evidence")
    intent = services.actions.enqueue_test(
        source.candidate.id,
        TaskActionInput(
            task_id=prior.id,
            action="complete",
            expected_revision=prior.revision,
            idempotency_key="router-publication-complete",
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
    current, _ = new_task("router-current-task")
    grant_agent_authoring(dsn, source)
    assembly = assembly_service(dsn, source)
    draft = assembly.create(
        AgentConfiguration(
            name="Current task router",
            instruction="Present exact authorized tasks; do not infer Human confirmation.",
            publication_ids=(publication.id,),
            model_policy=ResourceReference(resource_id=uuid4(), version="test-policy/1"),
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    version = assembly.freeze(draft.id, draft.revision, subject=owner, trace_id=uuid4())
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    manager = roles.create_role(code="task-router-test", name="Explicit candidate TEST")
    roles.assign_user(manager.id, owner.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        manager.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                manager.id,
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
            title="Same My Work task",
            idempotency_key="router-task-conversation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    router = AgentRouter(
        conversations,
        BusinessCapabilityQueries(services.publications, queries, services.testing.authorization),
        SelectPresentedIntent(),
        actions=BusinessActionProjection(
            services.publications, queries, services.testing.authorization
        ),
    )
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    context = router.prepare(
        conversation.id, "Complete my current task", subject=owner, trace_id=uuid4()
    )
    assert tuple(item.reference.publication_id for item in context.layers[2].items) == (
        publication.id,
    )
    assert len(context.layers[3].items) == 1
    interaction = context.layers[3].items[0].projection
    assert isinstance(interaction, TaskInteraction)
    assert interaction.task == current
    assert current in queries.my_work(owner).items
    assert tuple(action.action for action in interaction.actions) == ("complete",)
    decision = router.route(
        conversation.id, "Complete my current task", subject=owner, trace_id=uuid4()
    )
    assert decision.outcome == "single_match" and decision.requires_confirmation
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    assert human.tasks.task(current.id) == current

    snapshot = source.access.policy_snapshot()
    source.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        source.role_id,
        tuple(
            replace(policy, id=uuid4())
            for policy in snapshot.policies
            if policy.domain is PermissionDomain.BUSINESS
            and policy.role_id == source.role_id
            and (policy.resource_type, policy.action) != ("human_task", "complete")
        ),
        expected_version=snapshot.version,
        actor_id=owner.id,
    )
    assert current in queries.my_work(owner).items
    hidden = router.prepare(conversation.id, "Complete it anyway", subject=owner, trace_id=uuid4())
    assert hidden.layers[2].items == () and hidden.layers[3].items == ()
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    assert human.tasks.task(current.id) == current
