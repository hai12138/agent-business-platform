"""Explicit fresh isolated ARM test DB. Retain evidence; never clean another database."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from pydantic import SecretStr
from test_default_admin import ISSUER, Keycloak

from agent_platform_api.authentication import AuthenticatedExternalIdentity
from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.default_admin import DefaultAdminInitializer
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError, LastAdministratorError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.installation_admin import InstallationAdminRepository
from agent_platform_api.persistence.installation_admin_migrations import (
    InstallationAdminMigrationRunner,
)
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService

DSN = os.environ.get("MODEL_MENU_TEST_DSN")
pytestmark = pytest.mark.skipif(
    DSN is None, reason="explicit fresh isolated model-menu DB required"
)


def test_durable_setup_privilege_guards_and_last_admin_concurrency():
    assert DSN
    target = conninfo_to_dict(DSN)
    assert (target["host"], target["port"], target["user"]) == (
        "127.0.0.1",
        "55434",
        "local_platform",
    )
    assert target["dbname"].startswith("model_menu_v1_test_")
    with psycopg.connect(DSN) as c:
        assert c.execute(
            "SELECT count(*) FROM information_schema.schemata WHERE schema_name LIKE 'platform_%'"
        ).fetchone() == (0,)
    for runner in (
        MigrationRunner,
        OrganizationMigrationRunner,
        RoleMigrationRunner,
        AccessMigrationRunner,
        InstallationAdminMigrationRunner,
    ):
        runner(DSN).up()
    repository, keycloak = InstallationAdminRepository(DSN), Keycloak()
    init = DefaultAdminInitializer(repository, keycloak)
    state = init.initialize(
        issuer=ISSUER,
        realm="deployment",
        environment="TEST",
        password=lambda: SecretStr("synthetic-password-only"),
    )
    assert state.stage == "complete" and state.platform_user_id
    assert (
        init.initialize(
            issuer=ISSUER,
            realm="deployment",
            environment="TEST",
            password=lambda: pytest.fail("no repeated password"),
        )
        == state
    )
    identities = IdentityService(PostgresIdentityRepository(DSN))
    other = identities.create_platform_user()
    identities.bind_identity(platform_user_id=other.id, issuer=ISSUER, subject="other")
    roles = PlatformRoleService(PostgresPlatformRoleRepository(DSN))
    old_role = next(r for r in roles.list_roles() if r.code == "platform_access_administrator")
    admin_role = next(r for r in roles.list_roles() if r.code == "installation_super_admin")
    roles.assign_user(old_role.id, other.id)
    access = PostgresAccessRepository(DSN)
    directory = PostgresPrincipalDirectory(DSN)

    class Verifier:
        def verify(self, token):
            return AuthenticatedExternalIdentity(
                ISSUER, state.external_subject if token == "admin" else "other"
            )

    app = AccessApplication(
        access,
        directory,
        Verifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
        environment="TEST",
    )
    # Ordinary bounded admin still reads, but cannot take over the privileged role or Human.
    assert app.execute("other", Operation("read", "platform_role", admin_role.id), lambda: True)
    for operation in (
        Operation("assign", "platform_role_assignment", admin_role.id),
        Operation(
            "update", "permission_policy", admin_role.id, role_domain=PermissionDomain.PLATFORM
        ),
        Operation("update", "platform_user", state.platform_user_id),
        Operation(
            "create",
            "identity_binding",
            target_resource_type="platform_user",
            target_resource_id=state.platform_user_id,
        ),
    ):
        with pytest.raises(AccessDeniedError):
            app.execute("other", operation, lambda: pytest.fail("privilege escalation"))
    new_role = roles.create_role(code="ordinary", name="Ordinary")
    policy = PermissionPolicy(
        uuid4(),
        new_role.id,
        PermissionDomain.PLATFORM,
        "access",
        "installation_admin",
        DecisionEffect.ALLOW,
        environment="TEST",
    )
    with pytest.raises(AccessDeniedError):
        app.execute(
            "other",
            Operation("update", "permission_policy", new_role.id),
            lambda: app.replace_role_policies(
                PermissionDomain.PLATFORM, new_role.id, (policy,), access.policy_snapshot().version
            ),
        )
    assert not any(p.role_id == new_role.id for p in access.policy_snapshot().policies)
    assert app.execute("admin", Operation("create", "model_registry"), lambda: True)
    # Add a second synthetic superadmin, then race disabling both. The DB latch leaves one.
    roles.assign_user(admin_role.id, other.id)

    def disable(user):
        try:
            identities.set_platform_user_status(user, LifecycleStatus.DISABLED)
            return "disabled"
        except LastAdministratorError:
            return "retained"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(disable, (state.platform_user_id, other.id))) == [
            "disabled",
            "retained",
        ]
    enabled = [
        u
        for u in (state.platform_user_id, other.id)
        if directory.principal(Subject(u, SubjectKind.HUMAN)).enabled
    ]
    assert len(enabled) == 1
    snapshot = access.policy_snapshot()
    with pytest.raises(LastAdministratorError):
        with platform_connection(DSN):
            access.replace_role_policies(
                PermissionDomain.PLATFORM,
                admin_role.id,
                (),
                expected_version=snapshot.version,
                actor_id=enabled[0],
            )
    assert access.policy_snapshot() == snapshot
    # Durable setup cannot be reopened or activation erased, even with direct SQL.
    for query in (
        "UPDATE platform_access.default_admin_setup SET stage='reserved'",
        "DELETE FROM platform_access.installation_admin_activation",
    ):
        with pytest.raises(psycopg.DatabaseError):
            with psycopg.connect(DSN) as c:
                c.execute(query)
