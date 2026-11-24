from __future__ import annotations

import os

import pytest

from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.domain import OrganizationStatus
from agent_platform_api.organization.errors import (
    OrganizationConflictError,
    OrganizationHierarchyError,
)
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import (
    MigrationRunner,
    OrganizationMigrationRunner,
)
from agent_platform_api.persistence.organization_repository import (
    PostgresOrganizationRepository,
)

TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")


@pytest.mark.integration
@pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set")
def test_postgres_organization_repository_acceptance_scenarios() -> None:
    assert TEST_DATABASE_URL is not None
    identity_migrations = MigrationRunner(TEST_DATABASE_URL)
    organization_migrations = OrganizationMigrationRunner(TEST_DATABASE_URL)
    organization_migrations.down()
    identity_migrations.down()
    identity_migrations.up()
    organization_migrations.up()
    identities = IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL))
    organizations = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))

    try:
        first_user = identities.create_platform_user()
        second_user = identities.create_platform_user()
        company = organizations.create_organization(name="Example Company", code="EXAMPLE")
        root = organizations.create_organization_unit(
            organization_id=company.id,
            parent_id=None,
            name="Company",
            code="ROOT",
            sort_order=0,
        )
        engineering = organizations.create_organization_unit(
            organization_id=company.id,
            parent_id=root.id,
            name="Engineering",
            code="ENG",
            sort_order=10,
        )
        platform = organizations.create_organization_unit(
            organization_id=company.id,
            parent_id=engineering.id,
            name="Platform",
            code="PLATFORM",
            sort_order=20,
        )
        operations = organizations.create_organization_unit(
            organization_id=company.id,
            parent_id=root.id,
            name="Operations",
            code="OPS",
            sort_order=30,
        )

        assert [unit.code for unit in organizations.get_unit_path(platform.id)] == [
            "ROOT",
            "ENG",
            "PLATFORM",
        ]
        with pytest.raises(OrganizationHierarchyError):
            organizations.move_organization_unit(engineering.id, engineering.id)
        with pytest.raises(OrganizationHierarchyError):
            organizations.move_organization_unit(root.id, platform.id)

        primary = organizations.add_membership(
            platform_user_id=first_user.id,
            organization_unit_id=engineering.id,
            membership_type="member",
            is_primary=True,
        )
        organizations.add_membership(
            platform_user_id=first_user.id,
            organization_unit_id=operations.id,
            membership_type="member",
            is_primary=False,
        )
        with pytest.raises(OrganizationConflictError):
            organizations.add_membership(
                platform_user_id=first_user.id,
                organization_unit_id=platform.id,
                membership_type="member",
                is_primary=True,
            )

        organizations.set_organization_unit_status(
            engineering.id,
            OrganizationStatus.DISABLED,
        )
        assert primary in organizations.list_memberships(first_user.id)
        with pytest.raises(OrganizationConflictError):
            organizations.add_membership(
                platform_user_id=second_user.id,
                organization_unit_id=engineering.id,
                membership_type="member",
                is_primary=False,
            )

        organizations.bind_external_reference(
            source="hr",
            external_id="shared-id",
            organization_id=company.id,
        )
        organizations.bind_external_reference(
            source="ldap",
            external_id="shared-id",
            organization_unit_id=platform.id,
        )
        with pytest.raises(OrganizationConflictError):
            organizations.bind_external_reference(
                source="hr",
                external_id="shared-id",
                organization_unit_id=operations.id,
            )

        with pytest.raises(OrganizationConflictError):
            organizations.delete_organization_unit(root.id)
        with pytest.raises(OrganizationConflictError):
            organizations.delete_organization_unit(engineering.id)
    finally:
        organization_migrations.down()
        identity_migrations.down()


@pytest.mark.integration
@pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set")
def test_postgres_membership_end_transfer_and_primary_switch() -> None:
    assert TEST_DATABASE_URL is not None
    identity_migrations = MigrationRunner(TEST_DATABASE_URL)
    organization_migrations = OrganizationMigrationRunner(TEST_DATABASE_URL)
    organization_migrations.down()
    identity_migrations.down()
    identity_migrations.up()
    organization_migrations.up()
    identities = IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL))
    organizations = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
    try:
        user = identities.create_platform_user()
        company = organizations.create_organization(name="Example Company", code="EXAMPLE")
        units = [
            organizations.create_organization_unit(
                organization_id=company.id,
                parent_id=None,
                name=name,
                code=name.upper(),
                sort_order=0,
            )
            for name in ("a", "b", "c")
        ]
        first = organizations.add_membership(
            platform_user_id=user.id,
            organization_unit_id=units[0].id,
            membership_type="employee",
            is_primary=True,
        )
        second = organizations.add_membership(
            platform_user_id=user.id,
            organization_unit_id=units[1].id,
            membership_type="employee",
            is_primary=False,
        )
        with pytest.raises(OrganizationConflictError):
            organizations.set_primary_membership(second.id, None)
        assert organizations.set_primary_membership(second.id, first.id).is_primary
        moved = organizations.transfer_membership(second.id, units[2].id)
        assert moved.is_primary and moved.organization_unit_id == units[2].id
        with pytest.raises(OrganizationConflictError):
            organizations.transfer_membership(second.id, units[0].id)
        ended = organizations.end_membership(moved.id)
        assert ended.effective_to is not None
        assert organizations.add_membership(
            platform_user_id=user.id,
            organization_unit_id=units[2].id,
            membership_type="employee",
            is_primary=True,
        ).is_primary
    finally:
        organization_migrations.down()
        identity_migrations.down()


@pytest.mark.integration
@pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set")
def test_postgres_person_removal_migration_allows_deleted_and_down_retains_them() -> None:
    import psycopg

    from agent_platform_api.identity.domain import LifecycleStatus
    from agent_platform_api.persistence.enterprise_action_migrations import (
        EnterpriseActionMigrationRunner,
    )

    assert TEST_DATABASE_URL is not None
    identity_migrations = MigrationRunner(TEST_DATABASE_URL)
    organization_migrations = OrganizationMigrationRunner(TEST_DATABASE_URL)
    removal = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    organization_migrations.down()
    identity_migrations.down()
    identity_migrations.up()
    organization_migrations.up()
    identities = IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL))
    try:
        user = identities.create_platform_user()
        with pytest.raises(Exception):  # noqa: B017 - CHECK violation before 0103
            identities.set_platform_user_status(user.id, LifecycleStatus.DELETED)
        removal.up_person_removal()
        deleted = identities.set_platform_user_status(user.id, LifecycleStatus.DELETED)
        assert deleted.status is LifecycleStatus.DELETED
        with pytest.raises(psycopg.errors.Error):
            removal.down_person_removal()
        identities.set_platform_user_status(user.id, LifecycleStatus.DISABLED)
        removal.down_person_removal()
        removal.up_person_removal()
    finally:
        organization_migrations.down()
        identity_migrations.down()
