"""5e on real PostgreSQL: terminate end to end and file-field attachment facts."""

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_instance_attachments import scenario as scenario
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.authorization import AgentAuthorization
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.instance_attachments import AttachFile, RemoveAttachment
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
from agent_platform_api.persistence.task_repository import PostgresTaskRepository
from agent_platform_api.runtime.domain import BusinessStart, RuntimeConflict
from agent_platform_api.runtime.tasks import HumanTask, TaskParticipant
from agent_platform_api.runtime.termination import (
    InstanceTermination,
    InstanceTerminationDispatcher,
    TerminateRequest,
)

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


class FakeEngine:
    def __init__(self) -> None:
        self.cancelled: list[tuple[str, str]] = []

    def cancel_instance(self, instance_id, command_id, trace_id):
        self.cancelled.append((instance_id, command_id))
        return SimpleNamespace(error=None, records=())

    def instance(self, *args, **kwargs):
        return SimpleNamespace(error=None, records=())


MIGRATION = (
    Path(__file__).parents[3] / "migrations/platform/0085_runtime_test_instance_terminate.up.sql"
)


def apply_0085(s) -> None:
    with psycopg.connect(s.dsn, autocommit=True) as c:
        c.execute(MIGRATION.read_text())


def grant_terminate(s) -> None:
    apply_0085(s)
    role = s.secured.roles.create_role(code="terminator", name="Terminate test instances")
    s.secured.roles.assign_user(role.id, s.secured.admin_id)
    existing = tuple(p for p in s.secured.store.policy_snapshot().policies if p.role_id == role.id)
    assert not existing
    s.secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        (
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                "terminate",
                "runtime_test_instance",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        ),
        expected_version=s.secured.store.policy_state()[0],
        actor_id=s.secured.admin_id,
    )


def run_instance(s):
    repo = s.service.runtime.repository
    start = repo.existing(s.secured.reader_id, "fixture-start")
    assert start is not None
    repo.advance(repo.advance(start, "dispatching"), "succeeded", process_instance_id="proc-5e")
    instance = repo.instance(s.instance)
    now = datetime.now(UTC)
    task = HumanTask(
        id=uuid4(),
        instance_id=instance.id,
        engine_task_id="engine-task-5e",
        node_id="review",
        state="assigned",
        revision=1,
        created_at=now,
        updated_at=now,
        participants=(TaskParticipant(id=uuid4(), user_id=s.secured.reader_id),),
    )
    with psycopg.connect(s.dsn, autocommit=True) as c:
        # Scenario blueprint has no human nodes; only that insert guard is skipped.
        c.execute("ALTER TABLE platform_runtime.human_tasks DISABLE TRIGGER task_guard")
        try:
            PostgresTaskRepository(s.dsn).store_task(task, trace_id=uuid4())
        finally:
            c.execute("ALTER TABLE platform_runtime.human_tasks ENABLE TRIGGER task_guard")
    return instance, task


def services(s):
    repo = PostgresRuntimeRepository(s.dsn)
    commands = PostgresTaskCommandRepository(s.dsn)
    access = s.secured.access
    authority = AgentAuthorization(access.repository, access.directory, access.authorization)
    return repo, commands, InstanceTermination(repo, commands, authority)


