"""Immutable local SLA source, calculation and inbox records."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from agent_platform_api.business.domain import Definition, PluginRuntimeBinding
from agent_platform_api.plugins.calendar_domain import CalendarResult


class SlaBindingSnapshot(Definition):
    binding: PluginRuntimeBinding
    manifest_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    channel_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    calendar_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class SlaActivation(Definition):
    id: UUID
    business_id: UUID
    version_id: UUID
    deployment_id: UUID
    snapshot_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    profile: Literal["local-human-task-sla.v1"] = "local-human-task-sla.v1"
    bindings: tuple[SlaBindingSnapshot, ...] = Field(min_length=1, max_length=50)
    actor_id: UUID
    trace_id: UUID
    idempotency_key: UUID
    request_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    reason: str = Field(min_length=1, max_length=2000)
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class SlaOccurrence(Definition):
    id: UUID
    activation_id: UUID
    binding_id: UUID
    source_event_id: UUID
    instance_id: UUID
    task_id: UUID
    node_id: str
    service_id: UUID
    trace_id: UUID
    started_at: AwareDatetime
    due: AwareDatetime
    calendar_result: CalendarResult | None
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class SlaNotice(Definition):
    id: UUID
    occurrence_id: UUID
    timer_state_id: UUID
    recipient_id: UUID
    channel_id: UUID
    channel_version: int = Field(strict=True, ge=1)
    state: Literal["queued", "blocked"]
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class SlaRead(Definition):
    id: UUID
    notice_id: UUID
    actor_id: UUID
    trace_id: UUID
    idempotency_key: UUID
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
