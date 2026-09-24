from collections.abc import Iterator
from dataclasses import replace
from uuid import uuid4

import pytest
from publication_fixtures import publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_dispatch_admission import admission_database as admission_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.action_intents import StartActionInput
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.action_intent_migrations import ActionIntentMigrationRunner
from agent_platform_api.persistence.action_intent_repository import PostgresActionIntentRepository
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def action_database(admission_database: str) -> Iterator[str]:
    runner = ActionIntentMigrationRunner(admission_database)
    runner.up()
    try:
        yield admission_database
    finally:
        runner.down()


@pytest.mark.parametrize(
    "mode", ["success", "capability_revoked", "test_revoked", "missing_worker", "unknown"]
)
def test_start_test_intent_is_current_authorized_and_has_one_durable_effect(
    action_database: str, mode: str
) -> None:
    scenario = publication_scenario(action_database, operation="start")
    testing = scenario.services.actions
    human = scenario.services.testing.queries.human
    repo = human.runtime
    deployment = RuntimeService(repo, human.versions).deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="deploy",
        trace_id=uuid4(),
    )
    engine = ExternalEngine(
        repo.deployment(deployment.target_id).process_key, lost_start=mode == "unknown"
    )
    assert (
        RuntimeDispatcher(repo, engine, human.authorization).dispatch(deployment.id).state
        == "succeeded"
    )
    field = str(scenario.version.blueprint.fields[0].id)
    request = StartActionInput(
        deployment_id=deployment.target_id,
        idempotency_key="first",
        confirmed=True,
        fields={field: "Human input"},
    )
    intent = testing.enqueue_test(
        scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
    )
    assert PostgresActionIntentRepository(action_database).get(intent.id) == intent
    assert (
        testing.enqueue_test(
            scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
        )
        == intent
    )
    assert repo.receipt(intent.command_id).state == "pending" and engine.instances == []
    with pytest.raises(ValueError, match="idempotency_key_conflict"):
        testing.enqueue_test(
            scenario.candidate.id,
            request.model_copy(update={"fields": {field: "Different input"}}),
            subject=scenario.subject,
            trace_id=uuid4(),
        )
    with pytest.raises(AccessDeniedError):
        testing.read(intent.id, subject=scenario.other, trace_id=uuid4())
    if mode == "capability_revoked":
        policies = tuple(
            p
            for p in scenario.access.policy_snapshot().policies
            if p.domain is PermissionDomain.BUSINESS and p.role_id == scenario.role_id
        )
        scenario.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            scenario.role_id,
            tuple(
                replace(p, id=uuid4()) for p in policies if p.resource_type != "business_capability"
            ),
            expected_version=scenario.access.policy_snapshot().version,
            actor_id=scenario.subject.id,
        )
    elif mode == "test_revoked":
        policy = next(
            p
            for p in scenario.access.policy_snapshot().policies
            if p.resource_type == "business_publication" and p.action == "test"
        )
        scenario.access.replace_role_policies(
            PermissionDomain.PLATFORM,
            policy.role_id,
            tuple(
                replace(p, id=uuid4())
                for p in scenario.access.policy_snapshot().policies
                if p.domain is PermissionDomain.PLATFORM
                and p.role_id == policy.role_id
                and p.id != policy.id
            ),
            expected_version=scenario.access.policy_snapshot().version,
            actor_id=scenario.subject.id,
        )
    worker = RuntimeDispatcher(
        repo, engine, human.authorization, admission=None if mode == "missing_worker" else testing
    )
    result = worker.dispatch(intent.command_id)
    if mode in ("capability_revoked", "test_revoked", "missing_worker"):
        assert result.state == "failed" and engine.instances == []
    else:
        if mode == "unknown":
            assert result.state == "outcome_unknown"
            assert worker.dispatch(intent.command_id) == result
            result = worker.reconcile(intent.command_id)
        assert result.state == "succeeded" and len(engine.instances) == 1
        assert testing.read(intent.id, subject=scenario.subject, trace_id=uuid4()) == result
        assert (
            testing.enqueue_test(
                scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
            )
            == intent
        )
        instance = repo.instance(result.target_id)
        assert instance.source == "admin_test" and instance.fields == request.fields
    assert (
        scenario.services.publications.repository.passing_test(
            scenario.candidate.id, scenario.candidate.digest
        )
        is None
    )
    # A stored command, even a succeeded one, never silently manufactures publication evidence.
    with pytest.raises(ValueError, match="passing_execution_evidence_required"):
        scenario.services.publications.publish(
            scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
        )


