"""Task Action evidence over public services and a synthetic external Workflow Port."""

from dataclasses import dataclass, replace
from uuid import UUID, uuid4

import pytest
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_action_publication_evidence import evidence_database as evidence_database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import Record, TaskEngine

from agent_platform_api.agent.action_intents import ActionIntent, TaskActionInput
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.action_evidence_repository import (
    PostgresActionEvidenceRepository,
)
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart, CommandReceipt
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.tasks import TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class CompletedTaskAction:
    scenario: PublicationScenario
    intent: ActionIntent
    receipt: CommandReceipt
    task_id: UUID


@pytest.fixture
def completed_task_action(evidence_database: str) -> CompletedTaskAction:
    scenario = publication_scenario(evidence_database, operation="task_action")
    human = scenario.services.testing.queries.human
    runtime = RuntimeService(human.runtime, human.versions)
    BusinessRoleService(PostgresBusinessRoleRepository(evidence_database)).assign_user(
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
        BusinessStart(
            deployment_id=deployment.target_id, source="admin_test", idempotency_key="start"
        ),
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
    intent = scenario.services.actions.enqueue_test(
        scenario.candidate.id,
        TaskActionInput(
            task_id=task.id,
            action="complete",
            expected_revision=task.revision,
            idempotency_key="complete",
            confirmed=True,
        ),
        subject=scenario.subject,
        trace_id=uuid4(),
    )
    task_engine = TaskEngine()
    task_engine.record = Record(definition_id="definition-1", instance_id="process-1")
    receipt = TaskDispatcher(
        scenario.services.testing.queries.actions,
        task_engine,
        admission=scenario.services.actions,
    ).dispatch(intent.command_id)
    assert receipt.state == "succeeded"
    assert human.tasks.task(task.id).state == "completed"
    return CompletedTaskAction(scenario, intent, receipt, task.id)


def test_completed_task_action_requires_explicit_evidence_and_publication(
    completed_task_action: CompletedTaskAction, evidence_database: str
) -> None:
    completed = completed_task_action
    scenario = completed.scenario
    testing, publications = scenario.services.action_testing, scenario.services.publications
    assert (
        publications.repository.passing_test(scenario.candidate.id, scenario.candidate.digest)
        is None
    )
    with pytest.raises(ValueError, match="passing_execution_evidence_required"):
        publications.publish(scenario.candidate.id, subject=scenario.subject, trace_id=uuid4())
    tested = testing.record(completed.intent.id, subject=scenario.subject, trace_id=uuid4())
    assert tested.state == "passed"
    assert testing.record(completed.intent.id, subject=scenario.subject, trace_id=uuid4()) == tested
    evidence = PostgresActionEvidenceRepository(evidence_database).get(tested.execution_ref)
    assert evidence.intent_id == completed.intent.id
    assert evidence.receipt == completed.receipt
    assert evidence.candidate_id == scenario.candidate.id
    assert evidence.digest == scenario.candidate.digest
    assert evidence.actor_id == scenario.subject.id
    assert publications.repository.publications() == ()
    published = publications.publish(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    assert published.test_id == tested.id
    assert publications.resolve_available(published.id) == scenario.candidate
    assert (
        scenario.services.testing.queries.human.tasks.task(completed.task_id).state == "completed"
    )


@pytest.mark.parametrize("recorded_before_revocation", [False, True])
@pytest.mark.parametrize(
    "revoked_resource", ["business_publication", "business_capability", "human_task"]
)
def test_completed_task_evidence_rechecks_current_authority_even_on_retry(
    completed_task_action: CompletedTaskAction,
    evidence_database: str,
    recorded_before_revocation: bool,
    revoked_resource: str,
) -> None:
    completed = completed_task_action
    scenario, intent = completed.scenario, completed.intent
    testing = scenario.services.action_testing
    evidence_repository = PostgresActionEvidenceRepository(evidence_database)
    tested = (
        testing.record(intent.id, subject=scenario.subject, trace_id=uuid4())
        if recorded_before_revocation
        else None
    )
    evidence = evidence_repository.get(tested.execution_ref) if tested else None
    snapshot = scenario.access.policy_snapshot()
    policy = next(
        policy
        for policy in snapshot.policies
        if policy.resource_type == revoked_resource
        and policy.action
        == {
            "business_publication": "test",
            "business_capability": "action",
            "human_task": "complete",
        }[revoked_resource]
    )
    scenario.access.replace_role_policies(
        policy.domain,
        policy.role_id,
        tuple(
            replace(existing, id=uuid4())
            for existing in snapshot.policies
            if existing.domain is policy.domain
            and existing.role_id == policy.role_id
            and existing.id != policy.id
        ),
        expected_version=snapshot.version,
        actor_id=scenario.subject.id,
    )
    with pytest.raises(AccessDeniedError):
        testing.record(intent.id, subject=scenario.subject, trace_id=uuid4())
    with pytest.raises(AccessDeniedError):
        scenario.services.actions.read(intent.id, subject=scenario.subject, trace_id=uuid4())
    assert evidence_repository.tested(intent.id) == tested
    if tested is not None:
        assert evidence_repository.get(tested.execution_ref) == evidence
    assert (
        scenario.services.testing.queries.human.tasks.task(completed.task_id).state == "completed"
    )
    assert (
        scenario.services.testing.queries.human.runtime.receipt(intent.command_id)
        == completed.receipt
    )
    assert scenario.services.publications.repository.publications() == ()
