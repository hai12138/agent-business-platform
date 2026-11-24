from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class LifecycleStatus(StrEnum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    DELETED = "deleted"


class BindingStatus(StrEnum):
    ENABLED = "enabled"
    UNBOUND = "unbound"


@dataclass(frozen=True, slots=True)
class PlatformUser:
    id: UUID
    status: LifecycleStatus
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ServiceIdentity:
    id: UUID
    name: str
    status: LifecycleStatus
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class IdentityProvider:
    id: UUID
    name: str
    issuer: str
    status: LifecycleStatus
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class IdentityBinding:
    id: UUID
    platform_user_id: UUID
    identity_provider_id: UUID
    subject: str
    status: BindingStatus
    created_at: datetime
    unbound_at: datetime | None
