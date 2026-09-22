from datetime import UTC, datetime
from uuid import uuid4

import pytest
from runtime_fixtures import freeze_human_workflow
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
from agent_platform_api.persistence.task_repository import PostgresTaskRepository
from agent_platform_api.runtime.domain import BusinessStart, CommandReceipt, RuntimeConflict
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_commands import TaskCommand
from agent_platform_api.runtime.task_lifecycle import plan_action
from agent_platform_api.runtime.tasks import HumanTask, TaskActionRequest, TaskParticipant

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_task_intent_reserves_revision_and_preserves_plan_across_restart(
    runtime_database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    applicant, reviewer = identities.create_platform_user(), identities.create_platform_user()
    version, _ = freeze_human_workflow(runtime_database, applicant.id, reviewer.id)
    runtime = PostgresRuntimeRepository(runtime_database)
    service = RuntimeService(runtime, PostgresBusinessRepository(runtime_database))
    deploy = service.deploy(
        version.business_id, version.id, actor_id=applicant.id, key="d", trace_id=uuid4()
    )
    runtime.advance(
        runtime.advance(deploy, "dispatching"),
        "succeeded",
        deployment_id="deployment",
        definition_id="definition",
    )
    start = service.start(
        BusinessStart(deployment_id=deploy.target_id, source="api", idempotency_key="s"),
        actor_id=applicant.id,
        trace_id=uuid4(),
    )
    runtime.advance(
        runtime.advance(start, "dispatching"), "succeeded", process_instance_id="process"
    )
    instance = runtime.instance(start.target_id)
    tasks, commands = (
        PostgresTaskRepository(runtime_database),
        PostgresTaskCommandRepository(runtime_database),
    )
    now = datetime.now(UTC)
    task = HumanTask(
        id=uuid4(),
        instance_id=instance.id,
        engine_task_id="task",
        node_id="review",
        state="assigned",
        revision=1,
        participants=(TaskParticipant(id=uuid4(), user_id=reviewer.id),),
        created_at=now,
        updated_at=now,
    )
    tasks.store_task(task, trace_id=uuid4())
    request = TaskActionRequest(
        action="complete", expected_revision=1, idempotency_key="approve", confirmed=True
    )
    assert version.blueprint.runtime_definition is not None
    transition = plan_action(
        task,
        version.blueprint.runtime_definition.human_tasks[0],
        request,
        reviewer.id,
        applicant.id,
    )
    now = datetime.now(UTC)
    receipt = CommandReceipt(
        id=uuid4(),
        target_id=task.id,
        business_id=instance.business_id,
        version_id=instance.version_id,
        actor_id=reviewer.id,
        kind="task",
        key=request.idempotency_key,
        request_hash="a" * 64,
        state="pending",
        revision=1,
        trace_id=uuid4(),
        created_at=now,
        updated_at=now,
    )
    command = TaskCommand(
        id=receipt.id,
        instance_id=instance.id,
        instance_revision=instance.revision,
        before=task,
        after=transition.task,
        request=request,
        engine_action=transition.engine_action,
        event_type=transition.event_type,
        outcome=transition.outcome,
        engine_user_id=transition.engine_user_id,
        fields=instance.fields,
    )
    events = runtime.events(instance.id)
    with pytest.raises(RuntimeError):
        with commands.transaction():
            commands.reserve(receipt, command)
            raise RuntimeError("abort entire enqueue")
    assert tasks.task(task.id) == task
    assert runtime.existing(reviewer.id, "approve") is None
    assert runtime.events(instance.id) == events
    commands.reserve(receipt, command)
    assert PostgresTaskCommandRepository(runtime_database).command(receipt.id) == command
    assert runtime.receipt(receipt.id) == receipt
    reserved = tasks.task(task.id)
    assert reserved.revision == 2 and reserved.pending_command_id == receipt.id
    assert reserved.state == "assigned" and reserved.participants == task.participants
    assert runtime.events(instance.id)[-1].event_type == "task.action_requested"
    assert runtime.events(instance.id)[-1].id in {e.id for e in runtime.outbox()}
    with pytest.raises(RuntimeConflict):
        commands.reserve(receipt.model_copy(update={"id": uuid4(), "key": "competing"}), command)
    dispatching = commands.advance(receipt, "dispatching")
    with pytest.raises(RuntimeError):
        with commands.transaction():
            commands.advance(dispatching, "succeeded")
            raise RuntimeError("abort success persistence")
    assert tasks.task(task.id) == reserved
    assert runtime.receipt(receipt.id).state == "dispatching"
    succeeded = commands.advance(dispatching, "succeeded")
    finished = PostgresTaskRepository(runtime_database).task(task.id)
    assert succeeded.state == "succeeded" and finished.state == "completed"
    assert finished.revision == 3 and finished.pending_command_id is None
    assert finished.participants[0].state == "completed"
    assert finished.participants[0].outcome == "accepted"
    assert finished.participants[0].id == task.participants[0].id
    assert runtime.instance(instance.id).business_status_id == instance.business_status_id
    assert runtime.events(instance.id)[-1].event_type == "task.completed"
    assert runtime.events(instance.id)[-1].id in {e.id for e in runtime.outbox()}
    with pytest.raises(RuntimeConflict):
        commands.advance(dispatching, "succeeded")
    from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
    from agent_platform_api.authorization.domain import (
        DecisionEffect,
        PermissionDomain,
        PermissionPolicy,
        Subject,
        SubjectKind,
    )
    from agent_platform_api.authorization.errors import AccessDeniedError
    from agent_platform_api.authorization.service import AuthorizationService
    from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository
    from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
    from agent_platform_api.role.service import BusinessRoleService
    from agent_platform_api.runtime.authorization import RuntimeAuthorization
    from agent_platform_api.runtime.task_action_service import TaskActionService
    from agent_platform_api.runtime.task_service import HumanTaskService

    identities.register_identity_provider(name="Test", issuer="https://action.example.test")
    identities.bind_identity(
        platform_user_id=applicant.id, issuer="https://action.example.test", subject="admin"
    )
    access = PostgresAccessRepository(runtime_database)
    access.bootstrap(applicant.id, trusted_issuer="https://action.example.test")
    authorization = RuntimeAuthorization(
        access,
        PostgresPrincipalDirectory(runtime_database),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    human = HumanTaskService(
        tasks,
        runtime,
        PostgresBusinessRepository(runtime_database),
        PostgresRuntimePeople(runtime_database),
        authorization,
    )
    actions = TaskActionService(human, commands)
    next_task = task.model_copy(
        update={
            "id": uuid4(),
            "engine_task_id": "second-task",
            "participants": (TaskParticipant(id=uuid4(), user_id=reviewer.id),),
        }
    )
    tasks.store_task(next_task, trace_id=uuid4())
    next_request = request.model_copy(update={"idempotency_key": "second-action"})
    reviewer_subject = Subject(reviewer.id, SubjectKind.HUMAN)
    with pytest.raises(AccessDeniedError):
        actions.submit(next_task.id, next_request, subject=reviewer_subject, trace_id=uuid4())
    role_id = version.blueprint.bindings[0].reference.resource_id
    roles = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database))
    roles.assign_user(role_id, reviewer.id)
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        role_id,
        (
            PermissionPolicy(
                uuid4(),
                role_id,
                PermissionDomain.BUSINESS,
                "complete",
                "human_task",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=instance.business_id,
                business_version_id=instance.version_id,
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=applicant.id,
    )
    with pytest.raises(AccessDeniedError):
        actions.submit(
            next_task.id,
            next_request,
            subject=Subject(reviewer.id, SubjectKind.SERVICE),
            trace_id=uuid4(),
        )
    queued = actions.submit(next_task.id, next_request, subject=reviewer_subject, trace_id=uuid4())
    assert queued.kind == "task" and queued.state == "pending"
    assert (
        actions.submit(next_task.id, next_request, subject=reviewer_subject, trace_id=uuid4()).id
        == queued.id
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        role_id,
        (),
        expected_version=access.policy_state()[0],
        actor_id=applicant.id,
    )
    with pytest.raises(AccessDeniedError):
        actions.revalidate(queued)
    with pytest.raises(AccessDeniedError):
        actions.submit(next_task.id, next_request, subject=reviewer_subject, trace_id=uuid4())
    failed = commands.advance(queued, "failed", error_code="access_denied")
    assert failed.state == "failed"
    released = tasks.task(next_task.id)
    assert released.state == "assigned" and released.pending_command_id is None
    assert released.participants == next_task.participants
    from dataclasses import dataclass

    from agent_platform_api.runtime.task_dispatch import TaskDispatcher

    @dataclass(frozen=True)
    class EngineError:
        code: str = "engine_timeout"
        outcome_unknown: bool = True

    @dataclass(frozen=True)
    class Record:
        id: str = "second-task"
        definition_id: str = "definition"
        instance_id: str = "process"
        node_id: str = "review"
        ended: bool = False
        command_id: str | None = None
        assignee: str | None = None
        owner: str | None = None
        delegation_state: str | None = None
        delete_reason: str | None = None
        business_key: str | None = None

    @dataclass(frozen=True)
    class Result:
        records: tuple[Record, ...] = ()
        error: EngineError | None = None

    class LostCompletion:
        writes = 0
        completed: str | None = None

        def claim_task(self, *args: object) -> Result:
            raise AssertionError("unexpected management effect during completion")

        release_task = claim_task
        assign_task = claim_task
        delegate_task = claim_task
        resolve_task = claim_task
        cancel_instance = claim_task

        def instance(self, instance_id: str, trace_id: str, *, history: bool = False) -> Result:
            raise AssertionError("unexpected process operation during completion")

        def read_task(self, task_id: str, trace_id: str, *, history: bool = False) -> Result:
            assert task_id == "second-task"
            return Result((Record(ended=self.completed is not None),))

        def complete_task(
            self, task_id: str, outcome: str, marker: str, command_id: str, trace_id: str
        ) -> Result:
            assert outcome == "accepted" and task_id == "second-task"
            assert marker == "platform_command_" + next_task.id.hex
            self.writes += 1
            self.completed = command_id
            return Result(error=EngineError())

        def completion_marker(self, instance_id: str, marker: str, trace_id: str) -> Result:
            return Result((Record(command_id=self.completed),))

    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        role_id,
        (
            PermissionPolicy(
                uuid4(),
                role_id,
                PermissionDomain.BUSINESS,
                "complete",
                "human_task",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=instance.business_id,
                business_version_id=instance.version_id,
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=applicant.id,
    )
    recovery = actions.submit(
        next_task.id,
        next_request.model_copy(
            update={"expected_revision": released.revision, "idempotency_key": "recover"}
        ),
        subject=reviewer_subject,
        trace_id=uuid4(),
    )
    engine = LostCompletion()
    worker = TaskDispatcher(actions, engine)
    with commands.transaction(), pytest.raises(RuntimeError, match="standalone"):
        worker.dispatch(recovery.id)
    unknown = worker.dispatch(recovery.id)
    assert unknown.state == "outcome_unknown" and engine.writes == 1
    assert tasks.task(next_task.id).state == "assigned"
    assert worker.dispatch(recovery.id) == unknown and engine.writes == 1
    recovered = worker.reconcile(recovery.id)
    assert recovered.state == "succeeded" and engine.writes == 1
    assert tasks.task(next_task.id).state == "completed"
    assert worker.reconcile(recovery.id) == recovered and engine.writes == 1
