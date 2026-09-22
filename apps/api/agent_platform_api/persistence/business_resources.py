from uuid import UUID

from psycopg.rows import dict_row

from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.resources import RegistryResource

from .connection import platform_connection

# Fixed platform-owned queries. Unsupported registries stay unavailable, not synthetic.
_QUERIES = {
    ResourceKind.ROLE: """SELECT id, name, updated_at, status = 'active' AS usable
                         FROM platform_role.business_roles""",
    ResourceKind.SERVICE: """SELECT id, name, updated_at, status = 'enabled' AS usable
                            FROM platform_identity.service_identities""",
}


class PostgresModelingResourceCatalog:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        statement = _QUERIES.get(kind)
        if statement is None:
            return ()
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            # Only the fixed internal statement is composed; user query is always bound.
            rows = connection.execute(
                statement + " WHERE position(lower(%s) in lower(name)) > 0 ORDER BY id LIMIT 100",
                (query,),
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
        statement = _QUERIES.get(kind)
        if statement is None:
            return None
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(statement + " WHERE id = %s", (resource_id,)).fetchone()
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
