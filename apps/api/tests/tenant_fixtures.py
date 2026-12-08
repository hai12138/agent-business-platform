# ruff: noqa: E501
"""Test-only tenancy for migration-based fixtures.

Production INSERT paths name their tenant explicitly (proved by test_tenant_writes_postgres
against the default-less schema). The column default added here exists only so raw-SQL fixture
inserts keep working in partial schemas that never ran migration 0110.
"""

from __future__ import annotations

from uuid import UUID

import psycopg

TEST_TENANT = UUID("11111111-1111-4111-8111-111111111111")

ROOTS = (
    "platform_business.businesses",
    "platform_agent.agents",
    "platform_content.asset",
    "platform_integration.sources",
    "platform_capability.catalog",
    "platform_plugins.manifest",
    "platform_channel.channel",
    "platform_egress.policies",
    "platform_identity.service_identities",
)

_SQL = """
DO $$
DECLARE target text;
BEGIN
    CREATE OR REPLACE FUNCTION public.test_tenant_immutable() RETURNS trigger
    LANGUAGE plpgsql AS $f$
    BEGIN
        IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id THEN
            RAISE EXCEPTION 'tenant_id is immutable' USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END $f$;
    IF to_regclass('platform_organization.organizations') IS NOT NULL THEN
        EXECUTE format(
            'INSERT INTO platform_organization.organizations '
            '(id, name, code, status, created_at, updated_at) '
            'VALUES (%%L, ''Test tenant'', ''test-tenant'', ''enabled'', now(), now()) '
            'ON CONFLICT DO NOTHING', %(tenant)s);
    END IF;
    FOREACH target IN ARRAY %(roots)s LOOP
        IF to_regclass(target) IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM pg_attribute WHERE attrelid = to_regclass(target)
              AND attname = 'tenant_id' AND NOT attisdropped
        ) THEN
            EXECUTE format('ALTER TABLE %%s ADD COLUMN tenant_id uuid NOT NULL DEFAULT %%L',
                           target, %(tenant)s);
            EXECUTE format('CREATE TRIGGER tenant_immutable BEFORE UPDATE OF tenant_id ON %%s '
                           'FOR EACH ROW EXECUTE FUNCTION public.test_tenant_immutable()', target);
        END IF;
    END LOOP;
END $$;
"""


def missing_tenancy(connection: psycopg.Connection) -> bool:  # type: ignore[type-arg]
    row = connection.execute(
        "SELECT count(*) FROM unnest(%s::text[]) AS target WHERE to_regclass(target) IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = to_regclass(target) "
        "AND attname = 'tenant_id' AND NOT attisdropped)",
        (list(ROOTS),),
    ).fetchone()
    return bool(row and row[0])


def apply_test_tenancy(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as connection:
        if missing_tenancy(connection):
            roots = "ARRAY[" + ", ".join(f"'{root}'" for root in ROOTS) + "]::text[]"
            statement = _SQL.replace("%(roots)s", roots).replace("%(tenant)s", f"'{TEST_TENANT}'")
            connection.execute(statement.replace("%%", "%"))  # type: ignore[arg-type]


_STUBBED: list[str] = []


def stub_business(dsn: str, business_id: UUID) -> None:
    """Fixtures that never ran the business migration still need the business row egress and
    capability policies are scoped to; the stub is removed by conftest after the test."""
    with psycopg.connect(dsn, autocommit=True) as connection:
        if connection.execute("SELECT to_regclass('platform_business.businesses')").fetchone() == (
            None,
        ):
            connection.execute("CREATE SCHEMA IF NOT EXISTS platform_business")
            connection.execute(
                "CREATE TABLE platform_business.businesses (id uuid PRIMARY KEY, tenant_id uuid NOT NULL)"
            )
            _STUBBED.append(dsn)
        connection.execute(
            "INSERT INTO platform_business.businesses (id, tenant_id) VALUES (%s, %s) "
            "ON CONFLICT DO NOTHING",
            (business_id, TEST_TENANT),
        )


def drop_stubbed_businesses() -> None:
    while _STUBBED:
        with psycopg.connect(_STUBBED.pop(), autocommit=True) as connection:
            connection.execute("DROP TABLE IF EXISTS platform_business.businesses")
            connection.execute("DROP SCHEMA IF EXISTS platform_business")


TEST_UNIT = UUID("11111111-1111-4111-8111-111111111112")


def enroll_in_test_tenant(dsn: str, *user_ids: UUID) -> None:
    """Live membership of fixture people in the test tenant (references to people must be members
    of the referencing business's tenant)."""
    with psycopg.connect(dsn, autocommit=True) as connection:
        if connection.execute(
            "SELECT to_regclass('platform_organization.organization_units')"
        ).fetchone() == (None,):
            return
        connection.execute(
            "INSERT INTO platform_organization.organizations (id, name, code, status, created_at, updated_at) "
            "VALUES (%s, 'Test tenant', 'test-tenant', 'enabled', now(), now()) ON CONFLICT DO NOTHING",
            (TEST_TENANT,),
        )
        connection.execute(
            "INSERT INTO platform_organization.organization_units (id, organization_id, parent_id, name, code, "
            "status, sort_order, created_at, updated_at) VALUES (%s, %s, NULL, 'Test unit', 'test-unit', "
            "'enabled', 0, now(), now()) ON CONFLICT DO NOTHING",
            (TEST_UNIT, TEST_TENANT),
        )
        for user_id in user_ids:
            connection.execute(
                "INSERT INTO platform_organization.organization_memberships (id, platform_user_id, "
                "organization_unit_id, membership_type, status, is_primary, effective_from, created_at, "
                "updated_at) SELECT gen_random_uuid(), %s, %s, 'member', 'active', true, now() - interval '1 day', "
                "now(), now() WHERE NOT EXISTS (SELECT 1 FROM platform_organization.organization_memberships "
                "WHERE platform_user_id = %s AND organization_unit_id = %s AND status = 'active')",
                (user_id, TEST_UNIT, user_id, TEST_UNIT),
            )
