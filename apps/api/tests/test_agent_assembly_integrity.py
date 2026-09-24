"""Agent assembly integrity through repositories/services and isolated migration interfaces."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.assembly import AgentAssemblyService
from agent_platform_api.agent.domain import Agent, AgentConfiguration, AgentVersion
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.publication import TestPublication as Publication
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.agent_migrations import AgentMigrationRunner
from agent_platform_api.persistence.agent_repository import PostgresAgentRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class AssemblyIntegrityScenario:
    source: PublicationScenario
    service: AgentAssemblyService
    publication: Publication
    draft: Agent
    frozen: AgentVersion


@pytest.fixture
def assembled_agent(agent_database: str) -> AssemblyIntegrityScenario:
    source = publication_scenario(agent_database)
    source.services.testing.query(source.candidate.id, subject=source.subject, trace_id=uuid4())
    publication = source.services.publications.publish(
        source.candidate.id, subject=source.subject, trace_id=uuid4()
    )
    grant_agent_authoring(agent_database, source)
    service = assembly_service(agent_database, source)
    config = AgentConfiguration(
        name="Exact published composition",
        instruction="Use only the selected published capability.",
        publication_ids=(publication.id,),
        model_policy=ResourceReference(resource_id=uuid4(), version="test-model-policy/1"),
    )
    first = service.create(config, subject=source.subject, trace_id=uuid4())
    frozen = service.freeze(first.id, first.revision, subject=source.subject, trace_id=uuid4())
    draft = service.update(
        first.id,
        first.revision,
        config.model_copy(update={"instruction": "A later, not yet frozen revision."}),
        subject=source.subject,
        trace_id=uuid4(),
    )
    return AssemblyIntegrityScenario(source, service, publication, draft, frozen)


def test_agent_migration_up_down_up_preserves_source_business_and_publication(
    agent_database: str, assembled_agent: AssemblyIntegrityScenario
) -> None:
    scenario = assembled_agent
    source = scenario.source
    runner = AgentMigrationRunner(agent_database)
    publications = source.services.publications.repository
    source_events = publications.events(source.candidate.id)
    runner.up()
    runner.up()
    assert (
        PostgresAgentRepository(agent_database).version(scenario.draft.id, scenario.frozen.id)
        == scenario.frozen
    )
    runner.down()
    assert not runner.is_applied()
    assert publications.publication(scenario.publication.id) == scenario.publication
    assert publications.candidate(source.candidate.id) == source.candidate
    assert publications.events(source.candidate.id) == source_events
    assert (
        source.services.publications.modeling.version(source.version.business_id, source.version.id)
        == source.version
    )
    runner.up()
    assert runner.is_applied()
    assert PostgresAgentRepository(agent_database).list_agents(100, 0) == ()
    assert publications.publication(scenario.publication.id) == scenario.publication


def test_agent_down_refuses_unknown_downstream_reference_atomically(
    agent_database: str, assembled_agent: AssemblyIntegrityScenario
) -> None:
    scenario = assembled_agent
    repository = PostgresAgentRepository(agent_database)
    original_events = repository.events(scenario.draft.id)
    original_history = repository.history(scenario.draft.id)
    with psycopg.connect(agent_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.agent_rollback_probe "
            "(version_id uuid REFERENCES platform_agent.versions(id))"
        )
        connection.execute(
            "INSERT INTO platform_business.agent_rollback_probe (version_id) VALUES (%s)",
            (scenario.frozen.id,),
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            AgentMigrationRunner(agent_database).down()
        assert AgentMigrationRunner(agent_database).is_applied()
        assert repository.get(scenario.draft.id) == scenario.draft
        assert repository.history(scenario.draft.id) == original_history
        assert repository.version(scenario.draft.id, scenario.frozen.id) == scenario.frozen
        assert repository.events(scenario.draft.id) == original_events
    finally:
        with psycopg.connect(agent_database) as connection:
            connection.execute("DROP TABLE platform_business.agent_rollback_probe")


@pytest.mark.parametrize("operation", ["create", "update", "freeze"])
def test_agent_mutation_and_history_rollback_when_outbox_rejects(
    agent_database: str, assembled_agent: AssemblyIntegrityScenario, operation: str
) -> None:
    scenario = assembled_agent
    service, draft, subject = scenario.service, scenario.draft, scenario.source.subject
    repository = PostgresAgentRepository(agent_database)
    original_agents = repository.list_agents(100, 0)
    original_history = repository.history(draft.id)
    original_events = repository.events(draft.id)
    changed = draft.configuration.model_copy(update={"description": "Must commit atomically."})
    with psycopg.connect(agent_database) as connection:
        connection.execute(
            "ALTER TABLE platform_agent.outbox ADD CONSTRAINT fixture_reject_agent_event "
            "CHECK (false) NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            if operation == "create":
                service.create(changed, subject=subject, trace_id=uuid4())
            elif operation == "update":
                service.update(draft.id, draft.revision, changed, subject=subject, trace_id=uuid4())
            else:
                service.freeze(draft.id, draft.revision, subject=subject, trace_id=uuid4())
        assert repository.list_agents(100, 0) == original_agents
        assert repository.get(draft.id) == draft
        assert repository.history(draft.id) == original_history
        assert repository.versions(draft.id) == (scenario.frozen,)
        assert repository.events(draft.id) == original_events
        assert (
            scenario.source.services.publications.repository.publication(scenario.publication.id)
            == scenario.publication
        )
    finally:
        with psycopg.connect(agent_database) as connection:
            connection.execute(
                "ALTER TABLE platform_agent.outbox DROP CONSTRAINT fixture_reject_agent_event"
            )
    if operation == "create":
        created = service.create(changed, subject=subject, trace_id=uuid4())
        assert repository.get(created.id) == created
        assert len(repository.history(created.id)) == len(repository.events(created.id)) == 1
    elif operation == "update":
        updated = service.update(
            draft.id, draft.revision, changed, subject=subject, trace_id=uuid4()
        )
        assert repository.get(draft.id) == updated and updated.revision == draft.revision + 1
        assert len(repository.history(draft.id)) == len(original_history) + 1
        assert len(repository.events(draft.id)) == len(original_events) + 1
    else:
        frozen = service.freeze(draft.id, draft.revision, subject=subject, trace_id=uuid4())
        assert repository.version(draft.id, frozen.id) == frozen
        assert repository.versions(draft.id) == (scenario.frozen, frozen)
        assert len(repository.events(draft.id)) == len(original_events) + 1


@pytest.mark.parametrize(
    "tamper",
    ["revision", "configuration", "publication", "candidate", "digest", "business_version", "hash"],
)
def test_repository_refuses_forged_agent_version_associations_and_preserves_history(
    agent_database: str, assembled_agent: AssemblyIntegrityScenario, tamper: str
) -> None:
    scenario = assembled_agent
    draft = scenario.draft
    repository = PostgresAgentRepository(agent_database)
    original_events = repository.events(draft.id)
    original_history = repository.history(draft.id)
    proposed = scenario.frozen.model_copy(
        update={
            "id": uuid4(),
            "revision": draft.revision,
            "configuration": draft.configuration,
            "trace_id": uuid4(),
            "frozen_at": datetime.now(UTC),
        }
    )
    if tamper == "revision":
        proposed = proposed.model_copy(update={"revision": draft.revision + 1})
    elif tamper == "configuration":
        proposed = proposed.model_copy(
            update={
                "configuration": draft.configuration.model_copy(
                    update={"instruction": "Never accepted into this revision."}
                ),
            }
        )
    elif tamper in ("publication", "candidate", "digest", "business_version"):
        key = {
            "publication": "publication_id",
            "candidate": "candidate_id",
            "digest": "digest",
            "business_version": "business_version_id",
        }[tamper]
        proposed = proposed.model_copy(
            update={
                "capabilities": (
                    proposed.capabilities[0].model_copy(
                        update={key: "0" * 64 if tamper == "digest" else uuid4()}
                    ),
                ),
            }
        )
    # A valid recalculated hash cannot legitimize a foreign source association.
    proposed = proposed.model_copy(
        update={
            "integrity_hash": "0" * 64
            if tamper == "hash"
            else snapshot_hash(proposed.model_dump(mode="json")),
        }
    )
    if tamper == "hash":
        with pytest.raises(AgentError, match="agent_version_integrity_conflict"):
            repository.store_version(proposed)
    else:
        with pytest.raises(psycopg.IntegrityError):
            repository.store_version(proposed)
    with pytest.raises(AgentError, match="agent_version_not_found"):
        repository.version(draft.id, proposed.id)
    assert repository.get(draft.id) == draft
    assert repository.history(draft.id) == original_history
    assert repository.versions(draft.id) == (scenario.frozen,)
    assert repository.events(draft.id) == original_events
    assert (
        scenario.source.services.publications.repository.publication(scenario.publication.id)
        == scenario.publication
    )
