"""Organization directory reference data for the Analyst context; reads only, no grants."""

from uuid import UUID

from agent_platform_api.analyst.domain import CatalogPerson, CatalogUnit, DirectoryCatalog

from .connection import platform_connection

MAX_UNITS, MAX_PEOPLE = 500, 1000


class PostgresAnalystDirectory:
    """Enabled units and named enabled people. Contact details never leave this read."""

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def catalog(self, tenant: UUID | None = None) -> DirectoryCatalog | None:
        with platform_connection(self.dsn) as connection:
            # Probe the schema instead of failing inside a borrowed transaction: installations
            # without the organization directory (or before unit leaders) still build a context.
            columns = {
                (row[0], row[1])
                for row in connection.execute(
                    "SELECT table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema IN ('platform_organization', 'platform_identity')"
                ).fetchall()
            }
            required = {
                ("organization_units", "id"),
                ("organizations", "status"),
                ("organization_memberships", "organization_unit_id"),
                ("human_profiles", "username"),
            }
            if not required <= columns:
                return None
            leader = (
                "u.leader_user_id"
                if ("organization_units", "leader_user_id") in columns
                else "NULL::uuid"
            )
            units = connection.execute(
                "SELECT u.id, u.name, u.code, u.parent_id, " + leader + " "
                "FROM platform_organization.organization_units u "
                "JOIN platform_organization.organizations o ON o.id = u.organization_id "
                "WHERE u.status = 'enabled' AND o.status = 'enabled' "
                "AND (%s::uuid IS NULL OR o.id = %s) "
                "ORDER BY u.sort_order, u.name, u.id LIMIT %s",
                (tenant, tenant, MAX_UNITS),
            ).fetchall()
            people = connection.execute(
                "SELECT u.id, coalesce(nullif(p.name, ''), p.username) AS label, "
                "coalesce(array_agg(m.organization_unit_id ORDER BY m.is_primary DESC, "
                "m.organization_unit_id) FILTER (WHERE m.status = 'active'), '{}') "
                "FROM platform_identity.platform_users u "
                "JOIN platform_identity.human_profiles p ON p.platform_user_id = u.id "
                "LEFT JOIN platform_organization.organization_memberships m "
                "ON m.platform_user_id = u.id "
                "WHERE u.status = 'enabled' "
                "AND coalesce(nullif(p.name, ''), p.username) IS NOT NULL "
                "AND (%s::uuid IS NULL OR EXISTS ("
                "SELECT 1 FROM platform_organization.organization_memberships tm "
                "JOIN platform_organization.organization_units tu "
                "ON tu.id = tm.organization_unit_id "
                "WHERE tm.platform_user_id = u.id AND tm.status = 'active' "
                "AND tu.organization_id = %s)) "
                "GROUP BY u.id, p.name, p.username ORDER BY label, u.id LIMIT %s",
                (tenant, tenant, MAX_PEOPLE),
            ).fetchall()
        known = {row[0] for row in units}
        return DirectoryCatalog(
            units=tuple(
                CatalogUnit(
                    id=row[0],
                    name=row[1][:200],
                    code=(row[2] or "")[:200],
                    parent_id=row[3] if row[3] in known else None,
                    leader_user_id=row[4],
                )
                for row in units
            ),
            people=tuple(
                CatalogPerson(
                    id=row[0],
                    name=row[1][:200],
                    unit_ids=tuple(unit for unit in row[2] if unit in known)[:50],
                )
                for row in people
            ),
        )
