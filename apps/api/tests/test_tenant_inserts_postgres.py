# ruff: noqa: E501
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from tenant_fixtures import TEST_TENANT
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_capability_current_authority import authority_database as authority_database
from test_capability_runtime import capability_runtime_database as capability_runtime_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import CrossTenantReferenceError
from agent_platform_api.authorization.tenancy import TenantView, tenant_view
from agent_platform_api.business.domain import Blueprint, Metadata
from agent_platform_api.business.service import ModelingService
from agent_platform_api.capability.domain import CapabilityEvent, CapabilityKind
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository

pytestmark = pytest.mark.skipif(DSN is None, reason="isolated DB required")
OTHER = uuid4()


def _tenant(dsn: str, table: str, identity: object) -> object:
    with psycopg.connect(dsn) as connection:
        row = connection.execute(
            f"SELECT tenant_id FROM {table} WHERE id = %s", (identity,)
        ).fetchone()
    return None if row is None else row[0]


def test_business_creation_takes_the_view_tenant(modeling_database: str) -> None:
    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    blueprint = Blueprint(metadata=Metadata(name="Tenant business", purpose="Tenant"))
    with tenant_view(TenantView(frozenset({TEST_TENANT, OTHER}), OTHER)):
        created = service.create(blueprint, actor_id=actor.id, trace_id=uuid4())
    assert _tenant(modeling_database, "platform_business.businesses", created.id) == OTHER
    assert PostgresBusinessRepository(modeling_database).business_tenant(created.id) == OTHER


def test_source_and_capability_inserts_and_version_tenant_copy(
    capability_runtime_database: str,
) -> None:
    dsn = capability_runtime_database
    owner = IdentityService(PostgresIdentityRepository(dsn)).create_platform_user()
    integrations = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    repository = PostgresCapabilityRepository(dsn)
    registry = CapabilityRegistry(repository, None)  # type: ignore[arg-type]
    with tenant_view(TenantView(frozenset({TEST_TENANT, OTHER}), OTHER)):
        source = integrations.create_source(
            name="Tenant source", kind="rest", actor_id=owner.id, trace_id=uuid4()
        )
        detected = registry.detect(
            name="Tenant capability",
            kind=CapabilityKind.QUERY,
            source_id=source.id,
            actor_id=owner.id,
            trace_id=uuid4(),
        )
        capability = detected.model_copy(
            update={"id": uuid4(), "published_at": detected.created_at}
        )
        repository.save(
            capability,
            CapabilityEvent(
                id=uuid4(),
                capability_id=capability.id,
                version=1,
                operation="detected",
                actor_id=owner.id,
                trace_id=uuid4(),
                occurred_at=detected.created_at,
            ),
            None,
        )
    assert _tenant(dsn, "platform_integration.sources", source.id) == OTHER
    assert _tenant(dsn, "platform_capability.catalog", capability.id) == OTHER
    with tenant_view(TenantView(frozenset({TEST_TENANT, OTHER}), TEST_TENANT)):
        second = capability.model_copy(update={"version": 2})
        event = CapabilityEvent(
            id=uuid4(),
            capability_id=capability.id,
            version=2,
            operation="revised",
            actor_id=owner.id,
            trace_id=uuid4(),
            occurred_at=capability.created_at,
        )
        repository.save(second, event, None)
    with psycopg.connect(dsn) as connection:
        rows = connection.execute(
            "SELECT version, tenant_id FROM platform_capability.catalog WHERE id = %s ORDER BY version",
            (capability.id,),
        ).fetchall()
    assert rows == [(1, OTHER), (2, OTHER)]
    with tenant_view(TenantView(frozenset({TEST_TENANT}), TEST_TENANT)):
        assert [v.version for v in repository.versions(capability.id)] == [1, 2]
        assert capability.id not in {c.id for c in repository.list()}


def test_every_root_insert_statement_names_its_tenant() -> None:
    """Static proof for the repositories without a light Postgres fixture (agent, content asset, plugin, channel)."""
    base = Path(__file__).resolve().parents[1] / "agent_platform_api" / "persistence"
    roots = r"platform_(?:business\.businesses|agent\.agents|content\.asset|integration\.sources|capability\.catalog|plugins\.manifest|channel\.channel|egress\.policies|identity\.service_identities)\b"
    pattern = re.compile(
        r"INSERT INTO " + roots + r"(.*?)(?:\"\"\"|\"\s*\n\s*\"[^\"]*(?:VALUES)[^\"]*\")", re.S
    )
    statements = 0
    for path in base.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"INSERT INTO " + roots, text):
            statements += 1
            window = text[match.start() : match.start() + 420]
            assert "tenant_id" in window, f"{path.name}: INSERT without tenant_id"
    assert statements == 9 and pattern


def test_administrators_hold_all_tenants_and_ordinary_users_do_not(database: str) -> None:
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository
    from agent_platform_api.persistence.reference_tenants import PostgresReferenceTenants
    from agent_platform_api.tenancy_references import Guard

    identities = IdentityService(PostgresIdentityRepository(database))
    admin, ordinary = identities.create_platform_user(), identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://tenancy.example.test")
    identities.bind_identity(
        platform_user_id=admin.id, issuer="https://tenancy.example.test", subject="admin"
    )
    store = PostgresAccessRepository(database)
    store.bootstrap(admin.id, trusted_issuer="https://tenancy.example.test")
    snapshot = store.policy_snapshot()
    role_id = snapshot.policies[0].role_id
    environment = snapshot.policies[0].environment
    kept = tuple(replace(p, id=uuid4()) for p in snapshot.policies if p.role_id == role_id)
    store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role_id,
        (
            *kept,
            PermissionPolicy(
                uuid4(),
                role_id,
                PermissionDomain.PLATFORM,
                "access",
                "installation_admin",
                DecisionEffect.ALLOW,
                environment=environment,
            ),
        ),
        expected_version=snapshot.version,
        actor_id=admin.id,
    )
    port = PostgresReferenceTenants(database)
    assert port.holds_all_tenants(admin.id) is True
    assert port.holds_all_tenants(ordinary.id) is False
    Guard(port).persons(OTHER, {admin.id})
    with pytest.raises(CrossTenantReferenceError):
        Guard(port).persons(OTHER, {ordinary.id})
