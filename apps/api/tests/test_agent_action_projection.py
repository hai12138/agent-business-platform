"""Published Action inspection is a current-authority read, never an execution intent."""

from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_action_publication_evidence import evidence_database as evidence_database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_dispatch import ExternalEngine, ExternalRecord, ExternalResult
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import Record, TaskEngine

from agent_platform_api.agent.action_intents import StartActionInput, TaskActionInput
from agent_platform_api.agent.action_projection import (
    BusinessActionProjection,
    StartTarget,
    TaskTarget,
)
from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.authorization.domain import (
    DataScope,
    PermissionDomain,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.query_models import StartInteraction, TaskInteraction
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.tasks import TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_published_start_projection_has_no_effect_and_rechecks_capability_grant(
    evidence_database: str,  # noqa: F811
) -> None:
    scenario = publication_scenario(evidence_database, operation="start")
    services = scenario.services
    queries = services.testing.queries
    human = queries.human
    runtime = human.runtime
    deployed = RuntimeService(runtime, human.versions).deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="projection-deploy",
        trace_id=uuid4(),
    )
    engine = ExternalEngine(runtime.deployment(deployed.target_id).process_key)
    worker = RuntimeDispatcher(runtime, engine, human.authorization, admission=services.actions)
    assert worker.dispatch(deployed.id).state == "succeeded"
    intent = services.actions.enqueue_test(
        scenario.candidate.id,
        StartActionInput(
            deployment_id=deployed.target_id,
            idempotency_key="projection-publication-test",
            confirmed=True,
        ),
        subject=scenario.subject,
        trace_id=uuid4(),
    )
    assert worker.dispatch(intent.command_id).state == "succeeded"
    tested = services.action_testing.record(intent.id, subject=scenario.subject, trace_id=uuid4())
    publication = services.publications.publish(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    assert publication.test_id == tested.id
    # The inspecting Human is not the publisher and has no publication TEST grant.
    BusinessRoleService(PostgresBusinessRoleRepository(evidence_database)).assign_user(
        scenario.role_id, scenario.other.id
    )
    inspector = BusinessActionProjection(
        services.publications, queries, services.testing.authorization
    )
    target = StartTarget(deployment_id=deployed.target_id)
    instances, pending, events = (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    )
    policies = scenario.access.policy_snapshot()
    projected = inspector.inspect(publication.id, target, subject=scenario.other, trace_id=uuid4())
    assert projected.candidate == scenario.candidate
    assert isinstance(projected.interaction, StartInteraction)
    assert projected.interaction.deployment.id == deployed.target_id
    assert projected.interaction.deployment.ready
    assert tuple(field.id for field in projected.interaction.fields) == (
        scenario.version.blueprint.fields[0].id,
    )
    assert projected.interaction.confirmation is True
    assert scenario.access.policy_snapshot() == policies
    assert runtime.list_instances() == instances
    assert runtime.pending_commands() == pending
    assert runtime.outbox() == events

    scenario.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        scenario.role_id,
        tuple(
            replace(policy, id=uuid4())
            for policy in policies.policies
            if policy.domain is PermissionDomain.BUSINESS
            and policy.role_id == scenario.role_id
            and policy.resource_type != "business_capability"
        ),
        expected_version=policies.version,
        actor_id=scenario.subject.id,
    )
    assert queries.start_interaction(deployed.target_id, scenario.other).deployment.ready
    with pytest.raises(AccessDeniedError):
        inspector.inspect(publication.id, target, subject=scenario.other, trace_id=uuid4())
    assert runtime.list_instances() == instances
    assert runtime.pending_commands() == pending
    assert runtime.outbox() == events


class ProjectionEngine(ExternalEngine):
    """External Workflow Port fixture with distinct real-platform instance associations."""

    def start(self, definition_id: str, business_key: str, trace_id: str) -> ExternalResult:
        self.instances.append((definition_id, business_key))
        return ExternalResult(
            records=(
                ExternalRecord(
                    "projection-" + business_key,
                    definition_id=definition_id,
                    business_key=business_key,
                    ended=False,
                ),
            )
        )


