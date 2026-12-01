# ruff: noqa: E501
from __future__ import annotations

import os
from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest

from agent_platform_api.authorization.errors import (
    CrossTenantReferenceError,
    TenantSelectionRequiredError,
)
from agent_platform_api.authorization.tenancy import TenantView, tenant_view
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.identity.domain import LifecycleStatus, ServiceIdentity
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.reference_tenants import PostgresReferenceTenants
from agent_platform_api.tenancy_references import Guard

MANAGES_TENANCY = True
TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set"),
]

STUBS = {
    "platform_business.businesses": "id uuid PRIMARY KEY",
    "platform_agent.agents": "id uuid PRIMARY KEY",
    "platform_content.asset": "id uuid PRIMARY KEY",
    "platform_integration.sources": "id uuid PRIMARY KEY",
    "platform_capability.catalog": "id uuid NOT NULL, version text NOT NULL",
    "platform_plugins.manifest": "id uuid PRIMARY KEY",
    "platform_channel.channel": "id uuid PRIMARY KEY",
    "platform_egress.policies": "id uuid PRIMARY KEY, revision int, payload jsonb",
    "platform_egress.outbox": "id uuid PRIMARY KEY, policy_id uuid, payload jsonb",
}


@pytest.fixture
def tenants() -> Iterator[tuple[object, object]]:
    assert TEST_DATABASE_URL is not None
    schemas = sorted({name.split(".")[0] for name in STUBS})
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
        for schema in schemas:
            c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            c.execute(f"CREATE SCHEMA {schema}")
        for table, columns in STUBS.items():
            c.execute(f"CREATE TABLE {table} ({columns})")
    MigrationRunner(TEST_DATABASE_URL).down()
    OrganizationMigrationRunner(TEST_DATABASE_URL).down()
    MigrationRunner(TEST_DATABASE_URL).up()
    OrganizationMigrationRunner(TEST_DATABASE_URL).up()
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
    one = orgs.create_organization(name="一", code="T1").id
    runner.up_resource_tenants()
    two = orgs.create_organization(name="二", code="T2").id
    runner.up_resource_tenant_defaults()
    try:
        yield one, two
    finally:
        runner.down_resource_tenant_defaults() if False else None
        runner.down_resource_tenants()
        for schema in schemas:
            with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
                c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        OrganizationMigrationRunner(TEST_DATABASE_URL).down()
        MigrationRunner(TEST_DATABASE_URL).down()


def _stored(table: str, identity: object) -> object:
    assert TEST_DATABASE_URL is not None
    with psycopg.connect(TEST_DATABASE_URL) as c:
        row = c.execute(f"SELECT tenant_id FROM {table} WHERE id = %s", (identity,)).fetchone()
    return None if row is None else row[0]


def test_service_identity_and_egress_writes_use_the_right_tenant(
    tenants: tuple[object, object],
) -> None:
    assert TEST_DATABASE_URL is not None
    one, two = tenants
    identities = PostgresIdentityRepository(TEST_DATABASE_URL)
    egress = PostgresEgressRepository(TEST_DATABASE_URL)
    business_one, business_two, source_one, source_two = uuid4(), uuid4(), uuid4(), uuid4()
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
        c.execute(
            "INSERT INTO platform_business.businesses (id, tenant_id) VALUES (%s,%s), (%s,%s)",
            (business_one, one, business_two, two),
        )
        c.execute(
            "INSERT INTO platform_integration.sources (id, tenant_id) VALUES (%s,%s), (%s,%s)",
            (source_one, one, source_two, two),
        )

    def service(name: str) -> ServiceIdentity:
        from datetime import UTC, datetime

        now = datetime.now(UTC)
        return ServiceIdentity(uuid4(), name, LifecycleStatus.ENABLED, now, now)

    created = service("ci-svc")
    with pytest.raises(TenantSelectionRequiredError):
        identities.add_service_identity(created)
    with tenant_view(TenantView(frozenset({one, two}), two)):
        identities.add_service_identity(created)
    assert _stored("platform_identity.service_identities", created.id) == two

    def policy(**changes: object) -> EgressPolicy:
        values: dict[str, object] = {
            "id": uuid4(),
            "revision": 1,
            "scope": "business",
            "business_id": business_one,
            "environment": "TEST",
            "destinations": (source_one,),
            "classifications": ("Public",),
        }
        return EgressPolicy(**(values | changes))  # type: ignore[arg-type]

    # business-scoped policy takes the business's tenant even under another selected tenant
    with tenant_view(TenantView(frozenset({one, two}), two)):
        scoped = policy()
        egress.save(scoped, expected=None, actor_id=uuid4(), trace_id=uuid4())
        assert _stored("platform_egress.policies", scoped.id) == one
        # a new revision keeps the tenant
        egress.save(
            scoped.model_copy(update={"revision": 2}),
            expected=1,
            actor_id=uuid4(),
            trace_id=uuid4(),
        )
        assert _stored("platform_egress.policies", scoped.id) == one
        # platform scope takes the creation tenant
        shared = policy(scope="platform", business_id=None, destinations=(source_two,))
        egress.save(shared, expected=None, actor_id=uuid4(), trace_id=uuid4())
        assert _stored("platform_egress.policies", shared.id) == two
        # destinations of another tenant are rejected
        with pytest.raises(CrossTenantReferenceError):
            egress.save(
                policy(destinations=(source_two,)),
                expected=None,
                actor_id=uuid4(),
                trace_id=uuid4(),
            )


