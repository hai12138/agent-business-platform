from __future__ import annotations

import os

import pytest

from agent_platform_api.persistence.migrations import (
    MigrationRunner,
    OrganizationMigrationRunner,
)

TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")


@pytest.mark.integration
@pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set")
def test_organization_migration_up_and_down_preserves_identity_schema() -> None:
    assert TEST_DATABASE_URL is not None
    identity_migrations = MigrationRunner(TEST_DATABASE_URL)
    organization_migrations = OrganizationMigrationRunner(TEST_DATABASE_URL)
    organization_migrations.down()
    identity_migrations.down()
    identity_migrations.up()

    try:
        organization_migrations.up()
        assert organization_migrations.is_applied()
        assert identity_migrations.is_applied()

        organization_migrations.down()
        assert not organization_migrations.is_applied()
        assert identity_migrations.is_applied()
    finally:
        organization_migrations.down()
        identity_migrations.down()
