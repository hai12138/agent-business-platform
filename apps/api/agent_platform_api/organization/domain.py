from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class OrganizationStatus(StrEnum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    ARCHIVED = "archived"


class MembershipStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


@dataclass(frozen=True, slots=True)
class Organization:
    id: UUID
    name: str
    code: str
    status: OrganizationStatus
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class OrganizationUnit:
    id: UUID
    organization_id: UUID
    parent_id: UUID | None
    name: str
    code: str
    status: OrganizationStatus
    sort_order: int
    created_at: datetime
    updated_at: datetime
    leader_user_id: UUID | None = field(default=None, kw_only=True)


@dataclass(frozen=True, slots=True)
class OrganizationMembership:
    id: UUID
    platform_user_id: UUID
    organization_unit_id: UUID
    membership_type: str
    status: MembershipStatus
    is_primary: bool
    effective_from: datetime
    effective_to: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ExternalOrganizationBinding:
    id: UUID
    source: str
    external_id: str
    organization_id: UUID | None
    organization_unit_id: UUID | None
    created_at: datetime
