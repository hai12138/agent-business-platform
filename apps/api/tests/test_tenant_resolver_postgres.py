# ruff: noqa: E501
from __future__ import annotations

import os
from uuid import UUID, uuid4, uuid5

import psycopg
import pytest

from agent_platform_api.authorization.domain import PermissionDomain, ResourceFacts
from agent_platform_api.authorization.tenancy import UNRESOLVED
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.tenant_resolver import PostgresTenantResolver

MANAGES_TENANCY = True
TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set"),
]

STUBS = {
    "platform_business.businesses": "id uuid PRIMARY KEY",
    "platform_business.versions": "id uuid PRIMARY KEY, business_id uuid",
    "platform_agent.agents": "id uuid PRIMARY KEY",
    "platform_agent.versions": "id uuid PRIMARY KEY, agent_id uuid",
    "platform_content.asset": "id uuid PRIMARY KEY",
    "platform_integration.sources": "id uuid PRIMARY KEY",
    "platform_capability.catalog": "id uuid NOT NULL, version text NOT NULL",
    "platform_plugins.manifest": "id uuid PRIMARY KEY",
    "platform_channel.channel": "id uuid PRIMARY KEY",
    "platform_egress.policies": "id uuid PRIMARY KEY, revision int, payload jsonb",
    "platform_runtime.instances": "id uuid PRIMARY KEY, business_id uuid",
    "platform_access.service_identity_bindings": "id uuid PRIMARY KEY, service_identity_id uuid",
    "platform_access.service_role_assignments": "id uuid PRIMARY KEY, service_identity_id uuid",
    "platform_release.candidate": "id uuid PRIMARY KEY, agent_version_id uuid",
    "platform_release.deployment": "id uuid PRIMARY KEY, agent_id uuid",
    "platform_release.channel": "id uuid PRIMARY KEY, agent_id uuid",
}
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