def test_published_task_projection_uses_current_original_owner_and_only_mapped_action(
    evidence_database: str,  # noqa: F811
) -> None:
    scenario = publication_scenario(
        evidence_database, operation="task_action", scope=DataScope.SELF_OWNED
    )
    services, subject = scenario.services, scenario.subject
    queries = services.testing.queries
    human = queries.human
    runtime = human.runtime
    BusinessRoleService(PostgresBusinessRoleRepository(evidence_database)).assign_user(
        scenario.role_id, scenario.other.id
    )
    commands = RuntimeService(runtime, human.versions)
    deployed = commands.deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=subject.id,
        key="task-projection-deploy",
        trace_id=uuid4(),
    )
    engine = ProjectionEngine(runtime.deployment(deployed.target_id).process_key)
    worker = RuntimeDispatcher(runtime, engine, human.authorization)
    assert worker.dispatch(deployed.id).state == "succeeded"

    def start_task(key: str) -> TaskObservation:
        started = commands.start(
            BusinessStart(
                deployment_id=deployed.target_id, source="admin_test", idempotency_key=key
            ),
            actor_id=scenario.other.id,
            trace_id=uuid4(),
        )
        assert worker.dispatch(started.id).state == "succeeded"
        instance = runtime.instance(started.target_id)
        assert instance.process_instance_id is not None and instance.definition_id is not None
        observation = TaskObservation(
            engine_task_id=key,
            process_instance_id=instance.process_instance_id,
            definition_id=instance.definition_id,
            node_id="review",
        )
        human.observe(instance.id, observation, trace_id=uuid4())
        return observation

    prior = start_task("task-publication-evidence")
    evidence_task = human.tasks.find_engine_task(prior.engine_task_id)
    assert evidence_task is not None
    intent = services.actions.enqueue_test(
        scenario.candidate.id,
        TaskActionInput(
            task_id=evidence_task.id,
            action="complete",
            expected_revision=evidence_task.revision,
            idempotency_key="task-projection-test",
            confirmed=True,
        ),
        subject=subject,
        trace_id=uuid4(),
    )
    task_engine = TaskEngine()
    task_engine.record = Record(
        id=prior.engine_task_id,
        definition_id=prior.definition_id,
        instance_id=prior.process_instance_id,
    )
    assert (
        TaskDispatcher(queries.actions, task_engine, admission=services.actions)
        .dispatch(intent.command_id)
        .state
        == "succeeded"
    )
    services.action_testing.record(intent.id, subject=subject, trace_id=uuid4())
    publication = services.publications.publish(
        scenario.candidate.id, subject=subject, trace_id=uuid4()
    )
    current = start_task("task-current-projection")
    task = human.tasks.find_engine_task(current.engine_task_id)
    assert task is not None
    assert tuple(p.user_id for p in task.participants if p.placement == "original") == (subject.id,)
    assert runtime.instance(task.instance_id).applicant_id == scenario.other.id
    inspector = BusinessActionProjection(
        services.publications, queries, services.testing.authorization
    )
    target = TaskTarget(task_id=task.id)
    instances, pending, events = (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    )
    policies = scenario.access.policy_snapshot()
    projected = inspector.inspect(publication.id, target, subject=subject, trace_id=uuid4())
    assert projected.candidate == scenario.candidate
    assert isinstance(projected.interaction, TaskInteraction)
    assert projected.interaction.task == task
    assert tuple(field.id for field in projected.interaction.fields) == (
        scenario.version.blueprint.fields[0].id,
    )
    assert tuple(action.action for action in projected.interaction.actions) == ("complete",)
    assert projected.interaction.actions[0].enabled
    assert projected.interaction.actions[0].confirmation is True
    assert scenario.access.policy_snapshot() == policies
    assert runtime.list_instances() == instances
    assert runtime.pending_commands() == pending
    assert runtime.outbox() == events
    assert human.tasks.task(task.id) == task

    scenario.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        scenario.role_id,
        tuple(
            replace(policy, id=uuid4())
            for policy in policies.policies
            if policy.domain is PermissionDomain.BUSINESS
            and policy.role_id == scenario.role_id
            and (policy.resource_type, policy.action) != ("human_task", "complete")
        ),
        expected_version=policies.version,
        actor_id=subject.id,
    )
    interaction = queries.interaction(task.id, subject)
    assert not next(action for action in interaction.actions if action.action == "complete").enabled
    with pytest.raises(PublicationError, match="action_not_available"):
        inspector.inspect(publication.id, target, subject=subject, trace_id=uuid4())
    assert human.tasks.task(task.id) == task
    assert runtime.list_instances() == instances
    assert runtime.pending_commands() == pending
    assert runtime.outbox() == events


