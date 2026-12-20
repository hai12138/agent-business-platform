from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from psycopg.rows import tuple_row

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.tenancy_references import KINDS

from .access_facts import PostgresPrincipalDirectory
from .access_repository import PostgresAccessRepository
from .connection import platform_connection
from .tenant_resolver import PostgresTenantResolver

# kind -> statement over `id = ANY(%s)` returning (id, tenant_id); platform-scope egress rules
# have a NULL tenant (shared).
_STATEMENTS = {
    "data_source": "SELECT id, tenant_id FROM platform_integration.sources WHERE id = ANY(%s)",
    # data tables answer as 问数 datasets (CR-DATA-SPACES-20261221)
    "dataset": (
        "SELECT id, tenant_id FROM (SELECT id, tenant_id FROM platform_dataset.datasets"
        " UNION ALL SELECT id, tenant_id FROM platform_data_space.tables) d WHERE id = ANY(%s)"
    ),
    "enterprise_capability": (
        "SELECT DISTINCT id, tenant_id FROM platform_capability.catalog WHERE id = ANY(%s)"
    ),
    "service_identity": (
        "SELECT id, tenant_id FROM platform_identity.service_identities WHERE id = ANY(%s)"
    ),
    "knowledge_asset": "SELECT id, tenant_id FROM platform_content.asset WHERE id = ANY(%s)",
    "plugin_manifest": "SELECT id, tenant_id FROM platform_plugins.manifest WHERE id = ANY(%s)",
    "notification_channel": "SELECT id, tenant_id FROM platform_channel.channel WHERE id = ANY(%s)",
    "data_egress_policy": (
        "SELECT id, CASE WHEN payload->>'scope' = 'platform' THEN NULL ELSE tenant_id END "
        "FROM platform_egress.policies WHERE id = ANY(%s)"
    ),
    "business": "SELECT id, tenant_id FROM platform_business.businesses WHERE id = ANY(%s)",
    "publication": (
        "SELECT p.id, b.tenant_id FROM platform_publication.publications p "
        "JOIN platform_business.versions v ON v.id = p.business_version_id "
        "JOIN platform_business.businesses b ON b.id = v.business_id WHERE p.id = ANY(%s)"
    ),
    "agent": "SELECT id, tenant_id FROM platform_agent.agents WHERE id = ANY(%s)",
    "data_space": "SELECT id, tenant_id FROM platform_data_space.spaces WHERE id = ANY(%s)",
    "organization_unit": (
        "SELECT id, organization_id FROM platform_organization.organization_units "
        "WHERE id = ANY(%s)"
    ),
}


class PostgresReferenceTenants:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._people = PostgresTenantResolver(dsn)
        self._directory = PostgresPrincipalDirectory(dsn)
        self._access = PostgresAccessRepository(dsn)
        self._authorization = AuthorizationService(CasbinAuthorizationEngine())

    def tenants_of(self, kind: str, ids: Collection[UUID]) -> dict[UUID, UUID | None]:
        if kind not in KINDS:
            raise ValueError("unknown reference kind")
        if not ids:
            return {}
        with platform_connection(self._dsn, row_factory=tuple_row) as connection:
            rows = connection.execute(_STATEMENTS[kind], (list(ids),)).fetchall()
        return {row[0]: row[1] for row in rows}

    def person_tenants(self, user_id: UUID) -> tuple[UUID, ...]:
        return self._people.person_tenants(user_id)

    def holds_all_tenants(self, user_id: UUID) -> bool:
        """Same rule as AccessApplication: installation_admin allowed through the person's
        platform roles under the current policy snapshot and the installation's environment."""
        principal = self._directory.principal(Subject(user_id, SubjectKind.HUMAN))
        if not principal.enabled or not principal.facts_complete:
            return False
        environment, _issuer = self._access.trust_configuration()
        return self._authorization.holds_all_tenants(
            principal, self._access.policy_snapshot().policies, environment
        )