def test_terminate_end_to_end_with_real_repositories_and_fake_engine(scenario):
    s = scenario
    grant_terminate(s)
    instance, task = run_instance(s)
    repo, commands, service = services(s)
    admin = Subject(s.secured.admin_id, SubjectKind.HUMAN)
    body = TerminateRequest(
        expected_revision=instance.revision, reason="卡住的测试流程", idempotency_key="term-1"
    )
    with pytest.raises(AccessDeniedError):
        service.request(instance.id, body, subject=s.actor, trace_id=uuid4())
    receipt = service.request(instance.id, body, subject=admin, trace_id=uuid4())
    assert (receipt.kind, receipt.state, receipt.target_id) == ("terminate", "pending", instance.id)
    assert service.request(instance.id, body, subject=admin, trace_id=uuid4()) == receipt
    engine = FakeEngine()
    done = InstanceTerminationDispatcher(repo, commands, engine).dispatch(receipt.id)
    assert engine.cancelled == [("proc-5e", str(receipt.id))]
    assert done.state == "succeeded"
    ended = repo.instance(instance.id)
    assert ended.workflow_state == "cancelled" and ended.revision == instance.revision + 1
    closed = PostgresTaskRepository(s.dsn).task(task.id)
    assert closed.state == "cancelled"
    assert all(p.state == "closed" for p in closed.participants)
    with psycopg.connect(s.dsn) as c:
        events = {
            row[0]
            for row in c.execute(
                "SELECT event_type FROM platform_runtime.events WHERE instance_id=%s",
                (instance.id,),
            )
        }
    assert {"instance.cancelled", "task.cancelled", "instance.terminate_requested"} <= events
    with pytest.raises(RuntimeConflict, match="instance_already_ended"):
        service.request(
            instance.id,
            TerminateRequest(
                expected_revision=ended.revision, reason="x", idempotency_key="term-2"
            ),
            subject=admin,
            trace_id=uuid4(),
        )
    assert service.request(instance.id, body, subject=admin, trace_id=uuid4()).id == receipt.id


def second_instance(s):
    runtime = s.service.runtime
    deployment = runtime.repository.instance(s.instance).deployment_id
    other = runtime.start(
        BusinessStart(deployment_id=deployment, source="api", idempotency_key="second-start"),
        actor_id=s.secured.reader_id,
        trace_id=uuid4(),
    )
    return other.target_id


def test_attachment_facts_for_file_fields_and_referenced_removal_guard(scenario):
    s = scenario
    repo = s.service.runtime.repository
    own = s.attach().attachment_id
    other_instance = second_instance(s)
    foreign = s.service.attach(
        other_instance,
        AttachFile(
            file_id=s.file, purpose="support", expected_instance_revision=1, idempotency_key=uuid4()
        ),
        s.actor,
        uuid4(),
    ).attachment_id
    assert repo.instance_attachment_attached(s.instance, own) is True
    assert repo.instance_attachment_attached(s.instance, foreign) is False
    assert repo.instance_attachment_attached(other_instance, own) is False
    assert repo.instance_attachment_attached(s.instance, uuid4()) is False
    version = (
        repo.version(*(lambda i: (i.business_id, i.version_id))(repo.instance(s.instance)))
        if hasattr(repo, "version")
        else None
    )
    assert version is not None
    field = next(f for f in version.blueprint.fields)
    with psycopg.connect(s.dsn) as c:
        c.execute(
            "UPDATE platform_runtime.instances SET fields=%s::jsonb, "
            "revision=revision+1 WHERE id=%s",
            (json.dumps({str(field.id): str(own)}), s.instance),
        )
    # a file-typed field referencing the attachment blocks removal
    removal = RemoveAttachment(
        expected_revision=1, expected_instance_revision=2, idempotency_key=uuid4()
    )

    class Pinned:
        def __init__(self, inner):
            self.inner = inner

        def version(self, business, version_id):
            real = self.inner.version(business, version_id)
            fields = tuple(
                f.model_copy(update={"field_type": "file"}) if f.id == field.id else f
                for f in real.blueprint.fields
            )
            return real.model_copy(
                update={"blueprint": real.blueprint.model_copy(update={"fields": fields})}
            )

    s.service.runtime.versions = Pinned(s.service.runtime.versions)  # type: ignore[assignment]
    with pytest.raises(ContentError, match="attachment_referenced_by_field"):
        s.service.remove(s.instance, own, removal, s.actor, uuid4())
    with psycopg.connect(s.dsn) as c:
        c.execute(
            "UPDATE platform_runtime.instances SET fields='{}'::jsonb, "
            "revision=revision+1 WHERE id=%s",
            (s.instance,),
        )
    s.service.remove(
        s.instance,
        own,
        RemoveAttachment(
            expected_revision=1, expected_instance_revision=3, idempotency_key=uuid4()
        ),
        s.actor,
        uuid4(),
    )
    assert repo.instance_attachment_attached(s.instance, own) is False
