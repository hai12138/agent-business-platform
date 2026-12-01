from dataclasses import replace
from typing import Any
from uuid import UUID

from psycopg.rows import class_row

from agent_platform_api.authorization.tenancy import view_ids
from agent_platform_api.identity.domain import (
    BindingStatus,
    IdentityBinding,
    IdentityProvider,
    LifecycleStatus,
    ServiceIdentity,
)
from agent_platform_api.organization.domain import (
    Organization,
    OrganizationStatus,
    OrganizationUnit,
)
from agent_platform_api.security_directory.projection import DirectoryTarget, IdProjection
from agent_platform_api.security_directory.service import Window

from .connection import platform_connection


class PostgresSecurityDirectoryRepository:
    """Only existing platform tables, on the authenticated transaction's connection."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._leader: str | None = None

    def _leader_column(self) -> str:
        if self._leader is None:
            with platform_connection(self._dsn) as connection:
                row = connection.execute(
                    "SELECT EXISTS (SELECT 1 FROM pg_attribute WHERE "
                    "attrelid = 'platform_organization.organization_units'::regclass "
                    "AND attname = 'leader_user_id' AND NOT attisdropped)"
                ).fetchone()
            self._leader = "leader_user_id" if row and row[0] else "NULL::uuid"
        return self._leader

    def candidates(
        self, target: DirectoryTarget, exception_ids: tuple[UUID, ...]
    ) -> tuple[tuple[UUID, ...], UUID | None]:
        """At most E actual exception IDs and one actual representative outside E."""
        table, boundary, parameters = _scope(target)
        _validate_ids(exception_ids)
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                f"SELECT id FROM {table} WHERE {boundary} "
                "AND id = ANY(%s::uuid[]) ORDER BY id LIMIT 10000",
                (*parameters, list(exception_ids)),
            ).fetchall()
            representative = connection.execute(
                f"SELECT id FROM {table} WHERE {boundary} "
                "AND NOT (id = ANY(%s::uuid[])) ORDER BY id LIMIT 1",
                (*parameters, list(exception_ids)),
            ).fetchone()
            return tuple(row[0] for row in rows), (
                None if representative is None else representative[0]
            )

    def read_page(
        self, target: DirectoryTarget, projection: IdProjection, limit: int, offset: int
    ) -> tuple[
        IdentityProvider | IdentityBinding | Organization | OrganizationUnit | ServiceIdentity, ...
    ]:
        """LIMIT/OFFSET apply only after the exact, current authorization projection."""
        if type(limit) is not int or not 1 <= limit <= 101:
            raise ValueError("invalid directory internal limit")
        if type(offset) is not int or not 0 <= offset <= 10_000:
            raise ValueError("invalid directory authorized offset")
        if type(projection.default_allowed) is not bool:
            raise ValueError("invalid directory projection")
        _validate_ids(projection.exceptions)
        table, boundary, parameters = _scope(target)
        columns = {
            "service_identity": "id, name, status, created_at, updated_at",
            "identity_provider": "id, name, issuer, status, created_at, updated_at",
            "identity_binding": (
                "id, platform_user_id, identity_provider_id, subject, status, "
                "created_at, unbound_at"
            ),
            "organization": "id, name, code, status, created_at, updated_at",
            "organization_unit": (
                "id, organization_id, parent_id, name, code, status, sort_order, "
                "created_at, updated_at, " + self._leader_column() + " AS leader_user_id"
            ),
        }[target.resource]
        negation = "NOT " if projection.default_allowed else ""
        statement = (
            f"SELECT {columns} FROM {table} WHERE {boundary} "
            f"AND {negation}(id = ANY(%s::uuid[])) ORDER BY id LIMIT %s OFFSET %s"
        )
        arguments = (*parameters, list(projection.exceptions), limit, offset)
        if target.resource == "service_identity":
            with platform_connection(self._dsn, row_factory=class_row(ServiceIdentity)) as services:
                return tuple(
                    replace(row, status=LifecycleStatus(row.status))
                    for row in services.execute(statement, arguments).fetchall()
                )
        if target.resource == "identity_provider":
            with platform_connection(
                self._dsn, row_factory=class_row(IdentityProvider)
            ) as connection:
                return tuple(
                    replace(row, status=LifecycleStatus(row.status))
                    for row in connection.execute(statement, arguments).fetchall()
                )
        if target.resource == "identity_binding":
            with platform_connection(self._dsn, row_factory=class_row(IdentityBinding)) as bindings:
                return tuple(
                    replace(row, status=BindingStatus(row.status))
                    for row in bindings.execute(statement, arguments).fetchall()
                )
        if target.resource == "organization":
            with platform_connection(
                self._dsn, row_factory=class_row(Organization)
            ) as organizations:
                return tuple(
                    replace(row, status=OrganizationStatus(row.status))
                    for row in organizations.execute(statement, arguments).fetchall()
                )
        with platform_connection(self._dsn, row_factory=class_row(OrganizationUnit)) as units:
            return tuple(
                replace(row, status=OrganizationStatus(row.status))
                for row in units.execute(statement, arguments).fetchall()
            )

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
                          sort_order, created_at, updated_at, """
                    + self._leader_column()
                    + """ AS leader_user_id
                   FROM platform_organization.organization_units
                   WHERE organization_id = %s AND parent_id IS NULL
                   ORDER BY id LIMIT %s OFFSET %s""",
                    (organization_id, limit, offset),
                ).fetchall()
            )


def _validate_ids(ids: tuple[UUID, ...]) -> None:
    if (
        not isinstance(ids, tuple)
        or len(ids) > 10_000
        or any(not isinstance(identifier, UUID) for identifier in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("invalid directory exception identities")


def _scope(target: DirectoryTarget) -> tuple[str, str, tuple[Any, ...]]:
    if target.resource == "service_identity" and target.parent_id is None:
        return (
            "platform_identity.service_identities",
            "(%s::uuid[] IS NULL OR tenant_id = ANY(%s::uuid[]))",
            (view_ids(), view_ids()),
        )
    if target.resource == "identity_provider" and target.parent_id is None:
        return "platform_identity.identity_providers", "TRUE", ()
    if target.resource == "organization" and target.parent_id is None:
        return (
            "platform_organization.organizations",
            "(%s::uuid[] IS NULL OR id = ANY(%s::uuid[]))",
            (view_ids(), view_ids()),
        )
    if not isinstance(target.parent_id, UUID):
        raise ValueError("invalid directory parent boundary")
    if target.resource == "identity_binding":
        return "platform_identity.identity_bindings", "platform_user_id = %s", (target.parent_id,)
    if target.resource == "organization_unit":
        return (
            "platform_organization.organization_units",
            "organization_id = %s AND parent_id IS NULL",
            (target.parent_id,),
        )
    raise ValueError("invalid directory target")
