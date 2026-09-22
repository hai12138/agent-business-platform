from __future__ import annotations

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.parse import urlparse

import psycopg
import pytest
from test_role_service import (
    CatalogRepository,
    CatalogService,
)
from test_role_service import (
    test_assignment_revoke_and_reassign_preserve_history as assignment_contract,
)
from test_role_service import (
    test_lifecycle_gates_new_assignments_without_erasing_history as lifecycle_contract,
)

from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.role.errors import RoleConflictError, RoleNotFoundError
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

DSN = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def database() -> Iterator[str]:
    assert DSN is not None
    target = urlparse(DSN)
    # Destructive migration tests are limited to the existing dedicated tmpfs Compose database.
    assert (target.hostname, target.port, target.path, target.username) == (
        "127.0.0.1",
        55432,
        "/s1_identity_test",
        "s1_identity_test",
    ), "refusing migration rollback outside the dedicated S1 test database"
    identities = MigrationRunner(DSN)
    organizations = OrganizationMigrationRunner(DSN)
    roles = RoleMigrationRunner(DSN)
    roles.down()
    organizations.down()
    identities.down()
    identities.up()
    organizations.up()
    roles.up()
    try:
        yield DSN
    finally:
        roles.down()
        organizations.down()
        identities.down()


@pytest.fixture(params=["platform", "business"])
def pg_catalog(
    database: str,
    request: pytest.FixtureRequest,
) -> tuple[CatalogService, CatalogRepository, IdentityService]:
    identities = IdentityService(PostgresIdentityRepository(database))
    if request.param == "platform":
        repository = PostgresPlatformRoleRepository(database)
        return PlatformRoleService(repository), repository, identities
    repository_b = PostgresBusinessRoleRepository(database)
    return BusinessRoleService(repository_b), repository_b, identities


def test_postgres_assignment_contract(
    pg_catalog: tuple[CatalogService, CatalogRepository, IdentityService],
) -> None:
    assignment_contract(pg_catalog)


def test_postgres_lifecycle_contract(
    pg_catalog: tuple[CatalogService, CatalogRepository, IdentityService],
) -> None:
    lifecycle_contract(pg_catalog)


def test_role_migration_round_trip_preserves_existing_facts(database: str) -> None:
    from agent_platform_api.organization.service import OrganizationService
    from agent_platform_api.persistence.organization_repository import (
        PostgresOrganizationRepository,
    )

    identities = IdentityService(PostgresIdentityRepository(database))
    organizations = OrganizationService(PostgresOrganizationRepository(database))
    migrations = RoleMigrationRunner(database)
    user = identities.create_platform_user()
    organization = organizations.create_organization(name="Example", code="EXAMPLE")
    unit = organizations.create_organization_unit(
        organization_id=organization.id,
        parent_id=None,
        name="Root",
        code="ROOT",
        sort_order=0,
    )
    membership = organizations.add_membership(
        platform_user_id=user.id,
        organization_unit_id=unit.id,
        membership_type="member",
        is_primary=True,
    )
    for _ in range(2):
        assert migrations.is_applied()
        migrations.down()
        assert not migrations.is_applied()
        assert identities.get_platform_user(user.id) == user
        assert organizations.get_unit_path(unit.id) == (unit,)
        assert organizations.list_memberships(user.id) == (membership,)
        migrations.up()


@pytest.mark.parametrize("mutation", ["create", "disable", "assign", "revoke"])
def test_outbox_failure_rolls_back_the_whole_role_command(
    database: str,
    pg_catalog: tuple[CatalogService, CatalogRepository, IdentityService],
    mutation: str,
) -> None:
    roles, repository, identities = pg_catalog
    role = roles.create_role(code="existing", name="Existing")
    user = identities.create_platform_user()
    assignment = roles.assign_user(role.id, user.id)
    other = identities.create_platform_user()
    before = (roles.list_roles(), roles.list_assignments(role.id), repository.list_outbox_events())
    # Fault injection at the external database seam, never used to inspect domain outcomes.
    with psycopg.connect(database) as connection:
        connection.execute(
            "ALTER TABLE platform_role.outbox "
            "ADD CONSTRAINT test_reject_change CHECK (false) NOT VALID"
        )
    try:
        with pytest.raises(RoleConflictError):
            if mutation == "create":
                roles.create_role(code="must-rollback", name="Must roll back")
            elif mutation == "disable":
                roles.set_role_status(role.id, RoleStatus.DISABLED)
            elif mutation == "assign":
                roles.assign_user(role.id, other.id)
            else:
                roles.revoke_assignment(role.id, assignment.id)
        assert (
            roles.list_roles(),
            roles.list_assignments(role.id),
            repository.list_outbox_events(),
        ) == before
    finally:
        with psycopg.connect(database) as connection:
            connection.execute(
                "ALTER TABLE platform_role.outbox DROP CONSTRAINT test_reject_change"
            )


