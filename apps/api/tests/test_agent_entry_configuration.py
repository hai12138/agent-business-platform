from collections.abc import Iterator
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import AssemblyIntegrityScenario
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.entry import AgentEntryService, AgentRuntimeAdministration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.agent_entry_migrations import AgentEntryMigrationRunner
from agent_platform_api.persistence.agent_entry_repository import PostgresAgentEntryRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def entry_database(agent_database: str) -> Iterator[str]:
    runner = AgentEntryMigrationRunner(agent_database)
    runner.up()
    try:
        yield agent_database
    finally:
        runner.down()


def test_agent_runtime_policy_is_separate_and_configuration_never_enables_entry(
    entry_database: str,
    assembled_agent: AssemblyIntegrityScenario,
) -> None:
    scenario = assembled_agent
    authority = scenario.service.authority
    store = PostgresAgentEntryRepository(entry_database)
    administration = AgentRuntimeAdministration(
        store,
        scenario.service.repository,
        authority,
        PostgresBusinessRoleRepository(entry_database),
    )
    entry = AgentEntryService(administration)
    owner = scenario.source.subject
    policy = AgentEntryPolicy(
        access=HumanEntrySelector(user_ids=(owner.id,)),
        test_audience_user_ids=(owner.id,),
        channels=("web",),
    )
    with pytest.raises(AccessDeniedError):
        administration.configure(
            scenario.draft.id, scenario.frozen.id, 0, policy, subject=owner, trace_id=uuid4()
        )
    roles = PlatformRoleService(PostgresPlatformRoleRepository(entry_database))
    manager = roles.create_role(code="runtime-manager", name="Explicit TEST runtime manager")
    roles.assign_user(manager.id, owner.id)
    access = scenario.source.access
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        manager.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                manager.id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("read", "test", "deploy", "disable")
        ),
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    configured = administration.configure(
        scenario.draft.id, scenario.frozen.id, 0, policy, subject=owner, trace_id=uuid4()
    )
    assert configured.agent_version_id == scenario.frozen.id
    assert configured.agent_hash == scenario.frozen.integrity_hash
    assert configured.revision == 1 and configured.policy == policy
    assert (
        scenario.service.repository.version(scenario.draft.id, scenario.frozen.id)
        == scenario.frozen
    )
    with pytest.raises(AccessDeniedError):
        entry.require_entry(configured.id, "web", subject=owner, trace_id=uuid4())
    admitted = entry.require_test_entry(configured.id, "web", subject=owner, trace_id=uuid4())
    assert (
        admitted.configuration == configured
        and admitted.subject == owner
        and admitted.mode == "candidate_test"
    )
    with pytest.raises(AccessDeniedError):
        entry.require_test_entry(configured.id, "h5", subject=owner, trace_id=uuid4())
    narrowed = policy.model_copy(update={"test_audience_user_ids": (scenario.source.other.id,)})
    revised = administration.configure(
        scenario.draft.id, scenario.frozen.id, 1, narrowed, subject=owner, trace_id=uuid4()
    )
    assert revised.id == configured.id and revised.revision == 2
    assert administration.repository.history(configured.id) == (configured, revised)
    with pytest.raises(AccessDeniedError):
        entry.require_test_entry(configured.id, "web", subject=owner, trace_id=uuid4())
    with pytest.raises(ValueError, match="agent_runtime_revision_conflict"):
        administration.configure(
            scenario.draft.id, scenario.frozen.id, 1, policy, subject=owner, trace_id=uuid4()
        )
