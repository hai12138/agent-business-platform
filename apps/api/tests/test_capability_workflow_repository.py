from collections.abc import Iterator
from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_capability_invocation import action_command
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.service import ModelingService
from agent_platform_api.capability.invocation import InvocationLedger
from agent_platform_api.capability.provider import ProviderResult
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.capability_workflow_migrations import (
    CapabilityWorkflowMigrationRunner,
)
from agent_platform_api.persistence.capability_workflow_repository import (
    PostgresCapabilityWorkflowRepository,
)
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.invocation_migrations import InvocationMigrationRunner
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def workflow_capability_database(runtime_database: str) -> Iterator[str]:  # noqa: F811
    runners: tuple[InvocationMigrationRunner | CapabilityWorkflowMigrationRunner, ...] = (
        InvocationMigrationRunner(runtime_database),
        CapabilityWorkflowMigrationRunner(runtime_database),
    )
    for runner in runners:
        runner.up()
    try:
        yield runtime_database
    finally:
        for runner in reversed(runners):
            runner.down()


def test_durable_occurrence_resume_is_atomic_restartable_and_never_reclaims_unknown(
    workflow_capability_database: str,
) -> None:
    dsn = workflow_capability_database
    owner = IdentityService(PostgresIdentityRepository(dsn)).create_platform_user()
    versions = PostgresBusinessRepository(dsn)
    modeling = ModelingService(versions)
    payload = structurally_ready_blueprint().model_dump(mode="json")
    payload.update(schema_version="2", runtime_definition={})
    business = modeling.create(
        Blueprint.model_validate(payload), actor_id=owner.id, trace_id=uuid4()
    )
    version = modeling.freeze(business.id, 1, actor_id=owner.id, trace_id=uuid4())
    runtime = PostgresRuntimeRepository(dsn)
    service = RuntimeService(runtime, versions)
    deployment = service.deploy(
        business.id, version.id, actor_id=owner.id, key="deploy", trace_id=uuid4()
    )
    runtime.advance(
        runtime.advance(deployment, "dispatching"),
        "succeeded",
        deployment_id="engine-deployment",
        definition_id="definition",
    )
    start = service.start(
        BusinessStart(deployment_id=deployment.target_id, source="api", idempotency_key="start"),
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    runtime.advance(
        runtime.advance(start, "dispatching"), "succeeded", process_instance_id="process"
    )
    ledger = InvocationLedger(PostgresInvocationRepository(dsn))
    command = action_command().model_copy(
        update={
            "instance_id": start.target_id,
            "business_id": business.id,
            "business_version_id": version.id,
            "deployment_id": deployment.target_id,
            "initiated_by": owner.id,
        }
    )
    invocation = ledger.enqueue(command)
    repository = PostgresCapabilityWorkflowRepository(dsn)
    link = repository.attach(
        runtime.instance(start.target_id),
        invocation,
        occurrence_id="occurrence",
        execution_id="execution",
    )
    assert (
        repository.attach(
            runtime.instance(start.target_id),
            invocation,
            occurrence_id="occurrence",
            execution_id="execution",
        )
        == link
    )
    assert repository.claim(link.id, patch={}) is None
    ledger.begin(invocation.id)
    verified = ledger.observe(
        invocation.id, ProviderResult(outcome="response", code="verified", output={"applied": True})
    )
    assert verified.state == "verified"
    field = str(version.blueprint.fields[0].id)
    before = runtime.instance(start.target_id)
    with pytest.raises(RuntimeError, match="abort"):
        with repository.transaction():
            assert repository.claim(link.id, patch={field: "Verified result"}) is not None
            raise RuntimeError("abort")
    assert runtime.instance(start.target_id) == before
    claimed = repository.claim(link.id, patch={field: "Verified result"})
    assert claimed is not None and claimed.state == "resuming"
    assert runtime.instance(start.target_id).fields == {field: "Verified result"}
    assert repository.claim(link.id, patch={field: "Changed"}) is None
    unknown = repository.advance(claimed, "unknown")
    restarted = PostgresCapabilityWorkflowRepository(dsn)
    assert restarted.get(link.id) == unknown
    assert restarted.claim(link.id, patch={}) is None
    assert restarted.advance(unknown, "resumed").state == "resumed"
    events = runtime.events(start.target_id)
    assert sum(e.event_type == "capability.resume_requested" for e in events) == 1
    assert sum(e.event_type == "capability.resumed" for e in events) == 1
    assert {e.id for e in events} <= {e.id for e in runtime.outbox()}
    import psycopg

    with psycopg.connect(dsn) as connection:
        connection.execute(
            "CREATE TABLE public.s4_workflow_guard "
            "(id uuid REFERENCES platform_capability_workflow.occurrences(id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            CapabilityWorkflowMigrationRunner(dsn).down()
        assert restarted.get(link.id).state == "resumed"
        assert runtime.events(start.target_id) == events
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("DROP TABLE public.s4_workflow_guard")
