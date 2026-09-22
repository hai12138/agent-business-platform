from dataclasses import replace
from datetime import UTC, datetime
from threading import RLock
from typing import NoReturn
from uuid import UUID, uuid4

from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.errors import IdentityNotFoundError, PrincipalDisabledError
from agent_platform_api.identity.repository import IdentityRepository

from .domain import (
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
from .errors import RoleConflictError, RoleNotFoundError


class _InMemoryRoleRepository[R: RoleRecord, A: AssignmentRecord]:
    def __init__(
        self,
        identities: IdentityRepository,
        role_type: type[R],
        assignment_type: type[A],
        catalog: str,
    ) -> None:
        self._identities = identities
        self._role_type = role_type
        self._assignment_type = assignment_type
        self._assignments: dict[UUID, A] = {}
        self._roles: dict[UUID, R] = {}
        self._catalog = catalog
        self._events: list[RoleChange] = []
        self._lock = RLock()

    def add_role(self, role: R) -> R:
        with self._lock:
            if type(role) is not self._role_type:
                raise RoleConflictError("wrong role catalog")
            if role.id in self._roles or any(r.code == role.code for r in self._roles.values()):
                raise RoleConflictError("role code or id already exists")
            self._roles[role.id] = role
            self._events.append(
                RoleChange(
                    uuid4(),
                    self._catalog + "_role",
                    role.id,
                    role.id,
                    None,
                    "created",
                    role.status,
                    role.created_at,
                )
            )
        return role

    def get_role(self, role_id: UUID) -> R | None:
        return self._roles.get(role_id)

    def list_roles(self) -> tuple[R, ...]:
        return tuple(sorted(self._roles.values(), key=lambda role: (role.created_at, role.id)))

    def list_outbox_events(self) -> tuple[RoleChange, ...]:
        return tuple(self._events)

    def add_assignment(self, assignment: A) -> A:
        with self._lock:
            if type(assignment) is not self._assignment_type:
                raise RoleConflictError("wrong assignment catalog")
            if assignment.role_id not in self._roles:
                raise RoleNotFoundError("role not found in this catalog")
            if self._roles[assignment.role_id].status is not RoleStatus.ACTIVE:
                raise RoleConflictError("role is disabled")
            user = self._identities.get_platform_user(assignment.platform_user_id)
            if user is None:
                raise IdentityNotFoundError("human platform user not found")
            if user.status is not LifecycleStatus.ENABLED:
                raise PrincipalDisabledError("platform user is disabled")
            if assignment.id in self._assignments or any(
                a.role_id == assignment.role_id
                and a.platform_user_id == assignment.platform_user_id
                and a.status is AssignmentStatus.ACTIVE
                for a in self._assignments.values()
            ):
                raise RoleConflictError("active assignment already exists")
            self._assignments[assignment.id] = assignment
            self._record_assignment(assignment, "assigned")
            return assignment

    def revoke_assignment(self, role_id: UUID, assignment_id: UUID) -> A:
        with self._lock:
            assignment = self._assignments.get(assignment_id)
            if assignment is None or assignment.role_id != role_id:
                raise RoleNotFoundError("assignment not found in this catalog/role")
            if assignment.status is AssignmentStatus.DISABLED:
                return assignment
            now = datetime.now(UTC)
            revoked = replace(
                assignment,
                status=AssignmentStatus.DISABLED,
                updated_at=now,
                revoked_at=now,
            )
            self._assignments[assignment_id] = revoked
            self._record_assignment(revoked, "revoked")
            return revoked

    def list_assignments(self, role_id: UUID) -> tuple[A, ...]:
        return tuple(a for a in self._assignments.values() if a.role_id == role_id)

    def list_user_assignments(self, platform_user_id: UUID) -> tuple[A, ...]:
        return tuple(
            a for a in self._assignments.values() if a.platform_user_id == platform_user_id
        )

    def set_role_status(self, role_id: UUID, status: RoleStatus) -> R:
        with self._lock:
            role = self._roles.get(role_id)
            if role is None:
                raise RoleNotFoundError("role not found in this catalog")
            if role.status is status:
                return role
            changed = replace(role, status=status, updated_at=datetime.now(UTC))
            self._roles[role_id] = changed
            self._events.append(
                RoleChange(
                    uuid4(),
                    self._catalog + "_role",
                    role_id,
                    role_id,
                    None,
                    "lifecycle_changed",
                    status,
                    changed.updated_at,
                )
            )
            return changed

    def delete_role(self, role_id: UUID) -> NoReturn:
        if role_id not in self._roles:
            raise RoleNotFoundError("role not found in this catalog")
        raise RoleConflictError("physical role deletion is prohibited; disable instead")

    def _record_assignment(self, assignment: A, event_type: str) -> None:
        self._events.append(
            RoleChange(
                uuid4(),
                self._catalog + "_role_assignment",
                assignment.id,
                assignment.role_id,
                assignment.platform_user_id,
                event_type,
                RoleStatus(assignment.status.value),
                assignment.updated_at,
            )
        )


class InMemoryPlatformRoleRepository(_InMemoryRoleRepository[PlatformRole, PlatformRoleAssignment]):
    def __init__(self, identities: IdentityRepository) -> None:
        super().__init__(identities, PlatformRole, PlatformRoleAssignment, "platform")


class InMemoryBusinessRoleRepository(_InMemoryRoleRepository[BusinessRole, BusinessRoleAssignment]):
    def __init__(self, identities: IdentityRepository) -> None:
        super().__init__(identities, BusinessRole, BusinessRoleAssignment, "business")
