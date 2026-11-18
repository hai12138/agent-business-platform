"""Instance references with independent current Business and File authority."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition


class AttachFile(Definition):
    file_id: UUID
    purpose: str = Field(min_length=1, max_length=500)
    expected_instance_revision: int = Field(strict=True, ge=1)
    idempotency_key: UUID


class RemoveAttachment(Definition):
    expected_revision: int = Field(strict=True, ge=1)
    expected_instance_revision: int = Field(strict=True, ge=1)
    idempotency_key: UUID


class AttachmentRecord(Definition):
    id: UUID
    instance_id: UUID
    creator_id: UUID
    business_id: UUID
    business_version_id: UUID
    business_hash: str = Field(pattern="^[a-f0-9]{64}$")
    file_id: UUID
    file_sha256: str = Field(pattern="^[a-f0-9]{64}$")
    purpose: str
    revision: Literal[1, 2]
    state: Literal["attached", "removed"]
    created_at: datetime
    removed_at: datetime | None = None
    file_name: str | None = None
    media_type: str | None = None
    byte_length: int | None = None


class AttachmentPage(Definition):
    items: tuple[AttachmentRecord, ...]
    next_offset: int | None


class AttachmentReceipt(Definition):
    idempotency_key: UUID
    operation: Literal["attach", "remove"]
    instance_id: UUID
    attachment_id: UUID
    accepted_revision: Literal[1, 2]
    event_id: UUID
    created_at: datetime
