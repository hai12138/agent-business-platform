from collections.abc import Iterator
from uuid import uuid4

import pytest
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.assembly import AgentAssemblyService
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.persistence.agent_migrations import AgentMigrationRunner
from agent_platform_api.persistence.agent_repository import PostgresAgentRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def agent_database(publication_database: str) -> Iterator[str]:
    runner = AgentMigrationRunner(publication_database)
    runner.up()
    try:
        yield publication_database
    finally:
        runner.down()


def assembly_service(dsn: str, scenario: PublicationScenario) -> AgentAssemblyService:
    return AgentAssemblyService(PostgresAgentRepository(dsn), scenario.services.publications)


def grant_agent_authoring(dsn: str, scenario: PublicationScenario) -> None:
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    role = roles.create_role(code="agent-builder", name="Explicit Agent builder")
    roles.assign_user(role.id, scenario.subject.id)
    scenario.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                action,
                "agent_definition",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("create", "read", "update", "freeze")
        ),
        expected_version=scenario.access.policy_snapshot().version,
        actor_id=scenario.subject.id,
    )


def test_exact_publication_assembly_retains_immutable_versions_and_draft_history(
    agent_database: str,
) -> None:
    scenario = publication_scenario(agent_database)
    service = assembly_service(agent_database, scenario)
    config = AgentConfiguration(
        name="Governed helper",
        instruction="Help with the selected capability.",
        model_policy=ResourceReference(resource_id=uuid4(), version="test-model-policy/1"),
        publication_ids=(scenario.candidate.id,),
    )
    # Bootstrap alone cannot create an Agent; a candidate/Frozen version is not a publication.
    with pytest.raises(AccessDeniedError):
        service.create(config, subject=scenario.subject, trace_id=uuid4())
    grant_agent_authoring(agent_database, scenario)
    draft = service.create(config, subject=scenario.subject, trace_id=uuid4())
    with pytest.raises(ValueError, match="publication_not_found"):
        service.freeze(draft.id, draft.revision, subject=scenario.subject, trace_id=uuid4())
    scenario.services.testing.query(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    published = scenario.services.publications.publish(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    config = config.model_copy(update={"publication_ids": (published.id,)})
    draft = service.update(
        draft.id, draft.revision, config, subject=scenario.subject, trace_id=uuid4()
    )
    frozen = service.freeze(draft.id, draft.revision, subject=scenario.subject, trace_id=uuid4())
    assert frozen.agent_id == draft.id and frozen.revision == 2
    assert frozen.configuration == config
    assert len(frozen.capabilities) == 1
    assert frozen.capabilities[0].publication_id == published.id
    assert frozen.capabilities[0].candidate_id == scenario.candidate.id
    assert frozen.capabilities[0].digest == scenario.candidate.digest
    assert frozen.capabilities[0].business_id == scenario.version.business_id
    assert frozen.capabilities[0].business_version_id == scenario.version.id
    assert frozen.capabilities[0].business_hash == scenario.version.integrity_hash
    assert service.freeze(draft.id, 2, subject=scenario.subject, trace_id=uuid4()) == frozen
    changed = config.model_copy(update={"instruction": "A later instruction."})
    draft = service.update(draft.id, 2, changed, subject=scenario.subject, trace_id=uuid4())
    assert draft.revision == 3
    restored = assembly_service(agent_database, scenario)
    assert (
        restored.version(draft.id, frozen.id, subject=scenario.subject, trace_id=uuid4()) == frozen
    )
    history = restored.history(draft.id, subject=scenario.subject, trace_id=uuid4())
    assert tuple(item.revision for item in history) == (1, 2, 3)
    assert history[1].configuration == config and history[2].configuration == changed
    with pytest.raises(ValueError, match="agent_revision_conflict"):
        restored.update(draft.id, 2, config, subject=scenario.subject, trace_id=uuid4())
    assert restored.repository.get(draft.id) == draft
