from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from psycopg import errors
from psycopg.rows import class_row

from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.organization.domain import (
    Organization,
    OrganizationStatus,
    OrganizationUnit,
)
from agent_platform_api.security_maintenance.domain import (
    HumanProfile,
    MaintenanceConflictError,
    MaintenanceNotFoundError,
    MaintenanceValidationError,
    OrganizationMetadata,
    PersonOrganization,
    PersonRecord,
    ProfileRecord,
    UnitMetadata,
    label,
    revision,
    sort_order,
)

from .connection import platform_connection
from .visitor_filter import not_system_visitor

_ORGANIZATION_COLUMNS = "id, name, code, status, created_at, updated_at, revision"
_UNIT_COLUMNS = (
    "id, organization_id, parent_id, name, code, status, sort_order, "
    "created_at, updated_at, revision"
)
_PROFILE_COLUMNS = "platform_user_id, revision, name, username, phone, email, updated_at"


@dataclass(frozen=True)
class _ProfileRow:
    platform_user_id: UUID
    revision: int
    name: str | None
    username: str | None
    phone: str | None
    email: str | None
    updated_at: datetime | None

    def record(self) -> ProfileRecord:
        if self.revision == 0:
            return ProfileRecord(self.platform_user_id, 0, None, None)
        if self.name is None or self.username is None or self.phone is None:
            raise RuntimeError("invalid stored profile")
        return ProfileRecord(
            self.platform_user_id,
            self.revision,
            HumanProfile(self.name, self.username, self.phone, self.email),
            self.updated_at,
        )


@dataclass(frozen=True)
class _OrganizationRow(Organization):
    revision: int

    def record(self) -> OrganizationMetadata:
        return OrganizationMetadata(
            Organization(
                self.id,
                self.name,
                self.code,
                OrganizationStatus(self.status),
                self.created_at,
                self.updated_at,
            ),
            self.revision,
        )


@dataclass(frozen=True)
class _UnitRow(OrganizationUnit):
    revision: int

    def record(self) -> UnitMetadata:
        return UnitMetadata(
            OrganizationUnit(
                self.id,
                self.organization_id,
                self.parent_id,
                self.name,
                self.code,
                OrganizationStatus(self.status),
                self.sort_order,
                self.created_at,
                self.updated_at,
            ),
            self.revision,
        )


