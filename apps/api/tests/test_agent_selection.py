from dataclasses import replace
from uuid import uuid4

import pytest
from publication_fixtures import publication_scenario
from runtime_fixtures import freeze_human_workflow
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.publication import CapabilityMapping
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint, ResourceReference
from agent_platform_api.business.proposals import Interview, SetCapabilities
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_individual_capabilities_across_businesses_are_selected_without_implicit_expansion(
    agent_database: str,
) -> None:
    scenario = publication_scenario(agent_database)
    service = assembly_service(agent_database, scenario)
    grant_agent_authoring(agent_database, scenario)
    modeling = scenario.services.publications.modeling
    other, _ = freeze_human_workflow(agent_database, scenario.subject.id, scenario.subject.id)
    publications = []
    versions = []
    for business_id, count in ((scenario.version.business_id, 3), (other.business_id, 1)):
        draft = modeling.get(business_id)
        if draft.blueprint.schema_version != "4":
            draft = modeling.save(
                draft.id,
                draft.revision,
                Blueprint.model_validate(
                    {
                        **draft.blueprint.model_dump(mode="json"),
                        "schema_version": "4",
                    }
                ),
                actor_id=scenario.subject.id,
                trace_id=uuid4(),
            )
        caps = tuple(
            scenario.candidate.declaration.model_copy(
                update={"id": uuid4(), "name": f"Query {index}"}
            )
            for index in range(count)
        )
        proposal = modeling.propose(
            draft.id,
            draft.revision,
            Interview(
                statement="Select separate public queries",
                operations=(SetCapabilities(value=caps),),
            ),
            actor_id=scenario.subject.id,
            trace_id=uuid4(),
        )
        draft = modeling.confirm(
            draft.id, proposal.id, draft.revision, actor_id=scenario.subject.id, trace_id=uuid4()
        )
        version = modeling.freeze(
            draft.id, draft.revision, actor_id=scenario.subject.id, trace_id=uuid4()
        )
        versions.append(version)
        snapshot = scenario.access.policy_snapshot()
        policies = tuple(p for p in snapshot.policies if p.role_id == scenario.role_id)
        original = next(p for p in policies if p.resource_type == "business_capability")
        scenario.access.replace_role_policies(
            original.domain,
            scenario.role_id,
            (
                *(replace(policy, id=uuid4()) for policy in policies),
                replace(
                    original,
                    id=uuid4(),
                    business_id=version.business_id,
                    business_version_id=version.id,
                ),
            ),
            expected_version=snapshot.version,
            actor_id=scenario.subject.id,
        )
        for cap in caps:
            candidate = scenario.services.publications.prepare(
                CapabilityMapping(
                    business_id=version.business_id,
                    business_version_id=version.id,
                    capability_id=cap.id,
                    operation="instances",
                ),
                subject=scenario.subject,
                trace_id=uuid4(),
            )
            scenario.services.testing.query(
                candidate.id, subject=scenario.subject, trace_id=uuid4()
            )
            publications.append(
                scenario.services.publications.publish(
                    candidate.id, subject=scenario.subject, trace_id=uuid4()
                )
            )
    selected = (publications[0].id, publications[2].id, publications[3].id)
    config = AgentConfiguration(
        name="Cross-business helper",
        model_policy=ResourceReference(resource_id=uuid4(), version="1"),
        publication_ids=selected,
    )
    agent_draft = service.create(config, subject=scenario.subject, trace_id=uuid4())
    frozen = service.freeze(agent_draft.id, 1, subject=scenario.subject, trace_id=uuid4())
    assert tuple(c.publication_id for c in frozen.capabilities) == selected
    assert {c.business_id for c in frozen.capabilities} == {v.business_id for v in versions}
    assert publications[1].id not in {c.publication_id for c in frozen.capabilities}
    assert all(modeling.version(v.business_id, v.id) == v for v in versions)
    scenario.services.publications.disable(selected[0], subject=scenario.subject, trace_id=uuid4())
    with pytest.raises(ValueError, match="publication_disabled"):
        service.freeze(agent_draft.id, 1, subject=scenario.subject, trace_id=uuid4())
    assert (
        service.version(agent_draft.id, frozen.id, subject=scenario.subject, trace_id=uuid4())
        == frozen
    )


def test_disabled_human_and_service_cannot_author_or_read_agent(agent_database: str) -> None:
    scenario = publication_scenario(agent_database)
    service = assembly_service(agent_database, scenario)
    grant_agent_authoring(agent_database, scenario)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(agent_database))
    builder = next(role for role in roles.list_roles() if role.code == "agent-builder")
    roles.assign_user(builder.id, scenario.other.id)
    config = AgentConfiguration(name="Retained history")
    draft = service.create(config, subject=scenario.other, trace_id=uuid4())
    subjects = [Subject(scenario.other.id, SubjectKind.SERVICE)]
    identities = IdentityService(PostgresIdentityRepository(agent_database))
    identities.set_platform_user_status(scenario.other.id, LifecycleStatus.DISABLED)
    subjects.append(scenario.other)
    for subject in subjects:
        with pytest.raises(AccessDeniedError):
            service.create(config, subject=subject, trace_id=uuid4())
        with pytest.raises(AccessDeniedError):
            service.get(draft.id, subject=subject, trace_id=uuid4())
        with pytest.raises(AccessDeniedError):
            service.list_agents(subject=subject, trace_id=uuid4())
        with pytest.raises(AccessDeniedError):
            service.update(draft.id, 1, config, subject=subject, trace_id=uuid4())
    assert service.repository.get(draft.id) == draft
