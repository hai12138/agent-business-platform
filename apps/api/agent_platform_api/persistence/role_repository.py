from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, NoReturn
from uuid import UUID

import psycopg
from psycopg import errors
from psycopg.rows import dict_row

from agent_platform_api.identity.errors import IdentityNotFoundError, PrincipalDisabledError
from agent_platform_api.role.domain import (
    AssignmentRecord,
    AssignmentStatus,
    BusinessRole,
    BusinessRoleAssignment,
    PlatformRole,
    PlatformRoleAssignment,
    RoleChange,
    RoleRecord,
    RoleStatus,
)
from agent_platform_api.role.errors import RoleConflictError, RoleNotFoundError, RoleValidationError

from .connection import platform_connection


@dataclass(frozen=True)
class _Queries:
    create: str
    get: str
    lock: str
    list: str
    lifecycle: str
    delete: str
    assign: str
    assignment_lock: str
    revoke: str
    assignments: str
    user_assignments: str


# Every statement is a static literal. Only values go through Psycopg parameter binding.
_PLATFORM = _Queries(
    """INSERT INTO platform_role.platform_roles
       (id, code, name, description, status, created_at, updated_at)
       VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *""",
    "SELECT * FROM platform_role.platform_roles WHERE id = %s",
    "SELECT * FROM platform_role.platform_roles WHERE id = %s FOR UPDATE",
    "SELECT * FROM platform_role.platform_roles ORDER BY created_at, id",
    """UPDATE platform_role.platform_roles SET status = %s, updated_at = clock_timestamp()
       WHERE id = %s RETURNING *""",
    "DELETE FROM platform_role.platform_roles WHERE id = %s",
    """INSERT INTO platform_role.platform_role_assignments
       (id, platform_user_id, role_id, status, created_at, updated_at, revoked_at)
       VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *""",
    """SELECT * FROM platform_role.platform_role_assignments
       WHERE role_id = %s AND id = %s FOR UPDATE""",
    """UPDATE platform_role.platform_role_assignments
       SET status = 'disabled', updated_at = statement_timestamp(),
           revoked_at = statement_timestamp()
       WHERE role_id = %s AND id = %s RETURNING *""",
    """SELECT * FROM platform_role.platform_role_assignments
       WHERE role_id = %s ORDER BY created_at, id""",
    """SELECT * FROM platform_role.platform_role_assignments
       WHERE platform_user_id = %s ORDER BY created_at, id""",
)
_BUSINESS = _Queries(
    """INSERT INTO platform_role.business_roles
       (id, code, name, description, status, created_at, updated_at)
       VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *""",
    "SELECT * FROM platform_role.business_roles WHERE id = %s",
    "SELECT * FROM platform_role.business_roles WHERE id = %s FOR UPDATE",
    "SELECT * FROM platform_role.business_roles ORDER BY created_at, id",
    """UPDATE platform_role.business_roles SET status = %s, updated_at = clock_timestamp()
       WHERE id = %s RETURNING *""",
    "DELETE FROM platform_role.business_roles WHERE id = %s",
    """INSERT INTO platform_role.business_role_assignments
       (id, platform_user_id, role_id, status, created_at, updated_at, revoked_at)
       VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *""",
    """SELECT * FROM platform_role.business_role_assignments
       WHERE role_id = %s AND id = %s FOR UPDATE""",
    """UPDATE platform_role.business_role_assignments
       SET status = 'disabled', updated_at = statement_timestamp(),
           revoked_at = statement_timestamp()
       WHERE role_id = %s AND id = %s RETURNING *""",
    """SELECT * FROM platform_role.business_role_assignments
       WHERE role_id = %s ORDER BY created_at, id""",
    """SELECT * FROM platform_role.business_role_assignments
       WHERE platform_user_id = %s ORDER BY created_at, id""",
)