class PostgresSecurityMaintenanceRepository:
    """CAS, safe history and Outbox share the existing authenticated connection.

    The database owns increments, including legacy writes. No method changes
    identity bindings, lifecycle, hierarchy, roles or membership.
    """

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def get_profile(self, user_id: UUID) -> ProfileRecord:
        with platform_connection(self._dsn, row_factory=class_row(_ProfileRow)) as connection:
            row: _ProfileRow | None = connection.execute(
                """SELECT human.id AS platform_user_id, COALESCE(profile.revision, 0) AS revision,
                          profile.name, profile.username, profile.phone, profile.email,
                          profile.updated_at
                   FROM platform_identity.platform_users human
                   LEFT JOIN platform_identity.human_profiles profile
                       ON profile.platform_user_id = human.id WHERE human.id = %s""",
                (user_id,),
            ).fetchone()
            if row is None:
                raise MaintenanceNotFoundError("target not found")
            return row.record()

    def list_people(self) -> tuple[PersonRecord, ...]:
        with platform_connection(self._dsn) as connection:
            hidden = not_system_visitor(connection, "human.id")
            rows = connection.execute(
                f"""SELECT human.id, human.status, human.created_at,
                          COALESCE(profile.revision, 0) AS revision,
                          profile.name, profile.username, profile.phone, profile.email
                   FROM platform_identity.platform_users human
                   LEFT JOIN platform_identity.human_profiles profile
                       ON profile.platform_user_id = human.id
                   WHERE {hidden}
                   ORDER BY human.created_at DESC, human.id"""
            ).fetchall()
        return tuple(
            PersonRecord(
                platform_user_id=row[0],
                status=LifecycleStatus(row[1]),
                created_at=row[2],
                name=row[4] if row[3] else None,
                username=row[5] if row[3] else None,
                phone=row[6] if row[3] else None,
                email=row[7] if row[3] else None,
            )
            for row in rows
        )

    def member_ids(self, unit_id: UUID | None, include_descendants: bool) -> frozenset[UUID]:
        """People with an active, currently effective membership: anywhere (`unit_id` None) or in
        one unit, optionally including every descendant unit."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """WITH RECURSIVE scope(id) AS (
                       SELECT id FROM platform_organization.organization_units WHERE id = %(unit)s
                       UNION ALL
                       SELECT child.id FROM platform_organization.organization_units child
                       JOIN scope ON child.parent_id = scope.id WHERE %(descendants)s
                   )
                   SELECT DISTINCT membership.platform_user_id
                   FROM platform_organization.organization_memberships membership
                   WHERE membership.status = 'active'
                     AND membership.effective_from <= now()
                     AND (membership.effective_to IS NULL OR now() < membership.effective_to)
                     AND (%(unit)s::uuid IS NULL
                          OR membership.organization_unit_id IN (SELECT id FROM scope))""",
                {"unit": unit_id, "descendants": include_descendants},
            ).fetchall()
        return frozenset(row[0] for row in rows)

    def organization_member_ids(self, organization_id: UUID) -> frozenset[UUID]:
        """People with an active, currently effective membership in any unit of the organization."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT DISTINCT membership.platform_user_id
                   FROM platform_organization.organization_memberships membership
                   JOIN platform_organization.organization_units unit
                       ON unit.id = membership.organization_unit_id
                   WHERE unit.organization_id = %s
                     AND membership.status = 'active'
                     AND membership.effective_from <= now()
                     AND (membership.effective_to IS NULL OR now() < membership.effective_to)""",
                (organization_id,),
            ).fetchall()
        return frozenset(row[0] for row in rows)

    def list_people_organizations(
        self, user_ids: tuple[UUID, ...]
    ) -> dict[UUID, tuple[PersonOrganization, ...]]:
        if not user_ids:
            return {}
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT membership.platform_user_id, unit.id, unit.name,
                          organization.name, membership.is_primary
                   FROM platform_organization.organization_memberships membership
                   JOIN platform_organization.organization_units unit
                       ON unit.id = membership.organization_unit_id
                   JOIN platform_organization.organizations organization
                       ON organization.id = unit.organization_id
                   WHERE membership.platform_user_id = ANY(%s::uuid[])
                     AND membership.status = 'active'""",
                (list(user_ids),),
            ).fetchall()
        grouped: dict[UUID, list[PersonOrganization]] = {}
        for user_id, unit_id, unit_name, organization_name, is_primary in rows:
            grouped.setdefault(user_id, []).append(
                PersonOrganization(unit_id, unit_name, organization_name, is_primary)
            )
        return {
            user_id: tuple(
                sorted(
                    items,
                    key=lambda item: (
                        not item.is_primary,
                        item.unit_name,
                        str(item.organization_unit_id),
                    ),
                )
            )
            for user_id, items in grouped.items()
        }

    def put_profile(
        self, user_id: UUID, expected_revision: int, profile: HumanProfile
    ) -> ProfileRecord:
        revision(expected_revision, initial=True)
        profile = profile.validated()
        try:
            with platform_connection(self._dsn, exclusive=True) as connection:
                human = connection.execute(
                    "SELECT status FROM platform_identity.platform_users WHERE id = %s FOR UPDATE",
                    (user_id,),
                ).fetchone()
                if human is None:
                    raise MaintenanceNotFoundError("target not found")
                if human[0] != "enabled":
                    raise MaintenanceConflictError("target unavailable for editing")
                with connection.cursor(row_factory=class_row(_ProfileRow)) as cursor:
                    if expected_revision == 0:
                        row = cursor.execute(
                            """INSERT INTO platform_identity.human_profiles
                               (platform_user_id, name, username, phone, email)
                               VALUES (%s, %s, %s, %s, %s)
                               ON CONFLICT (platform_user_id) DO NOTHING RETURNING """
                            + _PROFILE_COLUMNS,
                            (user_id, profile.name, profile.username, profile.phone, profile.email),
                        ).fetchone()
                    else:
                        row = cursor.execute(
                            """UPDATE platform_identity.human_profiles
                               SET name = %s, username = %s, phone = %s, email = %s
                               WHERE platform_user_id = %s AND revision = %s RETURNING """
                            + _PROFILE_COLUMNS,
                            (
                                profile.name,
                                profile.username,
                                profile.phone,
                                profile.email,
                                user_id,
                                expected_revision,
                            ),
                        ).fetchone()
                    if row is None:
                        raise MaintenanceConflictError("metadata revision conflict")
                    return row.record()
        except errors.UniqueViolation:
            raise MaintenanceConflictError("metadata conflict") from None
        except errors.CheckViolation:
            raise MaintenanceValidationError("invalid metadata") from None

    def get_organization(self, organization_id: UUID) -> OrganizationMetadata | None:
        with platform_connection(self._dsn, row_factory=class_row(_OrganizationRow)) as connection:
            row: _OrganizationRow | None = connection.execute(
                "SELECT "
                + _ORGANIZATION_COLUMNS
                + " FROM platform_organization.organizations WHERE id = %s",
                (organization_id,),
            ).fetchone()
            return None if row is None else row.record()

    def put_organization(
        self, organization_id: UUID, expected_revision: int, name: str, code: str
    ) -> OrganizationMetadata:
        revision(expected_revision)
        name, code = label(name), label(code)
        try:
            with platform_connection(
                self._dsn, row_factory=class_row(_OrganizationRow)
            ) as connection:
                row: _OrganizationRow | None = connection.execute(
                    """UPDATE platform_organization.organizations
                       SET name = %s, code = %s, updated_at = clock_timestamp()
                       WHERE id = %s AND revision = %s RETURNING """
                    + _ORGANIZATION_COLUMNS,
                    (name, code, organization_id, expected_revision),
                ).fetchone()
                if row is None:
                    if self.get_organization(organization_id) is None:
                        raise MaintenanceNotFoundError("target not found")
                    raise MaintenanceConflictError("metadata revision conflict")
                return row.record()
        except errors.UniqueViolation:
            raise MaintenanceConflictError("metadata conflict") from None
        except errors.CheckViolation:
            raise MaintenanceValidationError("invalid metadata") from None

    def get_unit(self, unit_id: UUID) -> UnitMetadata | None:
        with platform_connection(self._dsn, row_factory=class_row(_UnitRow)) as connection:
            row: _UnitRow | None = connection.execute(
                "SELECT "
                + _UNIT_COLUMNS
                + " FROM platform_organization.organization_units WHERE id = %s",
                (unit_id,),
            ).fetchone()
            return None if row is None else row.record()

    def put_unit(
        self, unit_id: UUID, expected_revision: int, name: str, code: str, sort_order: int
    ) -> UnitMetadata:
        revision(expected_revision)
        name, code, order = label(name), label(code), _validated_sort_order(sort_order)
        try:
            with platform_connection(self._dsn, row_factory=class_row(_UnitRow)) as connection:
                row: _UnitRow | None = connection.execute(
                    """UPDATE platform_organization.organization_units
                       SET name = %s, code = %s, sort_order = %s, updated_at = clock_timestamp()
                       WHERE id = %s AND revision = %s RETURNING """
                    + _UNIT_COLUMNS,
                    (name, code, order, unit_id, expected_revision),
                ).fetchone()
                if row is None:
                    if self.get_unit(unit_id) is None:
                        raise MaintenanceNotFoundError("target not found")
                    raise MaintenanceConflictError("metadata revision conflict")
                return row.record()
        except errors.UniqueViolation:
            raise MaintenanceConflictError("metadata conflict") from None
        except errors.CheckViolation:
            raise MaintenanceValidationError("invalid metadata") from None


_validated_sort_order = sort_order