@pytest.fixture
def published_start_projection(
    evidence_database: str,  # noqa: F811
    case: str,
) -> tuple[PublicationScenario, UUID, UUID]:
    scenario = publication_scenario(evidence_database, operation="start")
    services = scenario.services
    if case == "unmapped_input":
        modeling = services.publications.modeling
        draft = modeling.get(scenario.version.business_id)
        payload = draft.blueprint.model_dump(mode="json")
        payload["ui_fields"] = [
            {**field.model_dump(mode="json"), "visible": False}
            if field.field_id in scenario.candidate.declaration.input_fields
            else field.model_dump(mode="json")
            for field in draft.blueprint.ui_fields
        ]
        draft = modeling.save(
            draft.id,
            draft.revision,
            Blueprint.model_validate(payload),
            actor_id=scenario.subject.id,
            trace_id=uuid4(),
        )
        version = modeling.freeze(
            draft.id, draft.revision, actor_id=scenario.subject.id, trace_id=uuid4()
        )
        candidate = services.publications.prepare(
            scenario.candidate.mapping.model_copy(update={"business_version_id": version.id}),
            subject=scenario.subject,
            trace_id=uuid4(),
        )
        snapshot = scenario.access.policy_snapshot()
        scenario.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            scenario.role_id,
            tuple(
                replace(policy, id=uuid4(), business_version_id=version.id)
                for policy in snapshot.policies
                if policy.domain is PermissionDomain.BUSINESS and policy.role_id == scenario.role_id
            ),
            expected_version=snapshot.version,
            actor_id=scenario.subject.id,
        )
        scenario = replace(scenario, candidate=candidate, version=version)
    queries = services.testing.queries
    runtime = queries.human.runtime
    deployed = RuntimeService(runtime, queries.human.versions).deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="guard-projection-deploy",
        trace_id=uuid4(),
    )
    engine = ExternalEngine(runtime.deployment(deployed.target_id).process_key)
    worker = RuntimeDispatcher(
        runtime, engine, queries.human.authorization, admission=services.actions
    )
    assert worker.dispatch(deployed.id).state == "succeeded"
    intent = services.actions.enqueue_test(
        scenario.candidate.id,
        StartActionInput(
            deployment_id=deployed.target_id,
            idempotency_key="guard-projection-evidence",
            confirmed=True,
        ),
        subject=scenario.subject,
        trace_id=uuid4(),
    )
    assert worker.dispatch(intent.command_id).state == "succeeded"
    services.action_testing.record(intent.id, subject=scenario.subject, trace_id=uuid4())
    publication = services.publications.publish(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    return scenario, publication.id, deployed.target_id


@pytest.mark.parametrize(
    "case",
    [
        "wrong_version",
        "wrong_kind",
        "service",
        "disabled_human",
        "disabled_publication",
        "unmapped_input",
    ],
)
def test_published_action_projection_rejects_invalid_current_targets_without_effect(
    published_start_projection: tuple[PublicationScenario, UUID, UUID],
    evidence_database: str,  # noqa: F811
    case: str,
) -> None:
    scenario, publication_id, deployment_id = published_start_projection
    services, subject = scenario.services, scenario.subject
    queries = services.testing.queries
    runtime = queries.human.runtime
    target: StartTarget | TaskTarget = StartTarget(deployment_id=deployment_id)
    expected: type[Exception] = PublicationError
    code: str | None = "action_target_mismatch"
    identities = IdentityService(PostgresIdentityRepository(evidence_database))
    if case == "wrong_version":
        modeling = services.publications.modeling
        draft = modeling.get(scenario.version.business_id)
        draft = modeling.save(
            draft.id,
            draft.revision,
            Blueprint.model_validate(
                {
                    **draft.blueprint.model_dump(mode="json"),
                    "metadata": {"name": "Another immutable version", "purpose": "Wrong target"},
                }
            ),
            actor_id=subject.id,
            trace_id=uuid4(),
        )
        version = modeling.freeze(draft.id, draft.revision, actor_id=subject.id, trace_id=uuid4())
        other = RuntimeService(runtime, queries.human.versions).deploy(
            version.business_id,
            version.id,
            actor_id=subject.id,
            key="other-version",
            trace_id=uuid4(),
        )
        target = StartTarget(deployment_id=other.target_id)
    elif case == "wrong_kind":
        target = TaskTarget(task_id=uuid4())
    elif case == "service":
        subject = Subject(
            identities.create_service_identity(name="Not a Human").id, SubjectKind.SERVICE
        )
        expected, code = AccessDeniedError, None
    elif case == "disabled_human":
        subject = scenario.other
        BusinessRoleService(PostgresBusinessRoleRepository(evidence_database)).assign_user(
            scenario.role_id, subject.id
        )
        identities.set_platform_user_status(subject.id, LifecycleStatus.DISABLED)
        expected, code = AccessDeniedError, None
    elif case == "disabled_publication":
        services.publications.disable(publication_id, subject=subject, trace_id=uuid4())
        code = "publication_disabled"
    else:
        assert case == "unmapped_input"
        code = "action_field_mapping_required"
    instances, pending, events = (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    )
    policies = scenario.access.policy_snapshot()
    inspector = BusinessActionProjection(
        services.publications, queries, services.testing.authorization
    )
    with pytest.raises(expected, match=code):
        inspector.inspect(publication_id, target, subject=subject, trace_id=uuid4())
    assert runtime.list_instances() == instances
    assert runtime.pending_commands() == pending
    assert runtime.outbox() == events
    assert scenario.access.policy_snapshot() == policies
