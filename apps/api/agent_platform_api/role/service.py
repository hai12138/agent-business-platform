from datetime import UTC, datetime
from typing import NoReturn
from uuid import UUID, uuid4

from .domain import (
    AssignmentRecord,
    AssignmentStatus,
    BusinessRole,
    BusinessRoleAssignment,
    PlatformRole,
    PlatformRoleAssignment,
    RoleRecord,
    RoleStatus,
)
from .errors import RoleNotFoundError, RoleValidationError
from .repository import RoleRepository


class _RoleService[R: RoleRecord, A: AssignmentRecord]:
    def __init__(
        self, repository: RoleRepository[R, A], role_type: type[R], assignment_type: type[A]
    ) -> None:
        self._repository = repository
        self._role_type = role_type
        self._assignment_type = assignment_type

    def create_role(self, *, code: str, name: str, description: str = "") -> R:
        code, name = code.strip(), name.strip()
        if (
            not code
            or len(code) > 128
            or not name
            or len(name) > 200
            or len(description) > 2000
            or any("\x00" in value for value in (code, name, description))
        ):
            raise RoleValidationError("invalid role metadata")
        now = datetime.now(UTC)
        return self._repository.add_role(
            self._role_type(uuid4(), code, name, description, RoleStatus.ACTIVE, now, now)
        )

    def get_role(self, role_id: UUID) -> R:
        role = self._repository.get_role(role_id)
        if role is None:
            raise RoleNotFoundError("role not found in this catalog")
        return role

    def list_roles(self) -> tuple[R, ...]:
        return self._repository.list_roles()

    def set_role_status(self, role_id: UUID, status: RoleStatus) -> R:
        if not isinstance(status, RoleStatus):
            raise RoleValidationError("unknown role lifecycle")
        return self._repository.set_role_status(role_id, status)

    def delete_role(self, role_id: UUID) -> NoReturn:
        self._repository.delete_role(role_id)

    def assign_user(self, role_id: UUID, platform_user_id: UUID) -> A:
        now = datetime.now(UTC)
        return self._repository.add_assignment(
            self._assignment_type(
                uuid4(),
                platform_user_id,
                role_id,
                AssignmentStatus.ACTIVE,
                now,
                now,
                None,
            )
        )

    def revoke_assignment(self, role_id: UUID, assignment_id: UUID) -> A:
        return self._repository.revoke_assignment(role_id, assignment_id)

    def list_assignments(self, role_id: UUID) -> tuple[A, ...]:
        self.get_role(role_id)
        return self._repository.list_assignments(role_id)

    def list_user_assignments(self, platform_user_id: UUID) -> tuple[A, ...]:
        return self._repository.list_user_assignments(platform_user_id)

    def list_user_roles(self, platform_user_id: UUID) -> tuple[R, ...]:
        """Catalog facts for active assignments, NOT effective permissions."""
        return tuple(
            self.get_role(a.role_id)
            for a in self._repository.list_user_assignments(platform_user_id)
            if a.status is AssignmentStatus.ACTIVE
        )


class PlatformRoleService(_RoleService[PlatformRole, PlatformRoleAssignment]):
    def __init__(self, repository: RoleRepository[PlatformRole, PlatformRoleAssignment]) -> None:
        super().__init__(repository, PlatformRole, PlatformRoleAssignment)


class BusinessRoleService(_RoleService[BusinessRole, BusinessRoleAssignment]):
    def __init__(self, repository: RoleRepository[BusinessRole, BusinessRoleAssignment]) -> None:
        super().__init__(repository, BusinessRole, BusinessRoleAssignment)