def test_resolver_maps_every_tenant_owned_type_over_two_roots() -> None:
    assert TEST_DATABASE_URL is not None
    schemas = sorted({name.split(".")[0] for name in STUBS})
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
        for schema in schemas:
            connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            connection.execute(f"CREATE SCHEMA {schema}")
        for table, columns in STUBS.items():
            connection.execute(f"CREATE TABLE {table} ({columns})")
    MigrationRunner(TEST_DATABASE_URL).down()
    OrganizationMigrationRunner(TEST_DATABASE_URL).down()
    MigrationRunner(TEST_DATABASE_URL).up()
    OrganizationMigrationRunner(TEST_DATABASE_URL).up()
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
    first = orgs.create_organization(name="一", code="T1").id
    try:
        runner.up_resource_tenants()
        second = orgs.create_organization(name="二", code="T2").id
        ids = {
            name: uuid4()
            for name in (
                "business",
                "version",
                "agent",
                "agent_version",
                "asset",
                "source",
                "plugin",
                "channel",
                "egress",
                "egress_platform",
                "capability",
                "instance",
                "service",
                "binding",
                "assignment",
                "candidate",
                "deployment",
                "release_channel",
                "user",
                "user_none",
            )
        }
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
            c.execute(
                "INSERT INTO platform_business.businesses (id, tenant_id) VALUES (%s,%s)",
                (ids["business"], second),
            )
            c.execute(
                "INSERT INTO platform_business.versions VALUES (%s,%s)",
                (ids["version"], ids["business"]),
            )
            c.execute(
                "INSERT INTO platform_runtime.instances VALUES (%s,%s)",
                (ids["instance"], ids["business"]),
            )
            c.execute(
                "INSERT INTO platform_agent.agents (id, tenant_id) VALUES (%s,%s)",
                (ids["agent"], second),
            )
            c.execute(
                "INSERT INTO platform_agent.versions VALUES (%s,%s)",
                (ids["agent_version"], ids["agent"]),
            )
            c.execute(
                "INSERT INTO platform_release.candidate VALUES (%s,%s)",
                (ids["candidate"], ids["agent_version"]),
            )
            c.execute(
                "INSERT INTO platform_release.deployment VALUES (%s,%s)",
                (ids["deployment"], ids["agent"]),
            )
            c.execute(
                "INSERT INTO platform_release.channel VALUES (%s,%s)",
                (ids["release_channel"], ids["agent"]),
            )
            c.execute(
                "INSERT INTO platform_content.asset (id, tenant_id) VALUES (%s,%s)",
                (ids["asset"], second),
            )
            c.execute(
                "INSERT INTO platform_integration.sources (id, tenant_id) VALUES (%s,%s)",
                (ids["source"], second),
            )
            c.execute(
                "INSERT INTO platform_plugins.manifest (id, tenant_id) VALUES (%s,%s)",
                (ids["plugin"], second),
            )
            c.execute(
                "INSERT INTO platform_channel.channel (id, tenant_id) VALUES (%s,%s)",
                (ids["channel"], second),
            )
            c.execute(
                """INSERT INTO platform_egress.policies (id, revision, payload, tenant_id) VALUES (%s,1,'{"scope":"business"}',%s)""",
                (ids["egress"], second),
            )
            c.execute(
                """INSERT INTO platform_egress.policies (id, revision, payload, tenant_id) VALUES (%s,1,'{"scope":"platform"}',%s)""",
                (ids["egress_platform"], second),
            )
            c.execute(
                "INSERT INTO platform_capability.catalog (id, version, tenant_id) VALUES (%s,'3',%s)",
                (ids["capability"], second),
            )
            c.execute(
                "INSERT INTO platform_identity.service_identities (id, name, status, created_at, updated_at, tenant_id) VALUES (%s,'svc','enabled',now(),now(),%s)",
                (ids["service"], second),
            )
            c.execute(
                "INSERT INTO platform_access.service_identity_bindings VALUES (%s,%s)",
                (ids["binding"], ids["service"]),
            )
            c.execute(
                "INSERT INTO platform_access.service_role_assignments VALUES (%s,%s)",
                (ids["assignment"], ids["service"]),
            )
        resolver = PostgresTenantResolver(TEST_DATABASE_URL)

        def of(kind: str, identity: UUID | None, **extra: object) -> object:
            domain = (
                PermissionDomain.BUSINESS if extra.get("business_id") else PermissionDomain.PLATFORM
            )
            return resolver.tenant_of(ResourceFacts(kind, domain, identity, "TEST", **extra))  # type: ignore[arg-type]

        for kind, key in (
            ("business_definition", "business"),
            ("workflow_deployment", "business"),
            ("business_publication", "version"),
            ("runtime_test_instance", "instance"),
            ("agent_definition", "agent"),
            ("agent_test_runtime", "agent_version"),
            ("agent_release", "candidate"),
            ("agent_release", "deployment"),
            ("conversation_channel_binding", "release_channel"),
            ("knowledge_asset", "asset"),
            ("data_source", "source"),
            ("plugin_manifest", "plugin"),
            ("notification_channel", "channel"),
            ("data_egress_policy", "egress"),
            ("service_identity", "service"),
            ("service_identity_binding", "binding"),
            ("service_role_assignment", "assignment"),
        ):
            assert of(kind, ids[key]) == second, (kind, key)
        assert of("data_egress_policy", ids["egress_platform"]) is None
        assert (
            of("enterprise_capability", uuid5(ids["capability"], "enterprise-capability-version:3"))
            == second
        )
        assert of("enterprise_capability", uuid4()) == UNRESOLVED
        assert of("knowledge_asset", uuid4()) == UNRESOLVED
        assert (
            of(
                "business_capability",
                uuid4(),
                business_id=ids["business"],
                business_version_id=uuid4(),
            )
            == second
        )
        assert of("model_registry", uuid4()) is None
        assert of("platform_user", uuid4()) is None
        assert of("knowledge_asset", None) is None
        assert of("file", uuid4()) is None
        assert of("organization", first, organization_id=first) == first
        assert resolver.person_tenants(uuid4()) == ()
        from agent_platform_api.authorization.tenancy import TenantView, tenant_view
        from agent_platform_api.persistence.channel_repository import PostgresChannelRepository
        from agent_platform_api.persistence.plugin_repository import PostgresPluginRepository

        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
            c.execute(
                "INSERT INTO platform_channel.channel (id, tenant_id) VALUES (%s,%s)",
                (ids["release_channel"], first),
            )
            c.execute(
                "INSERT INTO platform_plugins.manifest (id, tenant_id) VALUES (%s,%s)",
                (ids["user"], first),
            )
        plugins, channels = (
            PostgresPluginRepository(TEST_DATABASE_URL),
            PostgresChannelRepository(TEST_DATABASE_URL),
        )
        assert set(plugins.ids(10, 0)) == {ids["plugin"], ids["user"]}
        with tenant_view(TenantView(frozenset({first, second}), first)):
            assert plugins.ids(10, 0) == (ids["user"],)
            assert channels.ids(10, 0) == (ids["release_channel"],)
        with tenant_view(TenantView(frozenset({first}), None)):
            assert plugins.ids(10, 0) == (ids["user"],)
        with tenant_view(TenantView(None, second)):
            assert plugins.ids(10, 0) == (ids["plugin"],)
    finally:
        runner.down_resource_tenants()
        for schema in schemas:
            with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
                c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        OrganizationMigrationRunner(TEST_DATABASE_URL).down()
        MigrationRunner(TEST_DATABASE_URL).down()


