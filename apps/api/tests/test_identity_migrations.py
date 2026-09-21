from __future__ import annotations

import os

import pytest

from agent_platform_api.persistence.migrations import MigrationRunner

TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")


@pytest.mark.integration
@pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set")
def test_identity_migration_up_and_down() -> None:
    assert TEST_DATABASE_URL is not None
    migrations = MigrationRunner(TEST_DATABASE_URL)
    migrations.down()

    migrations.up()
    assert migrations.is_applied()

    migrations.down()
    assert not migrations.is_applied()
