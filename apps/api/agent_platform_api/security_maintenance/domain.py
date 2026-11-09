import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.organization.domain import Organization, OrganizationUnit

MAX_REVISION = 1_000_000_000


class MaintenanceValidationError(ValueError):
    """Bounded input failure; never include a submitted contact value."""


class MaintenanceConflictError(ValueError):
    """Stale revision, duplicate alias/code or a disabled Human target."""


class MaintenanceNotFoundError(ValueError):
    pass


def revision(value: int, *, initial: bool = False) -> int:
    if type(value) is not int or not (0 if initial else 1) <= value < MAX_REVISION:
        raise MaintenanceValidationError("invalid revision")
    return value


def label(value: str) -> str:
    if not isinstance(value, str):
        raise MaintenanceValidationError("invalid metadata")
    value = value.strip()
    if not 1 <= len(value) <= 128 or any(
        ord(character) < 32 or ord(character) == 127 for character in value
    ):
        raise MaintenanceValidationError("invalid metadata")
    return value


@dataclass(frozen=True, slots=True)
class HumanProfile:
    name: str
    username: str
    phone: str
    email: str | None

    def validated(self) -> "HumanProfile":
        name, username = label(self.name), label(self.username)
        if not isinstance(self.phone, str):
            raise MaintenanceValidationError("invalid contact metadata")
        phone = self.phone.strip()
        if re.fullmatch(r"\+?[0-9]{7,15}", phone) is None:
            raise MaintenanceValidationError("invalid contact metadata")
        email = self.email
        if email is not None:
            if not isinstance(email, str):
                raise MaintenanceValidationError("invalid contact metadata")
            email = email.strip()
            # Contact syntax only: no DNS, ownership, login or deliverability inference.
            if (
                len(email) > 254
                or any(ord(character) < 32 or ord(character) == 127 for character in email)
                or re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email) is None
            ):
                raise MaintenanceValidationError("invalid contact metadata")
        return HumanProfile(name, username, phone, email)


@dataclass(frozen=True, slots=True)
class ProfileRecord:
    platform_user_id: UUID
    revision: int
    profile: HumanProfile | None
    updated_at: datetime | None


@dataclass(frozen=True, slots=True)
class PersonRecord:
    """One platform Human left-joined with its current profile fields."""

    platform_user_id: UUID
    status: LifecycleStatus
    created_at: datetime
    name: str | None
    username: str | None
    phone: str | None
    email: str | None


@dataclass(frozen=True, slots=True)
class PersonOrganization:
    """One active membership's unit and owning organization display names."""

    organization_unit_id: UUID
    unit_name: str
    organization_name: str
    is_primary: bool


@dataclass(frozen=True, slots=True)
class OrganizationMetadata:
    record: Organization
    revision: int


@dataclass(frozen=True, slots=True)
class UnitMetadata:
    record: OrganizationUnit
    revision: int


def sort_order(value: int) -> int:
    if type(value) is not int or not -(2**31) <= value < 2**31:
        raise MaintenanceValidationError("invalid sort order")
    return value
