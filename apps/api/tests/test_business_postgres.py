from __future__ import annotations

from collections.abc import Iterator
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.business.domain import Blueprint, Metadata
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def modeling_database(database: str) -> Iterator[str]:  # noqa: F811
    runner = BusinessMigrationRunner(database)
    runner.up()
    try:
        yield database
    finally:
        runner.down()


def test_create_business_starts_one_draft_and_preserves_actor(modeling_database: str) -> None:
    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    created = service.create(
        Blueprint(metadata=Metadata(name="A new business", purpose="Model without a template")),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    retrieved = service.get(created.id)
    assert retrieved == created
    assert retrieved.revision == 1
    assert retrieved.owner_id == actor.id
    assert retrieved.blueprint.metadata.name == "A new business"
    assert len(service.history(created.id)) == 1
    assert [event.operation for event in service.events(created.id)] == ["business.created"]


def test_stale_draft_write_fails_without_overwriting_history(modeling_database: str) -> None:
    from agent_platform_api.business.errors import RevisionConflict

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    first = service.create(
        Blueprint(metadata=Metadata(name="Original", purpose="Initial facts")),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    second = service.save(
        first.id,
        1,
        Blueprint(metadata=Metadata(name="Revised", purpose="Confirmed facts")),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    with pytest.raises(RevisionConflict):
        service.save(
            first.id,
            1,
            first.blueprint,
            actor_id=actor.id,
            trace_id=uuid4(),
        )
    assert service.get(first.id) == second
    assert second.draft_id == first.draft_id and second.revision == 2
    assert [r.blueprint.metadata.name for r in service.history(first.id)] == ["Original", "Revised"]
    assert [e.operation for e in service.events(first.id)] == ["business.created", "draft.saved"]


def test_structured_proposal_changes_nothing_until_explicit_confirmation(
    modeling_database: str,
) -> None:
    from agent_platform_api.business.proposals import Interview, SetMetadata

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    first = service.create(
        Blueprint(metadata=Metadata(name="Before", purpose="Initial")),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    proposal = service.propose(
        first.id,
        1,
        Interview(
            statement="Rename after discussion",
            operations=(SetMetadata(value=Metadata(name="After", purpose="Confirmed")),),
        ),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    assert service.get(first.id).blueprint.metadata.name == "Before"
    assert proposal.base_revision == 1
    assert proposal.diff[0].section == "metadata"
    applied = service.confirm(first.id, proposal.id, 1, actor_id=actor.id, trace_id=uuid4())
    assert applied.blueprint.metadata.name == "After"
    assert applied.revision == 2
    assert service.get_proposal(first.id, proposal.id).status == "confirmed"


def test_knowledge_requirements_are_generated_by_analysis_not_direct_save(
    modeling_database: str,
) -> None:
    from agent_platform_api.business.domain import Workflow, WorkflowNode
    from agent_platform_api.business.errors import ModelingError
    from agent_platform_api.business.proposals import Interview, SetWorkflow

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    first = service.create(
        Blueprint(metadata=Metadata(name="Analysis", purpose="Understand a rule")),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    workflow = Workflow(
        id=uuid4(),
        revision=1,
        bpmn_xml='<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">'
        '<process id="flow"><userTask id="check"/></process></definitions>',
        nodes=(
            WorkflowNode(
                id="check",
                name="Check",
                kind="human_task",
                knowledge_needs=("Current safety guidance",),
            ),
        ),
    )
    proposal = service.propose(
        first.id,
        1,
        Interview(statement="Analyze needed guidance", operations=(SetWorkflow(value=workflow),)),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    assert len(proposal.proposed.requirements) == 1
    requirement = proposal.proposed.requirements[0]
    assert requirement.kind == "knowledge_asset"
    assert requirement.source_node_id == "check"
    assert not service.get(first.id).blueprint.requirements
    with pytest.raises(ModelingError, match="generated"):
        service.save(first.id, 1, proposal.proposed, actor_id=actor.id, trace_id=uuid4())
    confirmed = service.confirm(first.id, proposal.id, 1, actor_id=actor.id, trace_id=uuid4())
    assert confirmed.blueprint.requirements[0].id == requirement.id


def test_binding_requires_exact_existing_resource_and_preserves_role_catalog(
    modeling_database: str,
) -> None:
    from agent_platform_api.business.domain import ResourceKind
    from agent_platform_api.business.errors import ModelingError
    from agent_platform_api.business.proposals import DetectNeed, Interview, ResourceNeed
    from agent_platform_api.business.resources import RegistryResource, StaticResourceCatalog

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    resource_id = uuid4()
    catalog = StaticResourceCatalog(
        (RegistryResource(id=resource_id, kind=ResourceKind.ROLE, name="Reviewer", version="7"),)
    )
    service = ModelingService(PostgresBusinessRepository(modeling_database), catalog=catalog)
    business = service.create(
        Blueprint(metadata=Metadata(name="Binding", purpose="Use existing")),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    proposal = service.propose(
        business.id,
        1,
        Interview(
            statement="Need a reviewer",
            operations=(
                DetectNeed(value=ResourceNeed(kind=ResourceKind.ROLE, description="Reviewer")),
            ),
        ),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    confirmed = service.confirm(business.id, proposal.id, 1, actor_id=actor.id, trace_id=uuid4())
    requirement_id = confirmed.blueprint.requirements[0].id
    with pytest.raises(ModelingError, match="missing_dependency"):
        service.bind(
            business.id,
            2,
            requirement_id,
            resource_id,
            "wrong",
            actor_id=actor.id,
            trace_id=uuid4(),
        )
    bound = service.bind(
        business.id, 2, requirement_id, resource_id, "7", actor_id=actor.id, trace_id=uuid4()
    )
    assert bound.blueprint.bindings[0].reference.resource_id == resource_id
    assert bound.blueprint.bindings[0].reference.version == "7"
    assert service.get(business.id).revision == 3
    assert len(catalog.search(ResourceKind.ROLE, "Reviewer")) == 1
    impacts = service.impact(ResourceKind.ROLE, resource_id)
    assert [(i.business_id, i.revision) for i in impacts] == [(business.id, 3)]


def test_freeze_is_immutable_test_candidate_not_publication(modeling_database: str) -> None:
    from business_fixtures import structurally_ready_blueprint

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    first = service.create(structurally_ready_blueprint(), actor_id=actor.id, trace_id=uuid4())
    readiness = service.readiness(first.id)
    assert readiness.design_ready and readiness.test_ready
    assert not readiness.production_ready
    version = service.freeze(first.id, 1, actor_id=actor.id, trace_id=uuid4())
    assert version.status == "Frozen"
    assert len(version.integrity_hash) == 64
    assert version.blueprint == first.blueprint
    service.save(
        first.id, 1, structurally_ready_blueprint("Changed"), actor_id=actor.id, trace_id=uuid4()
    )
    assert service.version(first.id, version.id) == version
    assert service.get(first.id).blueprint.metadata.name == "Changed"
    assert [v.id for v in service.versions(first.id)] == [version.id]


def test_freezing_same_revision_is_idempotent(modeling_database: str) -> None:
    from business_fixtures import structurally_ready_blueprint

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    business = service.create(structurally_ready_blueprint(), actor_id=actor.id, trace_id=uuid4())
    first = service.freeze(business.id, 1, actor_id=actor.id, trace_id=uuid4())
    second = service.freeze(business.id, 1, actor_id=actor.id, trace_id=uuid4())
    assert second == first
    assert len(service.events(business.id)) == 2


def test_concurrent_edit_has_one_winner_and_one_explicit_conflict(modeling_database: str) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from business_fixtures import structurally_ready_blueprint

    from agent_platform_api.business.errors import RevisionConflict

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    first = service.create(structurally_ready_blueprint(), actor_id=actor.id, trace_id=uuid4())

    def edit(name: str) -> str:
        try:
            service.save(
                first.id, 1, structurally_ready_blueprint(name), actor_id=actor.id, trace_id=uuid4()
            )
            return "saved"
        except RevisionConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(edit, ("First writer", "Second writer"))) == [
            "conflict",
            "saved",
        ]
    assert service.get(first.id).revision == 2
    assert len(service.history(first.id)) == 2


def test_proposal_provider_cannot_insert_unverified_bindings(modeling_database: str) -> None:
    from datetime import UTC, datetime

    from agent_platform_api.business.domain import (
        Requirement,
        ResourceBinding,
        ResourceKind,
        ResourceReference,
    )
    from agent_platform_api.business.errors import ModelingError
    from agent_platform_api.business.proposals import Interview, SetMetadata

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    repository = PostgresBusinessRepository(modeling_database)
    base = ModelingService(repository).create(
        Blueprint(metadata=Metadata(name="Untrusted model", purpose="No binding authority")),
        actor_id=actor.id,
        trace_id=uuid4(),
    )

    class UntrustedProvider:
        def propose(self, blueprint: Blueprint, interview: Interview) -> Blueprint:
            requirement = Requirement(id=uuid4(), kind=ResourceKind.ROLE, description="Invented")
            return blueprint.model_copy(
                update={
                    "requirements": (requirement,),
                    "bindings": (
                        ResourceBinding(
                            requirement_id=requirement.id,
                            reference=ResourceReference(resource_id=uuid4(), version="invented"),
                            confirmed_by=actor.id,
                            confirmed_at=datetime.now(UTC),
                        ),
                    ),
                }
            )

    service = ModelingService(repository, UntrustedProvider())
    with pytest.raises(ModelingError, match="binding"):
        service.propose(
            base.id,
            1,
            Interview(
                statement="Untrusted suggestion",
                operations=(SetMetadata(value=base.blueprint.metadata),),
            ),
            actor_id=actor.id,
            trace_id=uuid4(),
        )
    assert service.get(base.id) == base


def test_migration_rejects_snapshot_mutation_and_validates_round_trip(
    modeling_database: str,
) -> None:
    import psycopg
    from business_fixtures import structurally_ready_blueprint

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    first = service.create(structurally_ready_blueprint(), actor_id=actor.id, trace_id=uuid4())
    version = service.freeze(first.id, 1, actor_id=actor.id, trace_id=uuid4())
    with pytest.raises(psycopg.Error, match="immutable"):
        with psycopg.connect(modeling_database) as connection:
            connection.execute(
                "UPDATE platform_business.versions SET hash = %s WHERE id = %s",
                ("0" * 64, version.id),
            )
    assert service.version(first.id, version.id) == version
    runner = BusinessMigrationRunner(modeling_database)
    runner.up()
    assert runner.is_applied()
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()


def test_failed_outbox_insert_rolls_back_draft_and_revision(modeling_database: str) -> None:
    import psycopg
    from business_fixtures import structurally_ready_blueprint

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    first = service.create(structurally_ready_blueprint(), actor_id=actor.id, trace_id=uuid4())
    before = service.events(first.id)
    with psycopg.connect(modeling_database) as connection:
        connection.execute("""
            CREATE FUNCTION platform_business.test_outbox_failure() RETURNS trigger
            LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic outbox failure'; END; $$;
            CREATE TRIGGER test_outbox_failure BEFORE INSERT ON platform_business.outbox
            FOR EACH ROW EXECUTE FUNCTION platform_business.test_outbox_failure();
        """)
    try:
        with pytest.raises(psycopg.Error, match="synthetic outbox failure"):
            service.save(
                first.id,
                1,
                structurally_ready_blueprint("Not committed"),
                actor_id=actor.id,
                trace_id=uuid4(),
            )
        assert service.get(first.id) == first
        assert len(service.history(first.id)) == 1
        assert service.events(first.id) == before
    finally:
        with psycopg.connect(modeling_database) as connection:
            connection.execute("DROP TRIGGER test_outbox_failure ON platform_business.outbox")
            connection.execute("DROP FUNCTION platform_business.test_outbox_failure()")


def test_rollback_restrict_preserves_facts_when_future_module_references_version(
    modeling_database: str,
) -> None:
    import psycopg
    from business_fixtures import structurally_ready_blueprint

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    first = service.create(structurally_ready_blueprint(), actor_id=actor.id, trace_id=uuid4())
    version = service.freeze(first.id, 1, actor_id=actor.id, trace_id=uuid4())
    with psycopg.connect(modeling_database) as connection:
        connection.execute("""
            CREATE TABLE public.s2_rollback_reference (
                id uuid REFERENCES platform_business.versions(id)
            )
        """)
        connection.execute("INSERT INTO public.s2_rollback_reference VALUES (%s)", (version.id,))
    try:
        with pytest.raises(psycopg.Error):
            BusinessMigrationRunner(modeling_database).down()
        assert service.version(first.id, version.id) == version
        assert service.get(first.id) == first
        assert len(service.events(first.id)) == 2
    finally:
        with psycopg.connect(modeling_database) as connection:
            connection.execute("DROP TABLE public.s2_rollback_reference")
