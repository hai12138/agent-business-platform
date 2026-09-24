"""Public S2/S1 checks retaining the unimplemented permission-reference gate."""

from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import validate_policy
from agent_platform_api.business.domain import Blueprint, CapabilityDeclaration, ResourceReference
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_unresolved_capability_permission_cannot_create_a_frozen_snapshot(
    modeling_database: str,
) -> None:
    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    blueprint = structurally_ready_blueprint()
    declaration = CapabilityDeclaration(
        id=uuid4(),
        version="1",
        name="Read current work",
        kind="Query",
        semantics="Read currently authorized work",
        side_effects="None",
        authorization=ResourceReference(resource_id=uuid4(), version="1"),
        intent="sync",
    )
    blueprint = Blueprint.model_validate({**blueprint.model_dump(), "capabilities": (declaration,)})
    service = ModelingService(
        PostgresBusinessRepository(modeling_database),
        catalog=PostgresModelingResourceCatalog(modeling_database),
    )
    business = service.create(blueprint, actor_id=actor.id, trace_id=uuid4())
    readiness = service.readiness(business.id)
    assert not readiness.test_ready
    assert any(
        f.key == f"capabilities/{declaration.id}/permission" and f.state == "MissingDependency"
        for f in readiness.facts
    )
    with pytest.raises(ModelingError, match="test_ready_required"):
        service.freeze(business.id, business.revision, actor_id=actor.id, trace_id=uuid4())
    assert service.versions(business.id) == ()


def test_execution_grant_cannot_omit_exact_business_version() -> None:
    grant = PermissionPolicy(
        uuid4(),
        uuid4(),
        PermissionDomain.BUSINESS,
        "query",
        "business_capability",
        DecisionEffect.ALLOW,
        environment="TEST",
        business_id=uuid4(),
    )
    with pytest.raises(ValueError, match="business policy requires exact business and version"):
        validate_policy(grant)
