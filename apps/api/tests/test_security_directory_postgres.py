from __future__ import annotations

import json
import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Event
from typing import Literal, cast
from urllib.parse import urlparse
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from test_security_directory_http import composed_app, request
from test_security_directory_service import ISSUER, Verifier
from tools.isolated_test_database import OwnedTestDatabase, isolated_test_database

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
from agent_platform_api.identity.domain import (
    BindingStatus,
    IdentityBinding,
    IdentityProvider,
    LifecycleStatus,
)
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.domain import (
    Organization,
    OrganizationStatus,
    OrganizationUnit,
)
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
from agent_platform_api.security_directory.projection import DirectoryTarget, IdProjection, Resource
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
def directory_target() -> Iterator[OwnedTestDatabase | None]:
    with isolated_test_database("security_directory_test", DSN) as target:
        yield target


@pytest.fixture
def directory_database(directory_target: OwnedTestDatabase | None) -> Iterator[str]:
    if directory_target is not None:
        dsn = directory_target.dsn
        directory_target.validate(dsn)
    else:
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
        def read_page(
            self, target: DirectoryTarget, projection: IdProjection, limit: int, offset: int
        ) -> tuple[IdentityProvider | IdentityBinding | Organization | OrganizationUnit, ...]:
            with platform_connection(f.dsn) as connection:
                observed.append(connection.info.backend_pid)
            rows = super().read_page(target, projection, limit, offset)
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


def _insert_rows(f: PgFixture, target: DirectoryTarget, ids: tuple[UUID, ...]) -> None:
    now = datetime.now(UTC)
    identity = PostgresIdentityRepository(f.dsn)
    organization = PostgresOrganizationRepository(f.dsn)
    provider = identity.get_provider_by_issuer(ISSUER)
    assert provider is not None
    for identifier in ids:
        if target.resource == "identity_provider":
            identity.add_provider(
                IdentityProvider(
                    identifier,
                    "Synthetic provider",
                    f"https://{identifier}.example.test",
                    LifecycleStatus.DISABLED,
                    now,
                    now,
                )
            )
        elif target.resource == "identity_binding":
            assert target.parent_id is not None
            identity.add_binding(
                IdentityBinding(
                    identifier,
                    target.parent_id,
                    provider.id,
                    f"synthetic-{identifier}",
                    BindingStatus.UNBOUND,
                    now,
                    now,
                )
            )
        elif target.resource == "organization":
            organization.add_organization(
                Organization(
                    identifier,
                    "Synthetic organization",
                    f"synthetic-{identifier}",
                    OrganizationStatus.DISABLED,
                    now,
                    now,
                )
            )
        else:
            assert target.parent_id is not None
            organization.add_unit(
                OrganizationUnit(
                    identifier,
                    target.parent_id,
                    None,
                    "Synthetic unit",
                    f"synthetic-{identifier}",
                    OrganizationStatus.DISABLED,
                    0,
                    now,
                    now,
                )
            )


@pytest.mark.integration
@pytest.mark.parametrize(
    "resource", ["identity_provider", "identity_binding", "organization", "organization_unit"]
)
@pytest.mark.parametrize("default_allowed", [False, True])
def test_denied_insertions_preserve_every_http_page_for_all_four_directories(
    pg_fixture: PgFixture,
    monkeypatch: pytest.MonkeyPatch,
    resource: Literal["identity_provider", "identity_binding", "organization", "organization_unit"],
    default_allowed: bool,
) -> None:
    f = pg_fixture
    parent_org = f.organizations.create_organization(name="Parent", code="parent")
    target = DirectoryTarget(
        resource,
        f.user_id
        if resource == "identity_binding"
        else parent_org.id
        if resource == "organization_unit"
        else None,
    )
    paths = {
        "identity_provider": "/v1/identity-providers",
        "identity_binding": f"/v1/platform-users/{f.user_id}/identity-bindings",
        "organization": "/v1/organizations",
        "organization_unit": f"/v1/organizations/{parent_org.id}/units",
    }
    allowed = tuple(UUID(int=value) for value in (100, 300, 500))
    denied = tuple(UUID(int=value) for value in (1, 99, 101, 200, 301, 400, 501, 600, 999))
    _insert_rows(f, target, allowed)
    policies = [f.policy("platform_user")]
    if resource == "organization_unit":
        policies.append(f.policy("organization"))
    if default_allowed:
        policies.extend(
            (
                f.policy(resource),
                f.policy(
                    resource,
                    scope=DataScope.EXPLICIT_RESOURCES,
                    effect=DecisionEffect.DENY,
                    ids=denied,
                ),
            )
        )
    else:
        policies.append(f.policy(resource, scope=DataScope.EXPLICIT_RESOURCES, ids=allowed))
    f.grant(tuple(policies))
    app = composed_app(f.access, f.service, monkeypatch)

    def pages() -> list[dict[str, object]]:
        result: list[dict[str, object]] = []
        offset = 0
        while True:
            status, payload = request(app, f"{paths[resource]}?limit=2&offset={offset}")
            assert status == 200
            page = cast(dict[str, object], payload)
            result.append(page)
            if page["next_offset"] is None:
                return result
            assert page["next_offset"] == offset + 2
            assert len(cast(list[object], page["items"])) == 2
            offset += 2
            assert offset <= 10

    original = pages()
    _insert_rows(f, target, denied[:3])
    assert pages() == original
    _insert_rows(f, target, denied[3:])
    assert pages() == original
    visible_ids = [
        UUID(item["id"]) for page in original for item in cast(list[dict[str, str]], page["items"])
    ]
    assert visible_ids == sorted(set(visible_ids))
    assert set(allowed) <= set(visible_ids)
    assert not set(denied) & set(visible_ids)
    assert original[-1]["next_offset"] is None