def test_reference_tenants_cover_every_kind(tenants: tuple[object, object]) -> None:
    assert TEST_DATABASE_URL is not None
    one, two = tenants
    ids = {
        name: uuid4()
        for name in (
            "source",
            "asset",
            "plugin",
            "channel",
            "agent",
            "business",
            "capability",
            "egress",
            "egress_platform",
        )
    }
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
        for table, key in (
            ("platform_integration.sources", "source"),
            ("platform_content.asset", "asset"),
            ("platform_plugins.manifest", "plugin"),
            ("platform_channel.channel", "channel"),
            ("platform_agent.agents", "agent"),
            ("platform_business.businesses", "business"),
        ):
            c.execute(f"INSERT INTO {table} (id, tenant_id) VALUES (%s,%s)", (ids[key], two))
        c.execute(
            "INSERT INTO platform_capability.catalog (id, version, tenant_id) VALUES (%s,'1',%s), (%s,'2',%s)",
            (ids["capability"], two, ids["capability"], two),
        )
        c.execute(
            """INSERT INTO platform_egress.policies (id, revision, payload, tenant_id) VALUES (%s,1,'{"scope":"business"}',%s), (%s,1,'{"scope":"platform"}',%s)""",
            (ids["egress"], two, ids["egress_platform"], two),
        )
    port = PostgresReferenceTenants(TEST_DATABASE_URL)
    for kind, key in (
        ("data_source", "source"),
        ("knowledge_asset", "asset"),
        ("plugin_manifest", "plugin"),
        ("notification_channel", "channel"),
        ("agent", "agent"),
        ("business", "business"),
        ("enterprise_capability", "capability"),
        ("data_egress_policy", "egress"),
    ):
        assert port.tenants_of(kind, {ids[key], uuid4()}) == {ids[key]: two}, kind
    assert port.tenants_of("data_egress_policy", {ids["egress_platform"]}) == {
        ids["egress_platform"]: None
    }
    guard = Guard(port)
    guard.check(two, "data_source", {ids["source"]})
    with pytest.raises(CrossTenantReferenceError):
        guard.check(one, "data_source", {ids["source"]})
    guard.check(one, "data_egress_policy", {ids["egress_platform"]})


def test_publication_reference_query_matches_the_real_columns(
    tenants: tuple[object, object],
) -> None:
    assert TEST_DATABASE_URL is not None
    one, two = tenants
    business, version, publication = uuid4(), uuid4(), uuid4()
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
        c.execute("DROP SCHEMA IF EXISTS platform_publication CASCADE")
        c.execute("CREATE SCHEMA platform_publication")
        c.execute(
            "CREATE TABLE platform_publication.publications (id uuid PRIMARY KEY, candidate_id uuid, test_id uuid, digest text, test_state text, payload jsonb, published_by uuid, business_version_id uuid, capability_id uuid)"
        )
        c.execute(
            "CREATE TABLE platform_business.versions (id uuid PRIMARY KEY, business_id uuid, revision int, snapshot jsonb, hash text)"
        )
        c.execute(
            "INSERT INTO platform_business.businesses (id, tenant_id) VALUES (%s,%s)",
            (business, two),
        )
        c.execute(
            "INSERT INTO platform_business.versions (id, business_id) VALUES (%s,%s)",
            (version, business),
        )
        c.execute(
            "INSERT INTO platform_publication.publications (id, business_version_id) VALUES (%s,%s)",
            (publication, version),
        )
    port = PostgresReferenceTenants(TEST_DATABASE_URL)
    assert port.tenants_of("publication", {publication, uuid4()}) == {publication: two}
    with pytest.raises(CrossTenantReferenceError):
        Guard(port).check(one, "publication", {publication})
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
        c.execute("DROP SCHEMA platform_publication CASCADE")


def test_analyst_directory_is_scoped_to_one_tenant(tenants: tuple[object, object]) -> None:
    from agent_platform_api.identity.service import IdentityService
    from agent_platform_api.persistence.analyst_directory import PostgresAnalystDirectory

    assert TEST_DATABASE_URL is not None
    one, two = tenants
    orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
    identities = IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL))
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
        c.execute(
            "CREATE TABLE platform_identity.human_profiles (platform_user_id uuid PRIMARY KEY, revision int DEFAULT 1, name text, username text, phone text, email text, created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now())"
        )
    units, people = {}, {}
    for tenant, label in ((one, "one"), (two, "two")):
        unit = orgs.create_organization_unit(
            organization_id=tenant,
            parent_id=None,
            name=f"dept-{label}",
            code=f"d-{label}",
            sort_order=0,
        )  # type: ignore[arg-type]
        user = identities.create_platform_user()
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
            c.execute(
                "INSERT INTO platform_identity.human_profiles (platform_user_id, name, username, phone) VALUES (%s,%s,%s,%s)",
                (user.id, f"person-{label}", f"user-{label}", f"1{len(label)}0"),
            )
        orgs.add_membership(
            platform_user_id=user.id,
            organization_unit_id=unit.id,
            membership_type="employee",
            is_primary=True,
        )
        units[label], people[label] = unit.id, user.id
    directory = PostgresAnalystDirectory(TEST_DATABASE_URL)
    scoped = directory.catalog(one)  # type: ignore[arg-type]
    assert scoped is not None
    assert {u.id for u in scoped.units} == {units["one"]} and {p.id for p in scoped.people} == {
        people["one"]
    }
    everything = directory.catalog()
    assert everything is not None and {u.id for u in everything.units} == set(units.values())
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
        c.execute("DROP TABLE platform_identity.human_profiles")
