"""Explicit fresh isolated ARM test DB. Retain evidence; never clean another database."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from pydantic import SecretStr
from test_default_admin import ISSUER, Keycloak
from tools.isolated_test_database import OwnedTestDatabase, isolated_test_database, owned_mode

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
    DSN is None and not owned_mode(), reason="explicit fresh isolated model-menu DB required"
)


@pytest.fixture
def menu_database() -> Iterator[OwnedTestDatabase | None]:
    with isolated_test_database("model_menu_v1_test_" + uuid4().hex, DSN) as target:
        yield target


def test_durable_setup_privilege_guards_and_last_admin_concurrency(
    menu_database: OwnedTestDatabase | None,
):
    dsn = menu_database.dsn if menu_database is not None else DSN
    assert dsn
    target = conninfo_to_dict(dsn)
    if menu_database is not None:
        menu_database.validate(dsn)
    else:
        assert dsn
        target = conninfo_to_dict(dsn)
        assert (target["host"], target["port"], target["user"]) == (
            "127.0.0.1",
            "55434",
            "local_platform",
        )
    database_name = target["dbname"]
    assert isinstance(database_name, str)
    assert database_name.startswith("model_menu_v1_test_")
    with psycopg.connect(dsn) as c:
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
        runner(dsn).up()
    repository, keycloak = InstallationAdminRepository(dsn), Keycloak()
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
    identities = IdentityService(PostgresIdentityRepository(dsn))
    other = identities.create_platform_user()
    identities.bind_identity(platform_user_id=other.id, issuer=ISSUER, subject="other")
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    old_role = next(r for r in roles.list_roles() if r.code == "platform_access_administrator")
    admin_role = next(r for r in roles.list_roles() if r.code == "installation_super_admin")
    roles.assign_user(old_role.id, other.id)
    access = PostgresAccessRepository(dsn)
    directory = PostgresPrincipalDirectory(dsn)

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
        with platform_connection(dsn):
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
            with psycopg.connect(dsn) as c:
                c.execute(query)
