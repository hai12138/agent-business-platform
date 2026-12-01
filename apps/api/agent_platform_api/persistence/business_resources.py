from typing import Any
from uuid import UUID

from psycopg.rows import dict_row

from agent_platform_api.authorization.tenancy import current_catalog_tenant
from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.resources import RegistryResource

from .connection import platform_connection
from .content_publication_reads import publication_relation

# Fixed platform-owned queries. Unsupported registries stay unavailable, not synthetic.
_QUERIES = {
    ResourceKind.ROLE: """SELECT id, name, updated_at, status = 'active' AS usable
                         FROM platform_role.business_roles""",
    ResourceKind.SERVICE: """SELECT id, name, updated_at, status = 'enabled' AS usable
                            FROM platform_identity.service_identities""",
}


def _coverage(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str) and item.strip())


def _knowledge(row: dict[str, Any]) -> RegistryResource:
    return RegistryResource(
        id=row["id"],
        kind=ResourceKind.KNOWLEDGE,
        name=row["name"],
        version=str(row["revision"]),
        usable=bool(row["usable"]),
        published=True,
        coverage=_coverage(row["coverage"]),
        validity_verified=True,
        access_verified=True,
    )


def _tenant_clause(kind: ResourceKind) -> str:
    """Pickers offer only the Business's own tenant; roles stay platform-shared."""
    return " AND (%s::uuid IS NULL OR tenant_id = %s)" if kind == ResourceKind.SERVICE else ""


def _tenant_parameters(kind: ResourceKind) -> tuple[UUID | None, ...]:
    tenant = current_catalog_tenant()
    return (tenant, tenant) if kind == ResourceKind.SERVICE else ()


class PostgresModelingResourceCatalog:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        if kind == ResourceKind.KNOWLEDGE:
            with platform_connection(self._dsn, row_factory=dict_row) as connection:
                publications = publication_relation(connection)
                if publications is None:
                    return ()
                rows = connection.execute(
                    "SELECT a.id, r.name, a.revision, p.coverage, NOT a.disabled AS usable "
                    "FROM platform_content.asset a "
                    "JOIN platform_content.asset_revision r "
                    "ON r.asset_id=a.id AND r.revision=a.revision "
                    "JOIN (" + publications + ") p "
                    "ON p.asset_id=a.id AND p.revision=a.revision "
                    "WHERE position(lower(%s) in lower(r.name)) > 0 "
                    "AND (%s::uuid IS NULL OR a.tenant_id = %s) "
                    "ORDER BY a.id LIMIT 100",
                    (query, current_catalog_tenant(), current_catalog_tenant()),
                ).fetchall()
            return tuple(_knowledge(row) for row in rows)
        statement = _QUERIES.get(kind)
        if statement is None:
            return ()
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            # Only the fixed internal statement is composed; user query is always bound.
            rows = connection.execute(
                statement
                + " WHERE position(lower(%s) in lower(name)) > 0"
                + _tenant_clause(kind)
                + " ORDER BY id LIMIT 100",
                (query, *_tenant_parameters(kind)),
            ).fetchall()
            return tuple(
                RegistryResource(
                    id=row["id"],
                    kind=kind,
                    name=row["name"],
                    version=row["updated_at"].isoformat(),
                    usable=row["usable"],
                )
                for row in rows
            )

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        if kind == ResourceKind.KNOWLEDGE:
            with platform_connection(self._dsn, row_factory=dict_row) as connection:
                publications = publication_relation(connection)
                if publications is None:
                    return None
                row = connection.execute(
                    "SELECT a.id, r.name, a.revision, p.coverage, NOT a.disabled AS usable "
                    "FROM platform_content.asset a "
                    "JOIN platform_content.asset_revision r "
                    "ON r.asset_id=a.id AND r.revision=a.revision "
                    "JOIN (" + publications + ") p "
                    "ON p.asset_id=a.id AND p.revision=a.revision "
                    "WHERE a.id=%s AND (%s::uuid IS NULL OR a.tenant_id = %s)",
                    (resource_id, current_catalog_tenant(), current_catalog_tenant()),
                ).fetchone()
            return None if row is None else _knowledge(row)
        statement = _QUERIES.get(kind)
        if statement is None:
            return None
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                statement + " WHERE id = %s" + _tenant_clause(kind),
                (resource_id, *_tenant_parameters(kind)),
            ).fetchone()
            return (
                None
                if row is None
                else RegistryResource(
                    id=row["id"],
                    kind=kind,
                    name=row["name"],
                    version=row["updated_at"].isoformat(),
                    usable=row["usable"],
                )
            )

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind != ResourceKind.KNOWLEDGE:
            value = self.get(kind, resource_id)
            return value if value is not None and value.version == version else None
        if (
            not version.isascii() or not version.isdecimal() or len(version) > 9
            or int(version) < 1 or str(int(version)) != version
        ):
            return None
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            publications = publication_relation(connection)
            if publications is None:
                return None
            row = connection.execute(
                "SELECT a.id, r.name, r.revision, p.coverage, "
                "(NOT a.disabled AND a.environment='TEST' "
                "AND EXISTS (SELECT 1 FROM platform_content.source s "
                "WHERE s.asset_id=a.id AND s.revision=r.revision) "
                "AND NOT EXISTS (SELECT 1 FROM platform_content.source s "
                "LEFT JOIN platform_content.file f ON f.id=s.file_id "
                "WHERE s.asset_id=a.id AND s.revision=r.revision "
                "AND (f.id IS NULL OR f.disabled OR f.environment<>'TEST' OR f.sha256<>s.sha256))) "
                "AS usable FROM platform_content.asset a "
                "JOIN platform_content.asset_revision r ON r.asset_id=a.id AND r.revision=%s "
                "JOIN (" + publications + ") p ON p.asset_id=a.id AND p.revision=r.revision "
                "WHERE a.id=%s", (int(version), resource_id),
            ).fetchone()
        return None if row is None else _knowledge(row)