@pytest.mark.parametrize("mode", ["success", "unknown", "revoked", "missing_worker"])
def test_exact_task_test_intent_uses_existing_s3_execution(action_database: str, mode: str) -> None:
    from test_runtime_task_effects import Record, TaskEngine

    from agent_platform_api.agent.action_intents import TaskActionInput
    from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
    from agent_platform_api.role.service import BusinessRoleService
    from agent_platform_api.runtime.domain import BusinessStart
    from agent_platform_api.runtime.task_dispatch import TaskDispatcher
    from agent_platform_api.runtime.tasks import TaskObservation

    scenario = publication_scenario(action_database, operation="task_action")
    service, testing = scenario.services.actions, scenario.services.testing
    human = testing.queries.human
    runtime = RuntimeService(human.runtime, human.versions)
    BusinessRoleService(PostgresBusinessRoleRepository(action_database)).assign_user(
        scenario.role_id, scenario.other.id
    )
    deployment = runtime.deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="deploy",
        trace_id=uuid4(),
    )
    engine = ExternalEngine(human.runtime.deployment(deployment.target_id).process_key)
    worker = RuntimeDispatcher(human.runtime, engine, human.authorization)
    assert worker.dispatch(deployment.id).state == "succeeded"
    started = runtime.start(
        BusinessStart(deployment_id=deployment.target_id, source="admin_test", idempotency_key="s"),
        actor_id=scenario.other.id,
        trace_id=uuid4(),
    )
    assert worker.dispatch(started.id).state == "succeeded"
    task = human.observe(
        started.target_id,
        TaskObservation(
            engine_task_id="task",
            process_instance_id="process-1",
            definition_id="definition-1",
            node_id="review",
        ),
        trace_id=uuid4(),
    )
    assert task.state == "assigned" and task.participants[0].user_id == scenario.subject.id
    request = TaskActionInput(
        task_id=task.id,
        action="complete",
        expected_revision=task.revision,
        idempotency_key="complete",
        confirmed=True,
    )
    with pytest.raises(ValueError, match="action_target_mismatch"):
        service.enqueue_test(
            scenario.candidate.id,
            request.model_copy(update={"action": "approve"}),
            subject=scenario.subject,
            trace_id=uuid4(),
        )
    intent = service.enqueue_test(
        scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
    )
    assert (
        service.enqueue_test(
            scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
        )
        == intent
    )
    assert PostgresActionIntentRepository(action_database).get(intent.id) == intent
    if mode == "revoked":
        policies = tuple(
            p
            for p in scenario.access.policy_snapshot().policies
            if p.domain is PermissionDomain.BUSINESS and p.role_id == scenario.role_id
        )
        scenario.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            scenario.role_id,
            tuple(
                replace(p, id=uuid4()) for p in policies if p.resource_type != "business_capability"
            ),
            expected_version=scenario.access.policy_snapshot().version,
            actor_id=scenario.subject.id,
        )
        with pytest.raises(AccessDeniedError):
            service.enqueue_test(
                scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
            )
    task_engine = TaskEngine()
    task_engine.record = Record(definition_id="definition-1", instance_id="process-1")
    task_engine.lose_response = mode == "unknown"
    task_worker = TaskDispatcher(
        testing.queries.actions,
        task_engine,
        admission=None if mode == "missing_worker" else service,
    )
    result = task_worker.dispatch(intent.command_id)
    if mode in ("revoked", "missing_worker"):
        assert result.state == "failed" and task_engine.writes == 0
        assert human.tasks.task(task.id).state == "assigned"
    else:
        if mode == "unknown":
            assert result.state == "outcome_unknown" and task_engine.writes == 1
            result = TaskDispatcher(testing.queries.actions, task_engine).reconcile(
                intent.command_id
            )
        assert result.state == "succeeded" and task_engine.writes == 1
        assert service.read(intent.id, subject=scenario.subject, trace_id=uuid4()) == result
        assert (
            service.enqueue_test(
                scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
            )
            == intent
        )
        assert human.tasks.task(task.id).state == "completed"
