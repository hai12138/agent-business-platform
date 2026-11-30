# ruff: noqa: E501
from __future__ import annotations

import os
from uuid import uuid4

import psycopg
import pytest

from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository

TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set"),
]

ROOTS = (
    "platform_business.businesses",
    "platform_agent.agents",
    "platform_content.asset",
    "platform_integration.sources",
    "platform_capability.catalog",
    "platform_plugins.manifest",
    "platform_channel.channel",
    "platform_egress.policies",
)
STUB_SCHEMAS = sorted({root.split(".")[0] for root in ROOTS})


def _reset() -> None:
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
        for schema in STUB_SCHEMAS:
            connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            connection.execute(f"CREATE SCHEMA {schema}")
        for root in ROOTS:
            connection.execute(f"CREATE TABLE {root} (id uuid PRIMARY KEY)")
    MigrationRunner(TEST_DATABASE_URL).down()
    OrganizationMigrationRunner(TEST_DATABASE_URL).down()
    MigrationRunner(TEST_DATABASE_URL).up()
    OrganizationMigrationRunner(TEST_DATABASE_URL).up()


def _tenant_columns() -> int:
    with psycopg.connect(TEST_DATABASE_URL) as connection:
        row = connection.execute(
            "SELECT count(*) FROM information_schema.columns WHERE column_name = 'tenant_id' "
            "AND table_schema || '.' || table_name = ANY(%s)",
            (list((*ROOTS, "platform_identity.service_identities")),),
        ).fetchone()
    return int(row[0]) if row else 0


def test_0110_backfills_single_root_and_is_reversible_and_immutable() -> None:
    assert TEST_DATABASE_URL is not None
    _reset()
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
    tenant = orgs.create_organization(name="测试组织", code="T1").id
    rows = {root: uuid4() for root in ROOTS}
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
        for root, row_id in rows.items():
            connection.execute(f"INSERT INTO {root} (id) VALUES (%s)", (row_id,))
    try:
        runner.up_resource_tenants()
        assert _tenant_columns() == 9
        runner.down_resource_tenants()
        assert _tenant_columns() == 0
        runner.up_resource_tenants()
        assert _tenant_columns() == 9
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            for root, row_id in rows.items():
                stored = connection.execute(
                    f"SELECT tenant_id FROM {root} WHERE id = %s", (row_id,)
                ).fetchone()
                assert stored == (tenant,)
                connection.execute(f"INSERT INTO {root} (id) VALUES (%s)", (uuid4(),))
                with pytest.raises(psycopg.errors.NotNullViolation):
                    connection.execute(
                        f"INSERT INTO {root} (id, tenant_id) VALUES (%s, NULL)", (uuid4(),)
                    )
            other = orgs.create_organization(name="第二组织", code="T2").id
            for root, row_id in rows.items():
                with pytest.raises(psycopg.errors.CheckViolation, match="tenant_id is immutable"):
                    connection.execute(
                        f"UPDATE {root} SET tenant_id = %s WHERE id = %s", (other, row_id)
                    )
                with pytest.raises(psycopg.errors.ForeignKeyViolation):
                    connection.execute(
                        f"INSERT INTO {root} (id, tenant_id) VALUES (%s, %s)", (uuid4(), uuid4())
                    )
    finally:
        runner.down_resource_tenants()


def test_0110_refuses_backfill_without_exactly_one_enabled_root() -> None:
    assert TEST_DATABASE_URL is not None
    _reset()
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    with pytest.raises(psycopg.errors.RaiseException, match="exactly one enabled root"):
        runner.up_resource_tenants()
    orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
    orgs.create_organization(name="A", code="A")
    orgs.create_organization(name="B", code="B")
    with pytest.raises(psycopg.errors.RaiseException, match="exactly one enabled root"):
        runner.up_resource_tenants()
    assert _tenant_columns() == 0