@pytest.mark.integration
def test_projection_candidates_and_pages_enforce_actual_parent_root_and_bounds(
    pg_fixture: PgFixture,
) -> None:
    f = pg_fixture
    org = f.organizations.create_organization(name="Parent", code="parent")
    other_org = f.organizations.create_organization(name="Other", code="other")
    unit = f.organizations.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Root",
        code="root",
        sort_order=0,
    )
    child = f.organizations.create_organization_unit(
        organization_id=org.id,
        parent_id=unit.id,
        name="Child",
        code="child",
        sort_order=0,
    )
    other = f.organizations.create_organization_unit(
        organization_id=other_org.id,
        parent_id=None,
        name="Other",
        code="other",
        sort_order=0,
    )
    roots = DirectoryTarget("organization_unit", org.id)
    assert f.source.candidates(roots, (unit.id, child.id, other.id, uuid4())) == ((unit.id,), None)
    assert f.source.candidates(roots, ()) == ((), unit.id)
    assert f.source.read_page(roots, IdProjection(False, (child.id, other.id)), 101, 0) == ()
    assert f.source.read_page(roots, IdProjection(True, ()), 101, 0) == (unit,)
    assert f.source.read_page(roots, IdProjection(True, (unit.id,)), 101, 0) == ()
    own = f.source.human_bindings(f.user_id, 100, 0)[0]
    foreign = f.source.human_bindings(f.admin_id, 100, 0)[0]
    bindings = DirectoryTarget("identity_binding", f.user_id)
    assert f.source.candidates(bindings, (own.id, foreign.id, uuid4())) == ((own.id,), None)
    assert f.source.read_page(bindings, IdProjection(False, (foreign.id,)), 1, 0) == ()
    for resource, parent in (
        ("identity_binding", None),
        ("organization_unit", None),
        ("organization", org.id),
        ("identity_provider", f.user_id),
    ):
        with pytest.raises(ValueError):
            f.source.candidates(DirectoryTarget(cast("Resource", resource), parent), ())
    for limit, offset in ((0, 0), (102, 0), (True, 0), (1, -1), (1, 10001), (1, True)):
        with pytest.raises(ValueError):
            f.source.read_page(roots, IdProjection(True, ()), limit, offset)
    for identifiers in ((unit.id, unit.id), tuple(UUID(int=value) for value in range(10001))):
        with pytest.raises(ValueError):
            f.source.candidates(roots, identifiers)
        with pytest.raises(ValueError):
            f.source.read_page(roots, IdProjection(False, identifiers), 1, 0)


