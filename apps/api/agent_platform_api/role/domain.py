from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class RoleStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


@dataclass(frozen=True, slots=True)
class RoleRecord:
    """Shared record shape, not a unified role aggregate or permission model."""

    id: UUID
    code: str
    name: str
    description: str
    status: RoleStatus
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class PlatformRole(RoleRecord):
    """Control Plane catalog entry; implies no Business permission."""


@dataclass(frozen=True, slots=True)
class BusinessRole(RoleRecord):
    """Enterprise-global catalog entry, never owned by a single Business."""


@dataclass(frozen=True, slots=True)
class RoleChange:
    """Pending local change record; no delivery or authorization claim."""

    id: UUID
    aggregate_type: str
    aggregate_id: UUID
    role_id: UUID
    platform_user_id: UUID | None
    event_type: str
    status: RoleStatus
    occurred_at: datetime


class AssignmentStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


@dataclass(frozen=True, slots=True)
class AssignmentRecord:
    id: UUID
    platform_user_id: UUID
    role_id: UUID
    status: AssignmentStatus
    created_at: datetime
    updated_at: datetime
    revoked_at: datetime | None


@dataclass(frozen=True, slots=True)
class PlatformRoleAssignment(AssignmentRecord):
    """Human Platform User assignment to a Platform Role only."""


@dataclass(frozen=True, slots=True)
class BusinessRoleAssignment(AssignmentRecord):
    """Human Platform User assignment to an enterprise-global Business Role only."""