class _PostgresRoleRepository[R: RoleRecord, A: AssignmentRecord]:
    """Atomic commands include trigger-owned Outbox inserts; no provider-private persistence."""

    def __init__(
        self,
        dsn: str,
        queries: _Queries,
        role_type: type[R],
        assignment_type: type[A],
        catalog: str,
    ) -> None:
        self._dsn, self._sql = dsn, queries
        self._role_type, self._assignment_type = role_type, assignment_type
        self._catalog = catalog
        self._security_writes = catalog == "platform"

    @contextmanager
    def _connection(
        self, *, exclusive: bool = False
    ) -> Iterator[psycopg.Connection[dict[str, Any]]]:
        try:
            with platform_connection(
                self._dsn, row_factory=dict_row, exclusive=exclusive
            ) as connection:
                yield connection
        except (errors.UniqueViolation, errors.CheckViolation) as error:
            raise RoleConflictError("role change conflicts with current state") from error
        except errors.ForeignKeyViolation as error:
            raise IdentityNotFoundError("human platform user not found") from error
        except (errors.StringDataRightTruncation, errors.NotNullViolation) as error:
            raise RoleValidationError("invalid role record") from error
        except psycopg.DatabaseError as error:
            if error.sqlstate == "P1001":
                raise PrincipalDisabledError("platform user is disabled") from error
            raise

    def add_role(self, role: R) -> R:
        if type(role) is not self._role_type:
            raise RoleConflictError("wrong role catalog")
        with self._connection(exclusive=self._security_writes) as connection:
            row = connection.execute(
                self._sql.create,
                (
                    role.id,
                    role.code,
                    role.name,
                    role.description,
                    role.status.value,
                    role.created_at,
                    role.updated_at,
                ),
            ).fetchone()
            assert row is not None
            return self._role(row)

    def get_role(self, role_id: UUID) -> R | None:
        with self._connection() as connection:
            row = connection.execute(self._sql.get, (role_id,)).fetchone()
            return None if row is None else self._role(row)

    def list_roles(self) -> tuple[R, ...]:
        with self._connection() as connection:
            return tuple(self._role(row) for row in connection.execute(self._sql.list).fetchall())

    def set_role_status(self, role_id: UUID, status: RoleStatus) -> R:
        with self._connection(exclusive=self._security_writes) as connection:
            row = connection.execute(self._sql.lock, (role_id,)).fetchone()
            if row is None:
                raise RoleNotFoundError("role not found in this catalog")
            role = self._role(row)
            if role.status is status:
                return role
            row = connection.execute(self._sql.lifecycle, (status.value, role_id)).fetchone()
            assert row is not None
            return self._role(row)

    def delete_role(self, role_id: UUID) -> NoReturn:
        with self._connection(exclusive=self._security_writes) as connection:
            if connection.execute(self._sql.get, (role_id,)).fetchone() is None:
                raise RoleNotFoundError("role not found in this catalog")
            # The database trigger rejects every ordinary role DELETE, even without assignments.
            connection.execute(self._sql.delete, (role_id,))
            # Fail closed and roll back even if a damaged schema has lost its protective trigger.
            raise RoleConflictError("physical role deletion is prohibited; disable instead")

    def add_assignment(self, assignment: A) -> A:
        if type(assignment) is not self._assignment_type:
            raise RoleConflictError("wrong assignment catalog")
        with self._connection(exclusive=self._security_writes) as connection:
            if connection.execute(self._sql.get, (assignment.role_id,)).fetchone() is None:
                raise RoleNotFoundError("role not found in this catalog")
            # Trigger checks current role/user eligibility with locks in this same transaction.
            row = connection.execute(
                self._sql.assign,
                (
                    assignment.id,
                    assignment.platform_user_id,
                    assignment.role_id,
                    assignment.status.value,
                    assignment.created_at,
                    assignment.updated_at,
                    assignment.revoked_at,
                ),
            ).fetchone()
            assert row is not None
            return self._assignment(row)

    def revoke_assignment(self, role_id: UUID, assignment_id: UUID) -> A:
        with self._connection(exclusive=self._security_writes) as connection:
            row = connection.execute(self._sql.assignment_lock, (role_id, assignment_id)).fetchone()
            if row is None:
                raise RoleNotFoundError("assignment not found in this catalog/role")
            assignment = self._assignment(row)
            if assignment.status is AssignmentStatus.DISABLED:
                return assignment
            row = connection.execute(self._sql.revoke, (role_id, assignment_id)).fetchone()
            assert row is not None
            return self._assignment(row)

    def list_assignments(self, role_id: UUID) -> tuple[A, ...]:
        with self._connection() as connection:
            return tuple(
                self._assignment(row)
                for row in connection.execute(
                    self._sql.assignments,
                    (role_id,),
                ).fetchall()
            )

    def list_user_assignments(self, platform_user_id: UUID) -> tuple[A, ...]:
        with self._connection() as connection:
            return tuple(
                self._assignment(row)
                for row in connection.execute(
                    self._sql.user_assignments,
                    (platform_user_id,),
                ).fetchall()
            )

    def list_outbox_events(self) -> tuple[RoleChange, ...]:
        """Diagnostic readback only; all records remain pending. Not a dispatch cursor."""
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT * FROM platform_role.outbox WHERE aggregate_type IN (%s, %s)
                   ORDER BY occurred_at, id""",
                (self._catalog + "_role", self._catalog + "_role_assignment"),
            ).fetchall()
            return tuple(
                RoleChange(
                    row["id"],
                    row["aggregate_type"],
                    row["aggregate_id"],
                    row["role_id"],
                    row["platform_user_id"],
                    row["event_type"],
                    RoleStatus(row["status"]),
                    row["occurred_at"],
                )
                for row in rows
            )

    def _role(self, row: dict[str, Any]) -> R:
        return self._role_type(
            row["id"],
            row["code"],
            row["name"],
            row["description"],
            RoleStatus(row["status"]),
            row["created_at"],
            row["updated_at"],
        )

    def _assignment(self, row: dict[str, Any]) -> A:
        return self._assignment_type(
            row["id"],
            row["platform_user_id"],
            row["role_id"],
            AssignmentStatus(row["status"]),
            row["created_at"],
            row["updated_at"],
            row["revoked_at"],
        )


class PostgresPlatformRoleRepository(_PostgresRoleRepository[PlatformRole, PlatformRoleAssignment]):
    def __init__(self, dsn: str) -> None:
        super().__init__(dsn, _PLATFORM, PlatformRole, PlatformRoleAssignment, "platform")


class PostgresBusinessRoleRepository(_PostgresRoleRepository[BusinessRole, BusinessRoleAssignment]):
    def __init__(self, dsn: str) -> None:
        super().__init__(dsn, _BUSINESS, BusinessRole, BusinessRoleAssignment, "business")
