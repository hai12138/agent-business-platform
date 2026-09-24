from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.agent.authorization import AgentAuthorization
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_s5_does_not_expand_bootstrap_and_rechecks_current_grants(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    owner = identities.create_platform_user()
    identities.register_identity_provider(name="S5 fixture", issuer="https://s5.example.test")
    identities.bind_identity(
        platform_user_id=owner.id, issuer="https://s5.example.test", subject="owner"
    )
    access = PostgresAccessRepository(database)
    access.bootstrap(owner.id, trusted_issuer="https://s5.example.test")
    authority = AgentAuthorization(
        access,
        PostgresPrincipalDirectory(database),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    human = Subject(owner.id, SubjectKind.HUMAN)
    target, trace = uuid4(), uuid4()
    with pytest.raises(AccessDeniedError):
        authority.require_platform(human, "business_publication", "publish", target, trace)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(database))
    role = roles.create_role(code="s5-author", name="Explicit TEST publisher")
    roles.assign_user(role.id, owner.id)
    grant = PermissionPolicy(
        uuid4(),
        role.id,
        PermissionDomain.PLATFORM,
        "publish",
        "business_publication",
        DecisionEffect.ALLOW,
        DataScope.EXPLICIT_RESOURCES,
        "TEST",
        (target,),
    )
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        (grant,),
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    assert authority.require_platform(
        human, "business_publication", "publish", target, trace
    ).allowed
    with pytest.raises(AccessDeniedError):
        authority.require_platform(human, "business_publication", "publish", uuid4(), trace)
    with pytest.raises(AccessDeniedError):
        authority.require_platform(
            Subject(owner.id, SubjectKind.SERVICE), "business_publication", "publish", target, trace
        )
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        (),
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    with pytest.raises(AccessDeniedError):
        authority.require_platform(human, "business_publication", "publish", target, trace)
