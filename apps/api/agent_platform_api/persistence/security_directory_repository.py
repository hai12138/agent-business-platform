from dataclasses import replace
from uuid import UUID

from psycopg.rows import class_row

from agent_platform_api.identity.domain import (
    BindingStatus,
    IdentityBinding,
    IdentityProvider,
    LifecycleStatus,
)
from agent_platform_api.organization.domain import (
    Organization,
    OrganizationStatus,
    OrganizationUnit,
)
from agent_platform_api.security_directory.service import Window

from .connection import platform_connection


class PostgresSecurityDirectoryRepository:
    """Only existing platform tables, on the authenticated transaction's connection."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def providers(self, limit: int, offset: int) -> tuple[IdentityProvider, ...]:
        Window(limit, offset)
        with platform_connection(self._dsn, row_factory=class_row(IdentityProvider)) as connection:
            return tuple(
                replace(row, status=LifecycleStatus(row.status))
                for row in connection.execute(
                    """SELECT id, name, issuer, status, created_at, updated_at
                   FROM platform_identity.identity_providers
                   ORDER BY id LIMIT %s OFFSET %s""",
                    (limit, offset),
                ).fetchall()
            )

    def human_bindings(self, user_id: UUID, limit: int, offset: int) -> tuple[IdentityBinding, ...]:
        Window(limit, offset)
        with platform_connection(self._dsn, row_factory=class_row(IdentityBinding)) as connection:
            return tuple(
                replace(row, status=BindingStatus(row.status))
                for row in connection.execute(
                    """SELECT id, platform_user_id, identity_provider_id, subject,
                          status, created_at, unbound_at
                   FROM platform_identity.identity_bindings WHERE platform_user_id = %s
                   ORDER BY id LIMIT %s OFFSET %s""",
                    (user_id, limit, offset),
                ).fetchall()
            )

    def organizations(self, limit: int, offset: int) -> tuple[Organization, ...]:
        Window(limit, offset)
        with platform_connection(self._dsn, row_factory=class_row(Organization)) as connection:
            return tuple(
                replace(row, status=OrganizationStatus(row.status))
                for row in connection.execute(
                    """SELECT id, name, code, status, created_at, updated_at
                   FROM platform_organization.organizations
                   ORDER BY id LIMIT %s OFFSET %s""",
                    (limit, offset),
                ).fetchall()
            )

    def root_units(
        self, organization_id: UUID, limit: int, offset: int
    ) -> tuple[OrganizationUnit, ...]:
        Window(limit, offset)
        with platform_connection(self._dsn, row_factory=class_row(OrganizationUnit)) as connection:
            return tuple(
                replace(row, status=OrganizationStatus(row.status))
                for row in connection.execute(
                    """SELECT id, organization_id, parent_id, name, code, status,
                          sort_order, created_at, updated_at
                   FROM platform_organization.organization_units
                   WHERE organization_id = %s AND parent_id IS NULL
                   ORDER BY id LIMIT %s OFFSET %s""",
                    (organization_id, limit, offset),
                ).fetchall()
            )