def test_every_filtered_list_method_runs_under_a_two_tenant_view(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Executes the real SQL of each changed list/search method against stub tables.

    Payload model validation is replaced by identity (stub rows hold ids, not full documents);
    the SQL, its placeholders and the tenant filter are the production ones.
    """
    from agent_platform_api.authorization.tenancy import TenantView, catalog_tenant, tenant_view
    from agent_platform_api.business.domain import ResourceKind
    from agent_platform_api.persistence import (
        agent_repository,
        business_resources,
        capability_repository,
        egress_repository,
        integration_repository,
    )
    from agent_platform_api.persistence.agent_repository import PostgresAgentRepository
    from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
    from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
    from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
    from agent_platform_api.persistence.content_repository import PostgresContentRepository
    from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
    from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
    from agent_platform_api.persistence.security_directory_repository import (
        PostgresSecurityDirectoryRepository,
    )
    from agent_platform_api.security_directory.projection import DirectoryTarget, IdProjection

    assert TEST_DATABASE_URL is not None
    stubs = {
        "platform_business.businesses": "id uuid PRIMARY KEY, created_at timestamptz DEFAULT now()",
        "platform_agent.agents": "id uuid PRIMARY KEY, payload jsonb DEFAULT '{}'",
        "platform_content.asset": "id uuid PRIMARY KEY, revision int DEFAULT 1, disabled boolean DEFAULT false, environment text DEFAULT 'TEST'",
        "platform_content.asset_revision": "asset_id uuid, revision int, name text",
        "platform_content.pub_stub": "asset_id uuid, revision int, coverage jsonb",
        "platform_integration.sources": "id uuid PRIMARY KEY, payload jsonb DEFAULT '{}'",
        "platform_capability.catalog": "id uuid NOT NULL, version text NOT NULL, payload jsonb DEFAULT '{}'",
        "platform_egress.policies": "id uuid PRIMARY KEY, revision int, payload jsonb",
        "platform_plugins.manifest": "id uuid PRIMARY KEY",
        "platform_channel.channel": "id uuid PRIMARY KEY",
        "platform_role.business_roles": "id uuid PRIMARY KEY, name text, updated_at timestamptz, status text",
    }
    schemas = sorted({name.split(".")[0] for name in stubs})
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
        for schema in schemas:
            connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            connection.execute(f"CREATE SCHEMA {schema}")
        for table, columns in stubs.items():
            connection.execute(f"CREATE TABLE {table} ({columns})")
    MigrationRunner(TEST_DATABASE_URL).down()
    OrganizationMigrationRunner(TEST_DATABASE_URL).down()
    MigrationRunner(TEST_DATABASE_URL).up()
    OrganizationMigrationRunner(TEST_DATABASE_URL).up()
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
    one = orgs.create_organization(name="一", code="T1").id
    try:
        runner.up_resource_tenants()
        two = orgs.create_organization(name="二", code="T2").id
        mine, theirs = uuid4(), uuid4()
        platform_policy = uuid4()
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
            for table in (
                "platform_business.businesses",
                "platform_agent.agents",
                "platform_content.asset",
                "platform_integration.sources",
            ):
                c.execute(
                    f"INSERT INTO {table} (id, tenant_id) VALUES (%s,%s), (%s,%s)",
                    (mine, one, theirs, two),
                )
            c.execute(
                "INSERT INTO platform_capability.catalog (id, version, tenant_id) VALUES (%s,'1',%s), (%s,'1',%s)",
                (mine, one, theirs, two),
            )
            c.execute(
                """INSERT INTO platform_egress.policies (id, revision, payload, tenant_id) VALUES (%s,1,'{"scope":"business"}',%s), (%s,1,'{"scope":"business"}',%s), (%s,1,'{"scope":"platform"}',%s)""",
                (mine, one, theirs, two, platform_policy, two),
            )
            c.execute(
                "INSERT INTO platform_content.asset_revision VALUES (%s,1,'a'), (%s,1,'b')",
                (mine, theirs),
            )
            c.execute(
                "INSERT INTO platform_content.pub_stub VALUES (%s,1,'[]'), (%s,1,'[]')",
                (mine, theirs),
            )
            for identity, tenant in ((mine, one), (theirs, two)):
                c.execute(
                    "INSERT INTO platform_identity.service_identities (id, name, status, created_at, updated_at, tenant_id) VALUES (%s,%s,'enabled',now(),now(),%s)",
                    (identity, f"svc-{identity}", tenant),
                )
        identity = lambda value: value  # noqa: E731
        monkeypatch.setattr(
            agent_repository.Agent, "model_validate", staticmethod(lambda payload: payload)
        )
        monkeypatch.setattr(
            integration_repository.DataSource,
            "model_validate",
            staticmethod(lambda payload: payload),
        )
        monkeypatch.setattr(
            capability_repository.Capability,
            "model_validate",
            staticmethod(lambda payload: payload),
        )
        monkeypatch.setattr(
            egress_repository.EgressPolicy, "model_validate", staticmethod(lambda payload: payload)
        )
        monkeypatch.setattr(
            business_resources,
            "publication_relation",
            lambda _connection: (
                "SELECT asset_id, revision, coverage FROM platform_content.pub_stub"
            ),
        )
        businesses = PostgresBusinessRepository(TEST_DATABASE_URL)
        monkeypatch.setattr(businesses, "get", identity)
        agents = PostgresAgentRepository(TEST_DATABASE_URL)
        content = PostgresContentRepository(TEST_DATABASE_URL)
        sources = PostgresIntegrationRepository(TEST_DATABASE_URL)
        capabilities = PostgresCapabilityRepository(TEST_DATABASE_URL)
        egress = PostgresEgressRepository(TEST_DATABASE_URL)
        directory = PostgresSecurityDirectoryRepository(TEST_DATABASE_URL)
        catalog = PostgresModelingResourceCatalog(TEST_DATABASE_URL)

        def listed() -> dict[str, set[object]]:
            projection = IdProjection(True, ())
            return {
                "businesses": set(businesses.list_businesses(10, 0)),
                "agents": len(agents.list_agents(10, 0)),
                "content": set(content.ids(10, 0)),
                "sources": len(sources.sources()),
                "capabilities": len(capabilities.list()),
                "egress": {row["scope"] for row in egress.visible_policies()},
                "services": {
                    row.id
                    for row in directory.read_page(
                        DirectoryTarget("service_identity"), projection, 10, 0
                    )
                },
                "organizations": {
                    row.id
                    for row in directory.read_page(
                        DirectoryTarget("organization"), projection, 10, 0
                    )
                },
            }

        with tenant_view(TenantView(None, None)):
            everything = listed()
            assert everything["businesses"] == {mine, theirs}
            assert everything["content"] == {mine, theirs}
            assert everything["services"] == {mine, theirs}
            assert everything["organizations"] == {one, two}
            assert everything["agents"] == everything["sources"] == everything["capabilities"] == 2
        with tenant_view(TenantView(frozenset({one, two}), one)):
            seen = listed()
            assert seen["businesses"] == {mine} and seen["content"] == {mine}
            assert seen["services"] == {mine} and seen["organizations"] == {one}
            assert seen["agents"] == seen["sources"] == seen["capabilities"] == 1
            assert seen["egress"] == {
                "business",
                "platform",
            }  # own rule + platform rule of another tenant
        with tenant_view(TenantView(frozenset({one, two}), two)):
            assert listed()["egress"] == {"business", "platform"}
        with tenant_view(TenantView(frozenset({one}), None)):
            seen = listed()
            assert seen["businesses"] == {mine} and seen["organizations"] == {one}
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
            c.execute(
                "INSERT INTO platform_role.business_roles VALUES (%s,'role',now(),'active')",
                (uuid4(),),
            )
        with catalog_tenant(one):
            assert {r.id for r in catalog.search(ResourceKind.SERVICE, "")} == {mine}
            assert catalog.get(ResourceKind.SERVICE, mine) is not None
            assert catalog.get(ResourceKind.SERVICE, theirs) is None
            assert {r.id for r in catalog.search(ResourceKind.KNOWLEDGE, "")} == {mine}
            assert catalog.get(ResourceKind.KNOWLEDGE, mine) is not None
            assert catalog.get(ResourceKind.KNOWLEDGE, theirs) is None
            assert {r.kind for r in catalog.search(ResourceKind.ROLE, "")} == {ResourceKind.ROLE}
        assert {r.id for r in catalog.search(ResourceKind.SERVICE, "")} == {mine, theirs}
    finally:
        runner.down_resource_tenants()
        for schema in schemas:
            with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
                c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        OrganizationMigrationRunner(TEST_DATABASE_URL).down()
        MigrationRunner(TEST_DATABASE_URL).down()


def test_person_tenants_follow_the_principal_tenant_rule() -> None:
    from datetime import UTC, datetime, timedelta

    from agent_platform_api.identity.service import IdentityService
    from agent_platform_api.organization.domain import OrganizationStatus
    from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

    assert TEST_DATABASE_URL is not None
    MigrationRunner(TEST_DATABASE_URL).down()
    OrganizationMigrationRunner(TEST_DATABASE_URL).down()
    MigrationRunner(TEST_DATABASE_URL).up()
    OrganizationMigrationRunner(TEST_DATABASE_URL).up()
    try:
        orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
        person = (
            IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL)).create_platform_user().id
        )
        roots = {}
        for code in ("live", "disabled", "ended", "future"):
            root = orgs.create_organization(name=code, code=code).id
            unit = orgs.create_organization_unit(
                organization_id=root, parent_id=None, name=code, code=code, sort_order=0
            ).id
            membership = orgs.add_membership(
                platform_user_id=person,
                organization_unit_id=unit,
                membership_type="employee",
                is_primary=code == "live",
            )
            roots[code] = (root, membership.id)
        orgs.set_organization_status(roots["disabled"][0], OrganizationStatus.DISABLED)
        orgs.end_membership(roots["ended"][1])
        now = datetime.now(UTC)
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as c:
            c.execute(
                "UPDATE platform_organization.organization_memberships SET effective_from = %s WHERE id = %s",
                (now + timedelta(days=1), roots["future"][1]),
            )
        resolver = PostgresTenantResolver(TEST_DATABASE_URL)
        assert resolver.person_tenants(person) == (roots["live"][0],)
        assert resolver.person_tenants(uuid4()) == ()
    finally:
        OrganizationMigrationRunner(TEST_DATABASE_URL).down()
        MigrationRunner(TEST_DATABASE_URL).down()