def test_postgres_catalog_separation_and_parameter_binding(database: str) -> None:
    platform = PlatformRoleService(PostgresPlatformRoleRepository(database))
    business = BusinessRoleService(PostgresBusinessRoleRepository(database))
    code = "catalog'; DROP SCHEMA platform_identity; --"
    first = platform.create_role(code=code, name="Shared")
    second = business.create_role(code=code, name="Shared")
    assert first.id != second.id
    assert business.get_role(second.id).code == code
    assert platform.get_role(first.id).code == code
    with pytest.raises(RoleConflictError):
        business.create_role(code=code, name="Duplicate")
    user = IdentityService(PostgresIdentityRepository(database)).create_platform_user()
    with pytest.raises(RoleNotFoundError):
        platform.assign_user(second.id, user.id)
    original = business.assign_user(second.id, user.id)
    with pytest.raises(RoleNotFoundError):
        platform.revoke_assignment(first.id, original.id)
    assert len(business.list_assignments(second.id)) == 1


def test_concurrent_active_assignment_is_unique(
    pg_catalog: tuple[CatalogService, CatalogRepository, IdentityService],
) -> None:
    roles, repository, identities = pg_catalog
    role = roles.create_role(code="concurrent", name="Concurrent")
    user = identities.create_platform_user()
    barrier = Barrier(4)

    def assign() -> str:
        barrier.wait(timeout=10)
        try:
            roles.assign_user(role.id, user.id)
            return "assigned"
        except RoleConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: assign(), range(4)))
    assert sorted(results) == ["assigned", "conflict", "conflict", "conflict"]
    assert len(roles.list_assignments(role.id)) == 1
    assert [e.event_type for e in repository.list_outbox_events()] == ["created", "assigned"]


def test_role_down_restricts_future_references_and_rolls_back_atomically(database: str) -> None:
    repository = PostgresPlatformRoleRepository(database)
    roles = PlatformRoleService(repository)
    role = roles.create_role(code="referenced", name="Referenced")
    before = repository.list_outbox_events()
    # Temporary migration probe represents a future platform consumer, not business implementation.
    with psycopg.connect(database) as connection:
        connection.execute("CREATE SCHEMA platform_role_test_probe")
        connection.execute(
            "CREATE TABLE platform_role_test_probe.reference "
            "(role_id uuid REFERENCES platform_role.platform_roles(id) ON DELETE RESTRICT)"
        )
        connection.execute(
            "INSERT INTO platform_role_test_probe.reference(role_id) VALUES (%s)",
            (role.id,),
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            RoleMigrationRunner(database).down()
        assert roles.get_role(role.id) == role
        assert roles.list_assignments(role.id) == ()
        assert repository.list_outbox_events() == before
    finally:
        with psycopg.connect(database) as connection:
            connection.execute("DROP TABLE platform_role_test_probe.reference")
            connection.execute("DROP SCHEMA platform_role_test_probe")


def test_postgres_http_wiring_uses_the_authoritative_catalog(
    database: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from test_identity_api import request

    from agent_platform_api.main import create_app

    monkeypatch.setenv("PLATFORM_DATABASE_URL", database)
    app = create_app()
    platform = PlatformRoleService(PostgresPlatformRoleRepository(database))
    role = platform.create_role(code="persisted", name="Persisted")
    status, payload = request(app, "GET", f"/v1/platform-roles/{role.id}")
    assert status == 200
    assert isinstance(payload, dict)
    assert payload["code"] == "persisted"
    assert payload["role_kind"] == "platform"