@pytest.mark.integration
def test_parent_order_indexes_reduce_loaded_projection_pages(
    pg_fixture: PgFixture,
) -> None:
    """Temporary fixture-only index qualification, not production migration evidence."""
    f = pg_fixture
    org = f.organizations.create_organization(name="Load parent", code="load-parent")
    provider = PostgresIdentityRepository(f.dsn).get_provider_by_issuer(ISSUER)
    assert provider is not None
    root_id = UUID(int=50000)
    _insert_rows(f, DirectoryTarget("organization_unit", org.id), (root_id,))
    with psycopg.connect(f.dsn) as connection:
        connection.execute(
            """INSERT INTO platform_identity.identity_bindings
               (id,platform_user_id,identity_provider_id,subject,status,created_at,unbound_at)
               SELECT md5('binding-load-' || n)::uuid, %s, %s, 'load-' || n,
                      'unbound', clock_timestamp(), clock_timestamp()
               FROM generate_series(1,20000) n""",
            (f.user_id, provider.id),
        )
        connection.execute(
            """INSERT INTO platform_identity.identity_bindings
               (id,platform_user_id,identity_provider_id,subject,status,created_at,unbound_at)
               SELECT lpad(to_hex(n),32,'0')::uuid, %s, %s, 'other-load-' || n,
                      'unbound', clock_timestamp(), clock_timestamp()
               FROM generate_series(1,20000) n""",
            (f.admin_id, provider.id),
        )
        connection.execute(
            """INSERT INTO platform_organization.organization_units
               (id,organization_id,parent_id,name,code,status,sort_order,created_at,updated_at)
               SELECT lpad(to_hex(n),32,'0')::uuid, %s, %s, 'Synthetic child', 'child-' || n,
                      'enabled',0,clock_timestamp(),clock_timestamp()
               FROM generate_series(1,20000) n""",
            (org.id, root_id),
        )
        connection.execute(
            """INSERT INTO platform_organization.organization_units
               (id,organization_id,parent_id,name,code,status,sort_order,created_at,updated_at)
               SELECT lpad(to_hex(n),32,'0')::uuid, %s, NULL, 'Synthetic root', 'root-' || n,
                      'enabled',0,clock_timestamp(),clock_timestamp()
               FROM generate_series(50001,50500) n""",
            (org.id,),
        )
        # Let the real deferred last-administrator constraints finish before DDL.
        connection.commit()
        connection.execute("ANALYZE platform_identity.identity_bindings")
        connection.execute("ANALYZE platform_organization.organization_units")
        statements = {
            "bindings": (
                "SELECT id,platform_user_id,identity_provider_id,subject,status,created_at,"
                "unbound_at "
                "FROM platform_identity.identity_bindings "
                "WHERE platform_user_id=%s AND NOT(id=ANY(%s::uuid[])) "
                "ORDER BY id LIMIT 101 OFFSET 100",
                (f.user_id, [UUID(int=value) for value in range(1, 10001)]),
            ),
            "roots": (
                "SELECT id,organization_id,parent_id,name,code,status,sort_order,created_at,"
                "updated_at "
                "FROM platform_organization.organization_units "
                "WHERE organization_id=%s AND parent_id IS NULL "
                "AND NOT(id=ANY(%s::uuid[])) ORDER BY id LIMIT 101 OFFSET 100",
                (org.id, [UUID(int=value) for value in range(50000, 50100)]),
            ),
        }

        def explain() -> dict[str, object]:
            plans: dict[str, object] = {}
            for name, (statement, arguments) in statements.items():
                row = connection.execute(
                    "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + statement, arguments
                ).fetchone()
                assert row is not None
                plans[name] = row[0][0]
            return plans

        original = explain()
        connection.execute(
            "CREATE INDEX directory_identity_bindings_user_id_idx "
            "ON platform_identity.identity_bindings(platform_user_id,id)"
        )
        connection.execute(
            "CREATE INDEX directory_root_units_org_id_idx "
            "ON platform_organization.organization_units(organization_id,id) "
            "WHERE parent_id IS NULL"
        )
        improved = explain()
        original_text = json.dumps(original)
        improved_text = json.dumps(improved)
        assert "directory_identity_bindings_user_id_idx" in improved_text
        assert "directory_root_units_org_id_idx" in improved_text
        assert '"Node Type": "Sort"' not in improved_text
        assert '"Node Type": "Sort"' in original_text or "20000" in original_text

        def compact(value: object) -> object:
            if isinstance(value, list):
                return [compact(item) for item in value]
            if isinstance(value, dict):
                return {
                    key: compact(item)
                    for key, item in value.items()
                    if key
                    in (
                        "bindings",
                        "roots",
                        "Plan",
                        "Plans",
                        "Node Type",
                        "Index Name",
                        "Actual Rows",
                        "Rows Removed by Filter",
                        "Shared Hit Blocks",
                        "Shared Read Blocks",
                        "Execution Time",
                        "Planning Time",
                    )
                }
            return value

        print(
            "directory projection EXPLAIN before/after: "
            + json.dumps(
                {
                    "before": compact(original),
                    "after": compact(improved),
                }
            )
        )
    assert (
        len(
            f.source.read_page(
                DirectoryTarget("identity_binding", f.user_id),
                IdProjection(True, ()),
                101,
                100,
            )
        )
        == 101
    )
    assert (
        len(
            f.source.read_page(
                DirectoryTarget("organization_unit", org.id),
                IdProjection(True, ()),
                101,
                100,
            )
        )
        == 101
    )
