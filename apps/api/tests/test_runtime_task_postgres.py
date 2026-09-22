from datetime import UTC, datetime
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_blueprint_contract import runtime_blueprint_payload
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.business.domain import Blueprint, ResourceKind
from agent_platform_api.business.proposals import Interview, SetMetadata
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_repository import PostgresTaskRepository
from agent_platform_api.role.service import BusinessRoleService
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.tasks import HumanTask, TaskParticipant

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_human_task_and_participant_facts_survive_restart_with_atomic_events(
    runtime_database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    applicant, reviewer = identities.create_platform_user(), identities.create_platform_user()
    data = runtime_blueprint_payload()
    data["workflow"]["nodes"][-1]["role_need"] = "Existing reviewer"
    data["runtime_definition"]["human_tasks"][0]["assignment"]["user_ids"] = [str(reviewer.id)]
    versions = PostgresBusinessRepository(runtime_database)
    role = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database)).create_role(
        code="reviewer", name="Existing reviewer"
    )
    catalog = PostgresModelingResourceCatalog(runtime_database)
    modeling = ModelingService(versions, catalog=catalog)
    business = modeling.create(
        Blueprint.model_validate(data), actor_id=applicant.id, trace_id=uuid4()
    )
    proposal = modeling.propose(
        business.id,
        1,
        Interview(
            statement="Analyze the declared human role need",
            operations=(SetMetadata(value=business.blueprint.metadata),),
        ),
        actor_id=applicant.id,
        trace_id=uuid4(),
    )
    confirmed = modeling.confirm(
        business.id, proposal.id, 1, actor_id=applicant.id, trace_id=uuid4()
    )
    role_resource = catalog.get(ResourceKind.ROLE, role.id)
    assert role_resource is not None
    bound = modeling.bind(
        business.id,
        confirmed.revision,
        confirmed.blueprint.requirements[0].id,
        role.id,
        role_resource.version,
        actor_id=applicant.id,
        trace_id=uuid4(),
    )
    version = modeling.freeze(business.id, bound.revision, actor_id=applicant.id, trace_id=uuid4())
    runtime = PostgresRuntimeRepository(runtime_database)
    service = RuntimeService(runtime, versions)
    deployment = service.deploy(
        business.id, version.id, actor_id=applicant.id, key="deploy", trace_id=uuid4()
    )
    runtime.advance(
        runtime.advance(deployment, "dispatching"),
        "succeeded",
        deployment_id="engine-deploy",
        definition_id="engine-definition",
    )
    command = service.start(
        BusinessStart(deployment_id=deployment.target_id, source="api", idempotency_key="start"),
        actor_id=applicant.id,
        trace_id=uuid4(),
    )
    runtime.advance(
        runtime.advance(command, "dispatching"), "succeeded", process_instance_id="engine-instance"
    )
    instance = runtime.instance(command.target_id)
    now = datetime.now(UTC)
    task = HumanTask(
        id=uuid4(),
        instance_id=instance.id,
        engine_task_id="engine-task-1",
        node_id="review",
        state="assigned",
        revision=1,
        created_at=now,
        updated_at=now,
        participants=(TaskParticipant(id=uuid4(), user_id=reviewer.id),),
    )
    repository = PostgresTaskRepository(runtime_database)
    repository.store_task(task, trace_id=uuid4())
    restarted = PostgresTaskRepository(runtime_database)
    assert restarted.task(task.id) == task
    assert restarted.find_engine_task("engine-task-1") == task
    events = runtime.events(instance.id)
    created = [event for event in events if event.event_type == "task.created"]
    assert len(created) == 1 and created[0].aggregate_id == task.id
    assert (
        created[0].source == "engine"
        and created[0].actor_id is None
        and created[0].command_id is None
    )
    assert created[0].id in {event.id for event in runtime.outbox()}
    with pytest.raises(RuntimeError):
        with repository.transaction():
            repository.store_task(
                task.model_copy(
                    update={"id": uuid4(), "engine_task_id": "rolled-back", "participants": ()}
                ),
                trace_id=uuid4(),
            )
            raise RuntimeError("controlled rollback")
    assert repository.find_engine_task("rolled-back") is None
    assert runtime.events(instance.id) == events
    from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
    from agent_platform_api.authorization.domain import (
        DecisionEffect,
        PermissionDomain,
        PermissionPolicy,
    )
    from agent_platform_api.authorization.service import AuthorizationService
    from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
    from agent_platform_api.runtime.authorization import RuntimeAuthorization
    from agent_platform_api.runtime.task_service import HumanTaskService
    from agent_platform_api.runtime.tasks import TaskObservation

    identities.register_identity_provider(name="Synthetic", issuer="https://tasks.example.test")
    identities.bind_identity(
        platform_user_id=applicant.id, issuer="https://tasks.example.test", subject="admin"
    )
    access = PostgresAccessRepository(runtime_database)
    access.bootstrap(applicant.id, trusted_issuer="https://tasks.example.test")
    authorizer = RuntimeAuthorization(
        access,
        PostgresPrincipalDirectory(runtime_database),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    tasks = HumanTaskService(
        repository, runtime, versions, PostgresRuntimePeople(runtime_database), authorizer
    )
    observation = TaskObservation(
        engine_task_id="engine-task-2",
        process_instance_id="engine-instance",
        definition_id="engine-definition",
        node_id="review",
    )
    unresolved = tasks.observe(instance.id, observation, trace_id=uuid4())
    assert unresolved.state == "intervention_required"
    assert tasks.observe(instance.id, observation, trace_id=uuid4()).id == unresolved.id
    roles = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database))
    roles.assign_user(role.id, reviewer.id)
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        role.id,
        (
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.BUSINESS,
                "complete",
                "human_task",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=business.id,
                business_version_id=version.id,
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=applicant.id,
    )
    ready = tasks.observe(
        instance.id,
        observation.model_copy(update={"engine_task_id": "engine-task-3"}),
        trace_id=uuid4(),
    )
    assert ready.state == "assigned" and ready.participants[0].user_id == reviewer.id
    assert repository.task(unresolved.id).state == "intervention_required"
    from dataclasses import dataclass

    from agent_platform_api.runtime.engine import EngineError
    from agent_platform_api.runtime.task_observer import TaskObserver

    @dataclass(frozen=True)
    class EngineTask:
        id: str = "engine-task-3"
        definition_id: str = "engine-definition"
        instance_id: str = "engine-instance"
        node_id: str = "review"

    @dataclass(frozen=True)
    class EngineTasks:
        records: tuple[EngineTask, ...] = (EngineTask(),)
        total: int = 1
        error: EngineError | None = None

    class TaskEngine:
        def tasks(self, instance_id: str, trace_id: str, *, offset: int = 0) -> EngineTasks:
            assert instance_id == "engine-instance" and offset == 0
            return EngineTasks()

    observer = TaskObserver(tasks, TaskEngine())
    assert observer.synchronize(instance.id) == (ready,)
    with repository.transaction(), pytest.raises(RuntimeError, match="standalone"):
        observer.synchronize(instance.id)
    from agent_platform_api.runtime.domain import RuntimeConflict

    with pytest.raises(RuntimeConflict):
        tasks.observe(
            instance.id,
            observation.model_copy(update={"definition_id": "wrong-version"}),
            trace_id=uuid4(),
        )
