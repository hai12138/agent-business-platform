from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection, errors
from psycopg.rows import dict_row

from agent_platform_api.authorization.errors import AccessConflictError
from agent_platform_api.authorization.machine import ServiceAssignment as ServiceAssignment
from agent_platform_api.authorization.machine import ServiceBinding as ServiceBinding
from agent_platform_api.identity.domain import BindingStatus
from agent_platform_api.role.domain import AssignmentStatus

from .connection import platform_connection


class PostgresMachineDirectory:
    """Explicit machine identity/assignment administration over platform-owned tables."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def bind(
        self, service_identity_id: UUID, issuer: str, subject: str, actor_id: UUID
    ) -> ServiceBinding:
        if not issuer.strip() or not subject.strip() or "\x00" in issuer or "\x00" in subject:
            raise AccessConflictError("invalid external machine identity")
        try:
            with platform_connection(self._dsn, row_factory=dict_row, exclusive=True) as connection:
                _require_enabled_service(connection, service_identity_id)
                provider = connection.execute(
                    """SELECT id FROM platform_identity.identity_providers
                       WHERE issuer = %s AND status = 'enabled' FOR SHARE""",
                    (issuer,),
                ).fetchone()
                if provider is None:
                    raise AccessConflictError("enabled identity provider required")
                binding_id = uuid4()
                row = connection.execute(
                    """INSERT INTO platform_access.service_identity_bindings
                       (id, service_identity_id, identity_provider_id, subject, status, created_at,
                        unbound_at)
                       VALUES (%s, %s, %s, %s, 'enabled', clock_timestamp(), NULL) RETURNING *""",
                    (binding_id, service_identity_id, provider["id"], subject),
                ).fetchone()
                assert row is not None
                _event(connection, "service_identity_bound", binding_id, actor_id)
                return _binding(row)
        except (errors.UniqueViolation, errors.ForeignKeyViolation, errors.CheckViolation) as error:
            raise AccessConflictError(
                "machine identity binding conflicts with current state"
            ) from error

    def list_bindings(self, service_id: UUID) -> tuple[ServiceBinding, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_access.service_identity_bindings
                   WHERE service_identity_id = %s ORDER BY created_at, id""",
                (service_id,),
            ).fetchall()
            return tuple(_binding(row) for row in rows)

    def unbind(self, binding_id: UUID, actor_id: UUID) -> ServiceBinding:
        with platform_connection(self._dsn, row_factory=dict_row, exclusive=True) as connection:
            row = connection.execute(
                "SELECT * FROM platform_access.service_identity_bindings WHERE id = %s FOR UPDATE",
                (binding_id,),
            ).fetchone()
            if row is None:
                raise AccessConflictError("machine identity binding not found")
            if row["status"] == "unbound":
                return _binding(row)
            if row["status"] != "enabled":
                raise AccessConflictError("machine binding state unavailable")
            updated = connection.execute(
                """UPDATE platform_access.service_identity_bindings
                   SET status = 'unbound', unbound_at = clock_timestamp()
                   WHERE id = %s RETURNING *""",
                (binding_id,),
            ).fetchone()
            assert updated is not None
            _event(connection, "service_identity_unbound", binding_id, actor_id)
            return _binding(updated)

    def assign_role(
        self, service_identity_id: UUID, role_id: UUID, actor_id: UUID
    ) -> ServiceAssignment:
        try:
            with platform_connection(self._dsn, row_factory=dict_row, exclusive=True) as connection:
                _require_enabled_service(connection, service_identity_id)
                role = connection.execute(
                    """SELECT id FROM platform_role.business_roles
                       WHERE id = %s AND status = 'active' FOR SHARE""",
                    (role_id,),
                ).fetchone()
                if role is None:
                    raise AccessConflictError("active Business Role required")
                assignment_id = uuid4()
                row = connection.execute(
                    """INSERT INTO platform_access.service_role_assignments
                       (id, service_identity_id, role_id, status, created_at, revoked_at)
                       VALUES (%s, %s, %s, 'active', clock_timestamp(), NULL) RETURNING *""",
                    (assignment_id, service_identity_id, role_id),
                ).fetchone()
                assert row is not None
                _event(connection, "service_role_assigned", assignment_id, actor_id)
                return _assignment(row)
        except (errors.UniqueViolation, errors.ForeignKeyViolation, errors.CheckViolation) as error:
            raise AccessConflictError(
                "machine role assignment conflicts with current state"
            ) from error

    def revoke_assignment(self, assignment_id: UUID, actor_id: UUID) -> ServiceAssignment:
        with platform_connection(self._dsn, row_factory=dict_row, exclusive=True) as connection:
            row = connection.execute(
                "SELECT * FROM platform_access.service_role_assignments WHERE id = %s FOR UPDATE",
                (assignment_id,),
            ).fetchone()
            if row is None:
                raise AccessConflictError("machine role assignment not found")
            if row["status"] == "disabled":
                return _assignment(row)
            if row["status"] != "active":
                raise AccessConflictError("machine role assignment state unavailable")
            updated = connection.execute(
                """UPDATE platform_access.service_role_assignments
                   SET status = 'disabled', revoked_at = clock_timestamp()
                   WHERE id = %s RETURNING *""",
                (assignment_id,),
            ).fetchone()
            assert updated is not None
            _event(connection, "service_role_revoked", assignment_id, actor_id)
            return _assignment(updated)

    def list_assignments(self, service_id: UUID) -> tuple[ServiceAssignment, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_access.service_role_assignments
                   WHERE service_identity_id = %s ORDER BY created_at, id""",
                (service_id,),
            ).fetchall()
            return tuple(_assignment(row) for row in rows)


def _require_enabled_service(connection: Connection[Any], service_id: UUID) -> None:
    row = connection.execute(
        """SELECT id FROM platform_identity.service_identities
           WHERE id = %s AND status = 'enabled' FOR SHARE""",
        (service_id,),
    ).fetchone()
    if row is None:
        raise AccessConflictError("enabled Service Identity required")


def _event(
    connection: Connection[Any], event_type: str, aggregate_id: UUID, actor_id: UUID
) -> None:
    state = connection.execute("SELECT policy_version FROM platform_access.state").fetchone()
    if state is None:
        raise AccessConflictError("access control state unavailable")
    connection.execute(
        """INSERT INTO platform_access.outbox
           (id, event_type, policy_version, actor_id, aggregate_id)
           VALUES (%s, %s, %s, %s, %s)""",
        (uuid4(), event_type, state["policy_version"], actor_id, aggregate_id),
    )


def _binding(row: dict[str, Any]) -> ServiceBinding:
    return ServiceBinding(
        id=row["id"],
        service_identity_id=row["service_identity_id"],
        identity_provider_id=row["identity_provider_id"],
        subject=row["subject"],
        status=BindingStatus(row["status"]),
        created_at=row["created_at"],
        unbound_at=row["unbound_at"],
    )


def _assignment(row: dict[str, Any]) -> ServiceAssignment:
    return ServiceAssignment(
        id=row["id"],
        service_identity_id=row["service_identity_id"],
        role_id=row["role_id"],
        status=AssignmentStatus(row["status"]),
        created_at=row["created_at"],
        revoked_at=row["revoked_at"],
    )
