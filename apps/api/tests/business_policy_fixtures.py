"""Owned full-schema PG with real current authorization; only external IdP is synthetic."""
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from test_business_policy_migrations import synthetic_policy
from test_business_policy_repository import record
from test_business_policy_schema import BUSINESS, ROLE, USER
from tools.analyst_owned_postgres import owned_postgres
from tools.local_acceptance.migrate import migration_plan

from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.policy_application import BusinessPolicyApplication
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService

ISSUER = "https://policy.example.test"


class Verifier:
    def verify(self, token):
        if token not in ("admin", "writer", "other"):
            raise AuthenticationError()
        return AuthenticatedExternalIdentity(ISSUER, token)


def replace_grants(f, policies):
    f.store.replace_role_policies(PermissionDomain.PLATFORM, f.role.id,
        tuple(replace(p, id=uuid4()) for p in policies),
        expected_version=f.store.policy_snapshot().version, actor_id=f.admin.id)


@pytest.fixture
def secured_policy(request):
    with owned_postgres() as pg:
        record(request, pg)
        with psycopg.connect(pg.dsn) as c:
            for _, statement in migration_plan():
                c.execute(statement)
            synthetic_policy(c)
        identities = IdentityService(PostgresIdentityRepository(pg.dsn))
        admin, other = identities.create_platform_user(), identities.create_platform_user()
        identities.register_identity_provider(name="（虚构）策略测试", issuer=ISSUER)
        bindings = {name: identities.bind_identity(
                        platform_user_id=uid, issuer=ISSUER, subject=name)
                    for name, uid in (("admin", admin.id), ("writer", USER), ("other", other.id))}
        store = PostgresAccessRepository(pg.dsn)
        store.bootstrap(admin.id, "TEST", trusted_issuer=ISSUER)
        roles = PlatformRoleService(PostgresPlatformRoleRepository(pg.dsn))
        role = roles.create_role(code="policy-fixture", name="（虚构）管理角色")
        assignment = roles.assign_user(role.id, USER)
        roles.assign_user(role.id, other.id)
        grants = tuple(PermissionPolicy(uuid4(), role.id, PermissionDomain.PLATFORM, action, kind,
            DecisionEffect.ALLOW, DataScope.EXPLICIT_RESOURCES, "TEST", (target,))
            for kind, actions, target in (
                ("business_policy_management",
                 ("read", "create", "update", "enable", "disable"), BUSINESS),
                ("business_definition", ("read", "update"), BUSINESS),
                ("business_role", ("read",), ROLE)) for action in actions)
        f = SimpleNamespace(pg=pg, store=store, identities=identities, roles=roles, role=role,
                            admin=admin, other=other, grants=grants, bindings=bindings,
                            assignment=assignment)
        replace_grants(f, grants)
        f.access = AccessApplication(store, PostgresPrincipalDirectory(pg.dsn), Verifier(),
                                     AuthorizationService(CasbinAuthorizationEngine()), "TEST")
        f.service = BusinessPolicyApplication(pg.dsn, f.access)
        yield f
