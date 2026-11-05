"""Local notification control and read records; no external delivery semantics."""

from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from agent_platform_api.business.domain import Definition
from agent_platform_api.plugins.domain import canonical

from .domain import NotificationActivation, NotificationIntent, NotificationOccurrence


class RuntimeControl(Definition):
    id: UUID
    activation_id: UUID
    revision: int = Field(strict=True, ge=1)
    enabled: bool
    actor_id: UUID
    trace_id: UUID
    idempotency_key: UUID
    request_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    reason: str = Field(min_length=1, max_length=2000)
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class ChangeRuntimeControl(Definition):
    expected_revision: int = Field(strict=True, ge=1)
    enabled: bool = Field(strict=True)
    reason: str = Field(min_length=1, max_length=2000)
    idempotency_key: UUID


class NotificationRead(Definition):
    id: UUID
    intent_id: UUID
    actor_id: UUID
    trace_id: UUID
    idempotency_key: UUID
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class RuntimeView(Definition):
    activation: NotificationActivation
    control: RuntimeControl


class InboxItem(Definition):
    intent: NotificationIntent
    occurrence: NotificationOccurrence
    business_name: str
    node_name: str
    outcome: str | None
    read: NotificationRead | None
    transport: Literal["platform_inbox"] = "platform_inbox"
    external_delivery: Literal[False] = False


def seal[Sealed: Definition](kind: type[Sealed], /, **values: object) -> Sealed:
    draft = kind.model_validate({**values, "integrity_hash": "0" * 64})
    payload = draft.model_dump(mode="json", exclude={"integrity_hash"})
    return kind.model_validate(
        {**payload, "integrity_hash": sha256(canonical(payload).encode()).hexdigest()}
    )


def checked[Sealed: Definition](kind: type[Sealed], value: object) -> Sealed:
    parsed = kind.model_validate(value)
    payload = parsed.model_dump(mode="json", exclude={"integrity_hash"})
    if (
        parsed.model_dump(mode="json")["integrity_hash"]
        != sha256(canonical(payload).encode()).hexdigest()
    ):
        raise ValueError("notification_record_integrity_mismatch")
    return parsed
