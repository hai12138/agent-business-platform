from __future__ import annotations

from datetime import datetime
from typing import Any, NoReturn
from uuid import UUID

from psycopg import errors

from agent_platform_api.organization.domain import (
    ExternalOrganizationBinding,
    MembershipStatus,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
    OrganizationUnit,
)
from agent_platform_api.organization.errors import (
    MembershipNotActiveError,
    OrganizationConflictError,
    OrganizationHierarchyError,
    OrganizationNotFoundError,
    PrimaryMembershipChangedError,
)

from .connection import platform_connection

_MEMBERSHIP_COLUMNS = """
    id, platform_user_id, organization_unit_id, membership_type, status,
    is_primary, effective_from, effective_to, created_at, updated_at
"""
_MEMBERSHIP_SELECT = (
    "SELECT" + _MEMBERSHIP_COLUMNS + "FROM platform_organization.organization_memberships"
)
_MEMBERSHIP_INSERT = """
    INSERT INTO platform_organization.organization_memberships
        (id, platform_user_id, organization_unit_id, membership_type, status,
         is_primary, effective_from, effective_to, created_at, updated_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


class PostgresOrganizationRepository:
    """Psycopg adapter restricted to platform-owned organization and identity schemas."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._leader_column: str | None = None

    def add_organization(self, organization: Organization) -> Organization:
        try:
            with platform_connection(self._dsn) as connection:
                connection.execute(
                    """
                    INSERT INTO platform_organization.organizations
                        (id, name, code, status, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        organization.id,
                        organization.name,
                        organization.code,
                        organization.status.value,
                        organization.created_at,
                        organization.updated_at,
                    ),
                )
        except errors.UniqueViolation:
            self._raise_conflict("organization code already exists")
        return organization

    def get_organization(self, organization_id: UUID) -> Organization | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT id, name, code, status, created_at, updated_at
                FROM platform_organization.organizations
                WHERE id = %s
                """,
                (organization_id,),
            ).fetchone()
        return None if row is None else _organization(row)

    def update_organization(self, organization: Organization) -> Organization:
        with platform_connection(self._dsn) as connection:
            result = connection.execute(
                """
                UPDATE platform_organization.organizations
                SET name = %s, code = %s, status = %s, updated_at = %s
                WHERE id = %s
                """,
                (
                    organization.name,
                    organization.code,
                    organization.status.value,
                    organization.updated_at,
                    organization.id,
                ),
            )
            if result.rowcount != 1:
                raise OrganizationNotFoundError("organization not found")
        return organization

    def add_unit(self, unit: OrganizationUnit) -> OrganizationUnit:
        try:
            with platform_connection(self._dsn) as connection:
                connection.execute(
                    """
                    INSERT INTO platform_organization.organization_units
                        (
                            id,
                            organization_id,
                            parent_id,
                            name,
                            code,
                            status,
                            sort_order,
                            created_at,
                            updated_at
                        )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        unit.id,
                        unit.organization_id,
                        unit.parent_id,
                        unit.name,
                        unit.code,
                        unit.status.value,
                        unit.sort_order,
                        unit.created_at,
                        unit.updated_at,
                    ),
                )
        except errors.UniqueViolation:
            self._raise_conflict("organization unit code already exists")
        except errors.ForeignKeyViolation as error:
            raise OrganizationNotFoundError(
                "organization or parent organization unit not found"
            ) from error
        except errors.CheckViolation as error:
            raise OrganizationHierarchyError("invalid organization hierarchy") from error
        return unit

    def get_unit(self, unit_id: UUID) -> OrganizationUnit | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                self._q("""
                SELECT
                    id,
                    organization_id,
                    parent_id,
                    name,
                    code,
                    status,
                    sort_order,
                    created_at,
                    updated_at,
                    __LEADER__
                FROM platform_organization.organization_units
                WHERE id = %s
                """),
                (unit_id,),
            ).fetchone()
        return None if row is None else _unit(row)

    def _q(self, sql_text: str) -> str:
        """Selects the leader column when migration 0106 is present (older schemas read NULL)."""
        if self._leader_column is None:
            with platform_connection(self._dsn) as connection:
                row = connection.execute(
                    "SELECT EXISTS (SELECT 1 FROM pg_attribute WHERE "
                    "attrelid = 'platform_organization.organization_units'::regclass "
                    "AND attname = 'leader_user_id' AND NOT attisdropped)"
                ).fetchone()
            self._leader_column = "leader_user_id" if row and row[0] else "NULL::uuid"
        return sql_text.replace("__LEADER__", self._leader_column)

    def set_unit_leader(self, unit_id: UUID, leader_user_id: UUID | None) -> OrganizationUnit:
        try:
            with platform_connection(self._dsn) as connection:
                result = connection.execute(
                    "UPDATE platform_organization.organization_units "
                    "SET leader_user_id = %s, updated_at = now() WHERE id = %s",
                    (leader_user_id, unit_id),
                )
                if result.rowcount != 1:
                    raise OrganizationNotFoundError("organization unit not found")
        except errors.CheckViolation as error:
            raise OrganizationHierarchyError("unit leader must be an enabled person") from error
        unit = self.get_unit(unit_id)
        assert unit is not None
        return unit

    def update_unit(self, unit: OrganizationUnit) -> OrganizationUnit:
        try:
            with platform_connection(self._dsn) as connection:
                result = connection.execute(
                    """
                    UPDATE platform_organization.organization_units
                    SET
                        organization_id = %s,
                        parent_id = %s,
                        name = %s,
                        code = %s,
                        status = %s,
                        sort_order = %s,
                        updated_at = %s
                    WHERE id = %s
                    """,
                    (
                        unit.organization_id,
                        unit.parent_id,
                        unit.name,
                        unit.code,
                        unit.status.value,
                        unit.sort_order,
                        unit.updated_at,
                        unit.id,
                    ),
                )
                if result.rowcount != 1:
                    raise OrganizationNotFoundError("organization unit not found")
        except errors.UniqueViolation:
            self._raise_conflict("organization unit code already exists")
        except errors.ForeignKeyViolation as error:
            raise OrganizationHierarchyError("invalid organization parent") from error
        except errors.CheckViolation as error:
            raise OrganizationHierarchyError("invalid organization hierarchy") from error
        return unit

    def delete_unit(self, unit_id: UUID) -> None:
        try:
            with platform_connection(self._dsn) as connection:
                result = connection.execute(
                    """
                    DELETE FROM platform_organization.organization_units
                    WHERE id = %s
                    """,
                    (unit_id,),
                )
                if result.rowcount != 1:
                    raise OrganizationNotFoundError("organization unit not found")
        except errors.ForeignKeyViolation as error:
            raise OrganizationConflictError("organization unit is referenced") from error

    def list_units_for_organization(self, organization_id: UUID) -> tuple[OrganizationUnit, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                self._q("""
                SELECT id, organization_id, parent_id, name, code, status, sort_order,
                       created_at, updated_at, __LEADER__
                FROM platform_organization.organization_units
                WHERE organization_id = %s
                ORDER BY sort_order, code, id
                """),
                (organization_id,),
            ).fetchall()
        return tuple(_unit(row) for row in rows)

    def list_external_bindings_for_organization(
        self, organization_id: UUID
    ) -> tuple[ExternalOrganizationBinding, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """
                SELECT id, source, external_id, organization_id, organization_unit_id, created_at
                FROM platform_organization.external_organization_bindings
                WHERE organization_id = %s
                ORDER BY source, external_id, id
                """,
                (organization_id,),
            ).fetchall()
        return tuple(_external_binding(row) for row in rows)

    def delete_organization(self, organization_id: UUID) -> None:
        try:
            with platform_connection(self._dsn) as connection:
                result = connection.execute(
                    "DELETE FROM platform_organization.organizations WHERE id = %s",
                    (organization_id,),
                )
                if result.rowcount != 1:
                    raise OrganizationNotFoundError("organization not found")
        except errors.ForeignKeyViolation as error:
            raise OrganizationConflictError("organization is referenced") from error

    def list_child_units(self, parent_id: UUID) -> tuple[OrganizationUnit, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                self._q("""
                SELECT
                    id,
                    organization_id,
                    parent_id,
                    name,
                    code,
                    status,
                    sort_order,
                    created_at,
                    updated_at,
                    __LEADER__
                FROM platform_organization.organization_units
                WHERE parent_id = %s
                ORDER BY sort_order, code, id
                """),
                (parent_id,),
            ).fetchall()
        return tuple(_unit(row) for row in rows)

    def add_membership(self, membership: OrganizationMembership) -> OrganizationMembership:
        try:
            with platform_connection(self._dsn) as connection:
                connection.execute(
                    """
                    INSERT INTO platform_organization.organization_memberships
                        (
                            id,
                            platform_user_id,
                            organization_unit_id,
                            membership_type,
                            status,
                            is_primary,
                            effective_from,
                            effective_to,
                            created_at,
                            updated_at
                        )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        membership.id,
                        membership.platform_user_id,
                        membership.organization_unit_id,
                        membership.membership_type,
                        membership.status.value,
                        membership.is_primary,
                        membership.effective_from,
                        membership.effective_to,
                        membership.created_at,
                        membership.updated_at,
                    ),
                )
        except errors.UniqueViolation:
            self._raise_conflict("active or primary membership already exists")
        except errors.ForeignKeyViolation as error:
            raise OrganizationNotFoundError(
                "platform user or organization unit not found"
            ) from error
        except errors.CheckViolation as error:
            raise OrganizationConflictError(
                "active membership requires enabled organization unit"
            ) from error
        return membership

    def get_membership(self, membership_id: UUID) -> OrganizationMembership | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                _MEMBERSHIP_SELECT + " WHERE id = %s", (membership_id,)
            ).fetchone()
        return None if row is None else _membership(row)

    def end_membership(self, membership_id: UUID, now: datetime) -> OrganizationMembership:
        with platform_connection(self._dsn) as connection:
            self._lock_active(connection, membership_id)
            row = connection.execute(
                """
                UPDATE platform_organization.organization_memberships
                SET status = 'inactive', effective_to = %s, updated_at = %s
                WHERE id = %s
                RETURNING """
                + _MEMBERSHIP_COLUMNS,
                (now, now, membership_id),
            ).fetchone()
        assert row is not None
        return _membership(row)

    def transfer_membership(
        self, membership_id: UUID, replacement: OrganizationMembership, now: datetime
    ) -> OrganizationMembership:
        try:
            with platform_connection(self._dsn) as connection:
                self._lock_active(connection, membership_id)
                connection.execute(
                    """
                    UPDATE platform_organization.organization_memberships
                    SET status = 'inactive', effective_to = %s, updated_at = %s
                    WHERE id = %s
                    """,
                    (now, now, membership_id),
                )
                connection.execute(
                    _MEMBERSHIP_INSERT,
                    (
                        replacement.id,
                        replacement.platform_user_id,
                        replacement.organization_unit_id,
                        replacement.membership_type,
                        replacement.status.value,
                        replacement.is_primary,
                        replacement.effective_from,
                        replacement.effective_to,
                        replacement.created_at,
                        replacement.updated_at,
                    ),
                )
        except errors.UniqueViolation:
            self._raise_conflict("active or primary membership already exists")
        except errors.CheckViolation as error:
            raise OrganizationConflictError(
                "active membership requires enabled organization unit"
            ) from error
        return replacement

    def switch_primary_membership(
        self, membership_id: UUID, replaces_id: UUID | None, now: datetime
    ) -> OrganizationMembership:
        with platform_connection(self._dsn) as connection:
            target = self._lock_active(connection, membership_id)
            if target.is_primary:
                raise OrganizationConflictError("membership is already primary")
            rows = connection.execute(
                """
                SELECT id FROM platform_organization.organization_memberships
                WHERE platform_user_id = %s AND status = 'active' AND is_primary
                FOR UPDATE
                """,
                (target.platform_user_id,),
            ).fetchall()
            current = rows[0][0] if rows else None
            if current != replaces_id:
                raise PrimaryMembershipChangedError("primary membership changed")
            if current is not None:
                connection.execute(
                    """
                    UPDATE platform_organization.organization_memberships
                    SET is_primary = FALSE, updated_at = %s WHERE id = %s
                    """,
                    (now, current),
                )
            row = connection.execute(
                """
                UPDATE platform_organization.organization_memberships
                SET is_primary = TRUE, updated_at = %s
                WHERE id = %s
                RETURNING """
                + _MEMBERSHIP_COLUMNS,
                (now, membership_id),
            ).fetchone()
        assert row is not None
        return _membership(row)

    def _lock_active(self, connection: Any, membership_id: UUID) -> OrganizationMembership:
        row = connection.execute(
            _MEMBERSHIP_SELECT + " WHERE id = %s FOR UPDATE", (membership_id,)
        ).fetchone()
        if row is None:
            raise OrganizationNotFoundError("organization membership not found")
        membership = _membership(row)
        if membership.status is not MembershipStatus.ACTIVE:
            raise MembershipNotActiveError("membership is not active")
        return membership

    def list_memberships_for_user(
        self, platform_user_id: UUID
    ) -> tuple[OrganizationMembership, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """
                SELECT
                    id,
                    platform_user_id,
                    organization_unit_id,
                    membership_type,
                    status,
                    is_primary,
                    effective_from,
                    effective_to,
                    created_at,
                    updated_at
                FROM platform_organization.organization_memberships
                WHERE platform_user_id = %s
                ORDER BY created_at, id
                """,
                (platform_user_id,),
            ).fetchall()
        return tuple(_membership(row) for row in rows)

    def list_memberships_for_unit(
        self, organization_unit_id: UUID
    ) -> tuple[OrganizationMembership, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """
                SELECT
                    id,
                    platform_user_id,
                    organization_unit_id,
                    membership_type,
                    status,
                    is_primary,
                    effective_from,
                    effective_to,
                    created_at,
                    updated_at
                FROM platform_organization.organization_memberships
                WHERE organization_unit_id = %s
                ORDER BY created_at, id
                """,
                (organization_unit_id,),
            ).fetchall()
        return tuple(_membership(row) for row in rows)

    def get_active_primary_membership(
        self, platform_user_id: UUID
    ) -> OrganizationMembership | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT
                    id,
                    platform_user_id,
                    organization_unit_id,
                    membership_type,
                    status,
                    is_primary,
                    effective_from,
                    effective_to,
                    created_at,
                    updated_at
                FROM platform_organization.organization_memberships
                WHERE platform_user_id = %s
                  AND status = 'active'
                  AND is_primary
                """,
                (platform_user_id,),
            ).fetchone()
        return None if row is None else _membership(row)

    def add_external_binding(
        self, binding: ExternalOrganizationBinding
    ) -> ExternalOrganizationBinding:
        try:
            with platform_connection(self._dsn) as connection:
                connection.execute(
                    """
                    INSERT INTO platform_organization.external_organization_bindings
                        (
                            id,
                            source,
                            external_id,
                            organization_id,
                            organization_unit_id,
                            created_at
                        )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        binding.id,
                        binding.source,
                        binding.external_id,
                        binding.organization_id,
                        binding.organization_unit_id,
                        binding.created_at,
                    ),
                )
        except errors.UniqueViolation:
            self._raise_conflict("external organization binding already exists")
        except errors.ForeignKeyViolation as error:
            raise OrganizationNotFoundError("external binding target not found") from error
        except errors.CheckViolation as error:
            raise OrganizationConflictError("external binding target is invalid") from error
        return binding

    def get_external_binding(
        self, source: str, external_id: str
    ) -> ExternalOrganizationBinding | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT
                    id,
                    source,
                    external_id,
                    organization_id,
                    organization_unit_id,
                    created_at
                FROM platform_organization.external_organization_bindings
                WHERE source = %s AND external_id = %s
                """,
                (source, external_id),
            ).fetchone()
        return None if row is None else _external_binding(row)

    def list_external_bindings_for_unit(
        self, organization_unit_id: UUID
    ) -> tuple[ExternalOrganizationBinding, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """
                SELECT
                    id,
                    source,
                    external_id,
                    organization_id,
                    organization_unit_id,
                    created_at
                FROM platform_organization.external_organization_bindings
                WHERE organization_unit_id = %s
                ORDER BY source, external_id, id
                """,
                (organization_unit_id,),
            ).fetchall()
        return tuple(_external_binding(row) for row in rows)

    @staticmethod
    def _raise_conflict(message: str) -> NoReturn:
        raise OrganizationConflictError(message)


def _organization(row: tuple[object, ...]) -> Organization:
    return Organization(
        id=_uuid(row[0]),
        name=_string(row[1]),
        code=_string(row[2]),
        status=OrganizationStatus(_string(row[3])),
        created_at=_datetime(row[4]),
        updated_at=_datetime(row[5]),
    )


def _unit(row: tuple[object, ...]) -> OrganizationUnit:
    return OrganizationUnit(
        id=_uuid(row[0]),
        organization_id=_uuid(row[1]),
        parent_id=_optional_uuid(row[2]),
        name=_string(row[3]),
        code=_string(row[4]),
        status=OrganizationStatus(_string(row[5])),
        sort_order=_integer(row[6]),
        created_at=_datetime(row[7]),
        updated_at=_datetime(row[8]),
        leader_user_id=_optional_uuid(row[9]) if len(row) > 9 else None,
    )


def _membership(row: tuple[object, ...]) -> OrganizationMembership:
    return OrganizationMembership(
        id=_uuid(row[0]),
        platform_user_id=_uuid(row[1]),
        organization_unit_id=_uuid(row[2]),
        membership_type=_string(row[3]),
        status=MembershipStatus(_string(row[4])),
        is_primary=_boolean(row[5]),
        effective_from=_datetime(row[6]),
        effective_to=_optional_datetime(row[7]),
        created_at=_datetime(row[8]),
        updated_at=_datetime(row[9]),
    )


def _external_binding(row: tuple[object, ...]) -> ExternalOrganizationBinding:
    return ExternalOrganizationBinding(
        id=_uuid(row[0]),
        source=_string(row[1]),
        external_id=_string(row[2]),
        organization_id=_optional_uuid(row[3]),
        organization_unit_id=_optional_uuid(row[4]),
        created_at=_datetime(row[5]),
    )


def _uuid(value: object) -> UUID:
    if isinstance(value, UUID):
        return value
    raise TypeError("expected UUID from PostgreSQL")


def _optional_uuid(value: object) -> UUID | None:
    return None if value is None else _uuid(value)


def _string(value: object) -> str:
    if isinstance(value, str):
        return value
    raise TypeError("expected text from PostgreSQL")


def _integer(value: object) -> int:
    if isinstance(value, int):
        return value
    raise TypeError("expected integer from PostgreSQL")


def _boolean(value: object) -> bool:
    if isinstance(value, bool):
        return value
    raise TypeError("expected boolean from PostgreSQL")


def _datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    raise TypeError("expected timestamp from PostgreSQL")


def _optional_datetime(value: object) -> datetime | None:
    return None if value is None else _datetime(value)
