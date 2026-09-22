from collections.abc import Iterator
from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.runtime_migrations import RuntimeMigrationRunner
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.runtime.domain import BusinessStart, RuntimeConflict
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def runtime_database(modeling_database: str) -> Iterator[str]:  # noqa: F811
    runner = RuntimeMigrationRunner(modeling_database)
    runner.up()
    try:
        yield modeling_database
    finally:
        runner.down()


def test_deployment_intent_is_durable_idempotent_and_has_atomic_outbox(
    runtime_database: str,
) -> None:
    actor = IdentityService(PostgresIdentityRepository(runtime_database)).create_platform_user()
    versions = PostgresBusinessRepository(runtime_database)
    modeling = ModelingService(versions)
    data = structurally_ready_blueprint().model_dump(mode="json")
    data.update(schema_version="2", runtime_definition={"human_tasks": [], "status_mappings": []})
    business = modeling.create(Blueprint.model_validate(data), actor_id=actor.id, trace_id=uuid4())
    version = modeling.freeze(business.id, 1, actor_id=actor.id, trace_id=uuid4())
    repo = PostgresRuntimeRepository(runtime_database)
    service = RuntimeService(repo, versions)
    receipt = service.deploy(
        business.id, version.id, actor_id=actor.id, key="deploy-1", trace_id=uuid4()
    )
    duplicate = service.deploy(
        business.id, version.id, actor_id=actor.id, key="deploy-1", trace_id=uuid4()
    )
    assert receipt == duplicate
    assert receipt.state == "pending"
    forged = receipt.model_copy(update={"target_id": uuid4()})
    with pytest.raises(RuntimeConflict, match="command_revision_conflict"):
        repo.advance(forged, "dispatching")
    assert repo.receipt(receipt.id) == receipt
    restarted = PostgresRuntimeRepository(runtime_database)
    deployment = restarted.deployment(receipt.target_id)
    assert deployment.version_id == version.id
    assert deployment.environment == "TEST"
    assert deployment.definition_id is None
    assert restarted.receipt(receipt.id) == receipt
    assert [e.event_type for e in restarted.events(deployment.id)] == ["deployment.requested"]
    assert [e.id for e in restarted.outbox()] == [e.id for e in restarted.events(deployment.id)]
    with pytest.raises(RuntimeConflict):
        service.deploy(business.id, uuid4(), actor_id=actor.id, key="deploy-1", trace_id=uuid4())
    assert versions.version(business.id, version.id) == version
    # Unresolved commands cannot permanently hide later work behind a fixed first page.
    with repo.transaction():
        for index in range(101):
            service.deploy(
                business.id, version.id, actor_id=actor.id, key=f"queued-{index}", trace_id=uuid4()
            )
    first = repo.pending_commands()
    second = repo.pending_commands(after_id=first[-1].id)
    assert len(first) == 100 and len(second) == 2
    assert len({command.id for command in (*first, *second)}) == 102
    assert repo.pending_commands(after_id=second[-1].id) == ()


def test_runtime_rollback_preserves_identity_and_frozen_business(runtime_database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    actor = identities.create_platform_user()
    modeling = ModelingService(PostgresBusinessRepository(runtime_database))
    business = modeling.create(structurally_ready_blueprint(), actor_id=actor.id, trace_id=uuid4())
    version = modeling.freeze(business.id, 1, actor_id=actor.id, trace_id=uuid4())
    runner = RuntimeMigrationRunner(runtime_database)
    runner.down()
    assert not runner.is_applied()
    assert modeling.version(business.id, version.id) == version
    assert PostgresIdentityRepository(runtime_database).get_platform_user(actor.id) == actor
    runner.up()
    runner.up()
    assert runner.is_applied()


def test_runtime_down_refuses_unknown_foreign_references_atomically(runtime_database: str) -> None:
    import psycopg

    runner = RuntimeMigrationRunner(runtime_database)
    with psycopg.connect(runtime_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.runtime_guard_fixture "
            "(id uuid REFERENCES platform_runtime.deployments(id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert runner.is_applied()
        assert PostgresRuntimeRepository(runtime_database).outbox() == ()
    finally:
        with psycopg.connect(runtime_database) as connection:
            connection.execute("DROP TABLE platform_business.runtime_guard_fixture")


def test_start_pins_platform_instance_to_verified_deployment_and_preserves_business_status(
    runtime_database: str,
) -> None:
    actor = IdentityService(PostgresIdentityRepository(runtime_database)).create_platform_user()
    versions = PostgresBusinessRepository(runtime_database)
    modeling = ModelingService(versions)
    data = structurally_ready_blueprint().model_dump(mode="json")
    data.update(schema_version="2", runtime_definition={"human_tasks": [], "status_mappings": []})
    business = modeling.create(Blueprint.model_validate(data), actor_id=actor.id, trace_id=uuid4())
    version = modeling.freeze(business.id, 1, actor_id=actor.id, trace_id=uuid4())
    repo = PostgresRuntimeRepository(runtime_database)
    service = RuntimeService(repo, versions)
    deployment = service.deploy(
        business.id, version.id, actor_id=actor.id, key="deploy", trace_id=uuid4()
    )
    request = BusinessStart(
        deployment_id=deployment.target_id,
        source="api",
        idempotency_key="start",
        fields={str(data["fields"][0]["id"]): "Public input"},
    )
    with pytest.raises(RuntimeConflict, match="deployment_unavailable"):
        service.start(request, actor_id=actor.id, trace_id=uuid4())
    dispatching = repo.advance(deployment, "dispatching")
    repo.advance(
        dispatching, "succeeded", deployment_id="external-deploy", definition_id="definition-v1"
    )
    receipt = service.start(request, actor_id=actor.id, trace_id=uuid4())
    assert receipt == service.start(request, actor_id=actor.id, trace_id=uuid4())
    instance = PostgresRuntimeRepository(runtime_database).instance(receipt.target_id)
    assert instance.id != deployment.target_id and instance.process_instance_id is None
    assert instance.definition_id == "definition-v1" and instance.version_id == version.id
    assert instance.business_status_id == version.blueprint.statuses[0].id
    assert instance.workflow_state == "starting" and instance.integration_status == "pending"
    assert instance.applicant_id == actor.id
    assert [e.event_type for e in repo.events(instance.id)] == ["instance.start_requested"]
    import psycopg

    forged = instance.model_copy(update={"id": uuid4(), "definition_id": "another-version"})
    forged_receipt = receipt.model_copy(
        update={"id": uuid4(), "target_id": forged.id, "key": "forged"}
    )
    with pytest.raises(psycopg.DatabaseError):
        repo.store_instance(forged, forged_receipt)
    assert repo.instance(instance.id) == instance
