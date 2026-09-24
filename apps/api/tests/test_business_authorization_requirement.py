from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.proposals import Interview
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.role.service import BusinessRoleService


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_confirmed_requirement_freezes_without_creating_execution_grants(
    modeling_database: str,
) -> None:
    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    roles = BusinessRoleService(PostgresBusinessRoleRepository(modeling_database))
    role = roles.create_role(code="reader", name="Existing reader")
    catalog = PostgresModelingResourceCatalog(modeling_database)
    service = ModelingService(PostgresBusinessRepository(modeling_database), catalog=catalog)
    blueprint = Blueprint.model_validate(
        {
            **structurally_ready_blueprint().model_dump(),
            "schema_version": "4",
            "runtime_definition": {},
        }
    )
    business = service.create(blueprint, actor_id=actor.id, trace_id=uuid4())
    before = PostgresAccessRepository(modeling_database).policy_snapshot()
    capability_id = uuid4()
    interview = Interview.model_validate(
        {
            "statement": "Require this existing role; do not grant execution",
            "operations": [
                {
                    "kind": "set_capabilities",
                    "value": [
                        {
                            "id": str(capability_id),
                            "version": "1",
                            "name": "Read work",
                            "kind": "Query",
                            "semantics": "Read authorized work",
                            "side_effects": "None",
                            "intent": "sync",
                            "authorization_requirement": {
                                "resource_type": "business_capability",
                                "action": "query",
                                "scope": "all",
                                "any_of_roles": [
                                    {
                                        "resource_id": str(role.id),
                                        "version": role.updated_at.isoformat(),
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        }
    )
    proposal = service.propose(business.id, 1, interview, actor_id=actor.id, trace_id=uuid4())
    assert not service.get(business.id).blueprint.capabilities
    assert [item.section for item in proposal.diff] == ["capabilities"]
    confirmed = service.confirm(business.id, proposal.id, 1, actor_id=actor.id, trace_id=uuid4())
    assert service.readiness(business.id).test_ready
    frozen = service.freeze(business.id, confirmed.revision, actor_id=actor.id, trace_id=uuid4())
    assert frozen.status == "Frozen"
    assert frozen.readiness.evidence_origin == "authoritative"
    assert frozen.blueprint.capabilities[0].id == capability_id
    assert any(d.resource_id == role.id and d.kind == "business_role" for d in frozen.dependencies)
    assert service.version(business.id, frozen.id) == frozen
    assert PostgresAccessRepository(modeling_database).policy_snapshot() == before
    assert roles.list_roles() == (role,)
    roles.set_role_status(role.id, RoleStatus.DISABLED)
    assert not service.readiness(business.id).test_ready
    with pytest.raises(ModelingError, match="test_ready_required"):
        service.freeze(business.id, confirmed.revision, actor_id=actor.id, trace_id=uuid4())
    assert service.version(business.id, frozen.id) == frozen


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_requirement_cannot_bypass_human_proposal_confirmation(modeling_database: str) -> None:
    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    payload = {
        **structurally_ready_blueprint().model_dump(),
        "schema_version": "4",
        "runtime_definition": {},
    }
    business = service.create(
        Blueprint.model_validate(payload), actor_id=actor.id, trace_id=uuid4()
    )
    payload["capabilities"] = [
        {
            "id": str(uuid4()),
            "version": "1",
            "name": "Read work",
            "kind": "Query",
            "semantics": "Read authorized work",
            "side_effects": "None",
            "intent": "sync",
            "authorization_requirement": {
                "resource_type": "business_capability",
                "action": "query",
                "scope": "all",
                "any_of_roles": [{"resource_id": str(uuid4()), "version": "missing"}],
            },
        }
    ]
    changed = Blueprint.model_validate(payload)
    with pytest.raises(ModelingError, match="authorization_requirement_needs_confirmation"):
        service.create(changed, actor_id=actor.id, trace_id=uuid4())
    with pytest.raises(ModelingError, match="authorization_requirement_needs_confirmation"):
        service.save(business.id, 1, changed, actor_id=actor.id, trace_id=uuid4())
    assert service.get(business.id) == business
    assert len(service.history(business.id)) == 1


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
@pytest.mark.parametrize("invalid", ["missing", "stale", "disabled", "platform_role"])
def test_confirmation_requires_real_enabled_exact_business_roles(
    modeling_database: str,
    invalid: str,
) -> None:
    from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
    from agent_platform_api.role.service import PlatformRoleService

    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    roles = BusinessRoleService(PostgresBusinessRoleRepository(modeling_database))
    role = roles.create_role(code="reader", name="Reader")
    role_id, version = role.id, role.updated_at.isoformat()
    if invalid == "missing":
        role_id = uuid4()
    elif invalid == "stale":
        version = "missing-version"
    elif invalid == "disabled":
        roles.set_role_status(role.id, RoleStatus.DISABLED)
    else:
        platform = PlatformRoleService(PostgresPlatformRoleRepository(modeling_database))
        foreign = platform.create_role(code="reader", name="Platform reader")
        role_id, version = foreign.id, foreign.updated_at.isoformat()
    service = ModelingService(
        PostgresBusinessRepository(modeling_database),
        catalog=PostgresModelingResourceCatalog(modeling_database),
    )
    business = service.create(
        Blueprint.model_validate(
            {
                **structurally_ready_blueprint().model_dump(),
                "schema_version": "4",
                "runtime_definition": {},
            }
        ),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    interview = Interview.model_validate(
        {
            "statement": "Suggest a role reference that is not currently valid",
            "operations": [
                {
                    "kind": "set_capabilities",
                    "value": [
                        {
                            "id": str(uuid4()),
                            "version": "1",
                            "name": "Read",
                            "kind": "Query",
                            "semantics": "Read",
                            "side_effects": "None",
                            "intent": "sync",
                            "authorization_requirement": {
                                "resource_type": "business_capability",
                                "action": "query",
                                "scope": "all",
                                "any_of_roles": [{"resource_id": str(role_id), "version": version}],
                            },
                        }
                    ],
                }
            ],
        }
    )
    proposal = service.propose(business.id, 1, interview, actor_id=actor.id, trace_id=uuid4())
    with pytest.raises(ModelingError, match="authorization_role_missing_dependency"):
        service.confirm(business.id, proposal.id, 1, actor_id=actor.id, trace_id=uuid4())
    assert service.get(business.id) == business
    assert service.get_proposal(business.id, proposal.id).status == "pending"
