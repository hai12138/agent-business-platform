from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.business.domain import Definition, PluginRuntimeBinding


class PluginRuntimeError(ValueError):
    pass


class ActivateNotificationRuntime(Definition):
    version_id: UUID
    deployment_id: UUID
    snapshot_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    idempotency_key: UUID
    reason: str = Field(min_length=1, max_length=2000)


class NotificationBindingSnapshot(Definition):
    binding: PluginRuntimeBinding
    manifest_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    channel_digest: str = Field(pattern=r"^[a-f0-9]{64}$")


class NotificationActivation(Definition):
    id: UUID
    business_id: UUID
    version_id: UUID
    deployment_id: UUID
    snapshot_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    profile: Literal["task-completed-local-notification.v1"]
    bindings: tuple[NotificationBindingSnapshot, ...] = Field(min_length=1, max_length=50)
    actor_id: UUID
    trace_id: UUID
    idempotency_key: UUID
    request_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    reason: str = Field(min_length=1, max_length=2000)
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class NotificationOccurrence(Definition):
    id: UUID
    activation_id: UUID
    business_id: UUID
    version_id: UUID
    deployment_id: UUID
    binding_id: UUID
    source_event_id: UUID
    command_id: UUID
    instance_id: UUID
    task_id: UUID
    terminal_revision: int = Field(ge=1, strict=True)
    service_id: UUID
    trace_id: UUID
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class NotificationIntent(Definition):
    id: UUID
    occurrence_id: UUID
    instance_id: UUID
    task_id: UUID
    channel_id: UUID
    channel_version: int = Field(strict=True, ge=1, le=1000000000)
    recipient_id: UUID
    state: Literal["queued", "blocked"]
    blocked_reason: Literal["recipient_access_denied"] | None
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def reason_matches_state(self) -> Self:
        if (self.state == "blocked") != (self.blocked_reason == "recipient_access_denied"):
            raise ValueError("intent_reason_state_mismatch")
        return self


class OccurrencePage(Definition):
    items: tuple[NotificationOccurrence, ...]
    next_offset: int | None


class IntentPage(Definition):
    items: tuple[NotificationIntent, ...]
    next_offset: int | None
