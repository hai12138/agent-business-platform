from __future__ import annotations

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event
from typing import cast
from urllib.parse import urlparse
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from test_security_directory_http import composed_app, request
from test_security_directory_service import ISSUER, Verifier

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.domain import BindingStatus, IdentityProvider, LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.domain import OrganizationStatus
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.persistence.security_directory_repository import (
    PostgresSecurityDirectoryRepository,
)
from agent_platform_api.role.service import PlatformRoleService
from agent_platform_api.security_directory.service import SecurityDirectory, Window

DSN = os.environ.get("SECURITY_DIRECTORY_TEST_DATABASE_URL")


def validated_directory_test_dsn(dsn: str) -> str:
    """Only the task's separate synthetic DB; reject ambient libpq redirection."""
    failure = "security directory tests require their dedicated disposable database"
    try:
        target = urlparse(dsn)
        if (
            target.scheme not in ("postgres", "postgresql")
            or target.query
            or target.fragment
            or target.password is not None
            or (target.hostname, target.port, target.path, target.username)
            != (
                "127.0.0.1",
                55438,
                "/security_directory_test",
                "security_directory_test",
            )
            or any(name.upper().startswith("PG") and value for name, value in os.environ.items())
        ):
            raise ValueError(failure)
        values = conninfo_to_dict(dsn)
        if values != {
            "host": "127.0.0.1",
            "port": "55438",
            "dbname": "security_directory_test",
            "user": "security_directory_test",
        }:
            raise ValueError(failure)
        return make_conninfo("", **values, hostaddr="127.0.0.1")
    except (ValueError, psycopg.Error):
        raise ValueError(failure) from None


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql://security_directory_test@127.0.0.1:55433/security_directory_test",
        "postgresql://security_directory_test@127.0.0.1:55434/security_directory_test",
        "postgresql://security_directory_test@localhost:55438/security_directory_test",
        "postgresql://security_directory_test@127.0.0.1:55438/security_directory_test?host=other",
        "postgresql://security_directory_test@127.0.0.1:55438/production",
        "postgresql://postgres@127.0.0.1:55438/security_directory_test",
    ],
)
def test_database_target_cannot_reach_shared_or_real_data(dsn: str) -> None:
    with pytest.raises(ValueError):
        validated_directory_test_dsn(dsn)


@pytest.fixture
def directory_database() -> Iterator[str]:
    if DSN is None:
        pytest.skip("dedicated security directory DB required")
    dsn = validated_directory_test_dsn(DSN)
    runners: tuple[
        MigrationRunner | OrganizationMigrationRunner | RoleMigrationRunner | AccessMigrationRunner,
        ...,
    ] = (
        MigrationRunner(dsn),
        OrganizationMigrationRunner(dsn),
        RoleMigrationRunner(dsn),
        AccessMigrationRunner(dsn),
    )
    for runner in reversed(runners):
        if runner.is_applied():
            runner.down()
    for runner in runners:
        runner.up()
    try:
        yield dsn
    finally:
        for runner in reversed(runners):
            runner.down()


@dataclass
class PgFixture:
    dsn: str
    access: AccessApplication
    store: PostgresAccessRepository
    source: PostgresSecurityDirectoryRepository
    service: SecurityDirectory
    identities: IdentityService
    organizations: OrganizationService
    roles: PlatformRoleService
    role_id: UUID
    user_id: UUID
    admin_id: UUID

    def grant(self, policies: tuple[PermissionPolicy, ...]) -> None:
        self.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            self.role_id,
            policies,
            expected_version=self.store.policy_snapshot().version,
            actor_id=self.admin_id,
        )

    def policy(
        self,
        resource: str,
        *,
        scope: DataScope = DataScope.ALL,
        effect: DecisionEffect = DecisionEffect.ALLOW,
        ids: tuple[UUID, ...] = (),
    ) -> PermissionPolicy:
        return PermissionPolicy(
            uuid4(),
            self.role_id,
            PermissionDomain.PLATFORM,
            "read",
            resource,
            effect,
            scope,
            "TEST",
            resource_ids=ids,
        )


@pytest.fixture
def pg_fixture(directory_database: str) -> PgFixture:
    identities = IdentityService(PostgresIdentityRepository(directory_database))
    provider = identities.register_identity_provider(name="Synthetic", issuer=ISSUER)
    admin, human = identities.create_platform_user(), identities.create_platform_user()
    identities.bind_identity(platform_user_id=admin.id, issuer=provider.issuer, subject="admin")
    identities.bind_identity(platform_user_id=human.id, issuer=provider.issuer, subject="human")
    store = PostgresAccessRepository(directory_database)
    store.bootstrap(admin.id, trusted_issuer=ISSUER, environment="TEST")
    roles = PlatformRoleService(PostgresPlatformRoleRepository(directory_database))
    role = roles.create_role(code="directory-reader", name="Directory reader")
    roles.assign_user(role.id, human.id)
    access = AccessApplication(
        store,
        PostgresPrincipalDirectory(directory_database),
        Verifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
        environment="TEST",
    )
    source = PostgresSecurityDirectoryRepository(directory_database)
    return PgFixture(
        directory_database,
        access,
        store,
        source,
        SecurityDirectory(access, source),
        identities,
        OrganizationService(PostgresOrganizationRepository(directory_database)),
        roles,
        role.id,
        human.id,
        admin.id,
    )


@pytest.mark.integration
def test_postgres_source_windows_order_history_parents_and_no_domain_mutation(
    pg_fixture: PgFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    f = pg_fixture
    for index in range(3):
        f.identities.register_identity_provider(
            name=f"Provider {index}", issuer=f"https://provider-{index}.example.test"
        )
    inactive = f.identities.bind_identity(
        platform_user_id=f.user_id, issuer=ISSUER, subject="retired-human"
    )
    f.identities.unbind_identity(inactive.id)
    org = f.organizations.create_organization(name="Org", code="org")
    other = f.organizations.create_organization(name="Other", code="other")
    root = f.organizations.create_organization_unit(
        organization_id=org.id, parent_id=None, name="Root", code="root", sort_order=8
    )
    f.organizations.create_organization_unit(
        organization_id=org.id, parent_id=root.id, name="Child", code="child", sort_order=1
    )
    f.organizations.create_organization_unit(
        organization_id=other.id, parent_id=None, name="Other root", code="root", sort_order=0
    )
    # Existing explicit administrative read can inspect disabled facts without
    # making their memberships effective or restoring a Business grant.
    root = f.organizations.set_organization_unit_status(root.id, OrganizationStatus.DISABLED)
    org = f.organizations.set_organization_status(org.id, OrganizationStatus.DISABLED)
    f.grant(
        tuple(
            f.policy(kind)
            for kind in (
                "identity_provider",
                "platform_user",
                "identity_binding",
                "organization",
                "organization_unit",
            )
        )
    )
    before = (f.store.policy_snapshot(), f.store.users(), f.store.list_events())
    source_before = (
        f.source.providers(100, 0),
        f.source.human_bindings(f.user_id, 100, 0),
        f.source.organizations(100, 0),
        f.source.root_units(org.id, 100, 0),
    )
    app = composed_app(f.access, f.service, monkeypatch)
    status, data = request(app, "/v1/identity-providers?limit=2")
    assert status == 200
    first = cast(dict[str, object], data)
    assert first["next_offset"] == 2
    second = cast(dict[str, object], request(app, "/v1/identity-providers?limit=2&offset=2")[1])
    ids = [row["id"] for row in cast(list[dict[str, str]], first["items"])] + [
        row["id"] for row in cast(list[dict[str, str]], second["items"])
    ]
    assert len(ids) == 4 and ids == sorted(ids)
    assert request(app, "/v1/identity-providers?limit=2&offset=4")[1] == {
        "items": [],
        "next_offset": None,
    }
    with f.access.authenticated("human"):
        bindings = f.service.human_bindings(f.user_id, Window()).items
        assert {row.status for row in bindings} == {BindingStatus.ENABLED, BindingStatus.UNBOUND}
        assert all(row.platform_user_id == f.user_id for row in bindings)
        assert f.service.root_units(org.id, Window()).items == (root,)
        assert all(
            isinstance(row.status, LifecycleStatus) for row in f.service.providers(Window()).items
        )
        assert all(
            isinstance(row.status, OrganizationStatus)
            for row in f.service.organizations(Window()).items
        )
    assert (f.store.policy_snapshot(), f.store.users(), f.store.list_events()) == before
    assert (
        f.source.providers(100, 0),
        f.source.human_bindings(f.user_id, 100, 0),
        f.source.organizations(100, 0),
        f.source.root_units(org.id, 100, 0),
    ) == source_before
    assert f.store.list_audits()[-1].action == "read"


@pytest.mark.integration
def test_postgres_scoped_rows_and_typed_parent(
    pg_fixture: PgFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    f = pg_fixture
    org = f.organizations.create_organization(name="Readable", code="readable")
    other = f.organizations.create_organization(name="Unreadable", code="unreadable")
    root = f.organizations.create_organization_unit(
        organization_id=org.id, parent_id=None, name="Root", code="root", sort_order=0
    )
    denied = f.organizations.create_organization_unit(
        organization_id=org.id, parent_id=None, name="Denied", code="denied", sort_order=0
    )
    f.organizations.add_membership(
        platform_user_id=f.user_id,
        organization_unit_id=root.id,
        membership_type="employee",
        is_primary=False,
    )
    machine = f.identities.create_service_identity(name="Machine")
    f.grant(
        (
            f.policy("organization", scope=DataScope.ORGANIZATION),
            f.policy("organization_unit", scope=DataScope.ORGANIZATION),
            f.policy(
                "organization_unit",
                effect=DecisionEffect.DENY,
                scope=DataScope.EXPLICIT_RESOURCES,
                ids=(denied.id,),
            ),
            f.policy("platform_user"),
            f.policy("identity_binding", scope=DataScope.SELF_OWNED),
        )
    )
    app = composed_app(f.access, f.service, monkeypatch)
    with f.access.authenticated("human"):
        assert [row.id for row in f.service.organizations(Window()).items] == [org.id]
        assert [row.id for row in f.service.root_units(org.id, Window()).items] == [root.id]
        assert len(f.service.human_bindings(f.user_id, Window()).items) == 1
        assert f.service.human_bindings(f.admin_id, Window()).items == ()
    assert request(app, f"/v1/platform-users/{machine.id}/identity-bindings")[0] == 403
    assert request(app, f"/v1/organizations/{other.id}/units")[0] == 403
    assert request(app, f"/v1/organizations/{uuid4()}/units")[0] == 403


@pytest.mark.integration
def test_postgres_reuses_authenticated_connection_and_serializes_concurrent_revoke(
    pg_fixture: PgFixture,
) -> None:
    f = pg_fixture
    f.grant((f.policy("identity_provider"),))
    read_started, release_read, revoke_started, revoked = Event(), Event(), Event(), Event()
    observed: list[int] = []

    class PausedSource(PostgresSecurityDirectoryRepository):
        def providers(self, limit: int, offset: int) -> tuple[IdentityProvider, ...]:
            with platform_connection(f.dsn) as connection:
                observed.append(connection.info.backend_pid)
            rows = super().providers(limit, offset)
            read_started.set()
            assert release_read.wait(5)
            return rows

    directory = SecurityDirectory(f.access, PausedSource(f.dsn))

    def read() -> int:
        with f.access.authenticated("human"):
            with platform_connection(f.dsn) as connection:
                observed.append(connection.info.backend_pid)
            return len(directory.providers(Window()).items)

    def revoke() -> None:
        revoke_started.set()
        f.grant(())
        revoked.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        reading = pool.submit(read)
        assert read_started.wait(5)
        revoking = pool.submit(revoke)
        assert revoke_started.wait(5)
        try:
            assert not revoked.wait(0.15)
        finally:
            release_read.set()
        assert reading.result(timeout=5) == 1
        revoking.result(timeout=5)
    assert len(observed) == 2 and observed[0] == observed[1]
    with f.access.authenticated("human"), pytest.raises(AccessDeniedError):
        f.service.providers(Window())
    assert f.store.list_audits()[-1].decision is DecisionEffect.DENY
