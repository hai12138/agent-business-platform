"""Retained applicant consent, exact trigger sources and original Runtime command links."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from agent_platform_api.business.domain import Definition, PluginRuntimeBinding, Trigger
from agent_platform_api.plugin_runtime.domain import ActivateNotificationRuntime
from agent_platform_api.runtime.domain import FieldValue


class ActivateTriggers(ActivateNotificationRuntime):
    applicant_id: UUID
    fields: dict[str, FieldValue] = Field(default_factory=dict, max_length=200)


class TriggerBindingSnapshot(Definition):
    binding: PluginRuntimeBinding
    definition: Trigger
    manifest_digest: str = Field(pattern=r"^[a-f0-9]{64}$")


class TriggerActivation(Definition):
    id: UUID
    business_id: UUID
    version_id: UUID
    deployment_id: UUID
    snapshot_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    profile: Literal["local-business-start-trigger.v1"] = "local-business-start-trigger.v1"
    bindings: tuple[TriggerBindingSnapshot, ...] = Field(min_length=1, max_length=50)
    applicant_id: UUID
    fields: dict[str, FieldValue] = Field(max_length=200)
    actor_id: UUID
    trace_id: UUID
    idempotency_key: UUID
    request_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    reason: str = Field(min_length=1, max_length=2000)
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class TriggerOccurrence(Definition):
    id: UUID
    activation_id: UUID
    binding_id: UUID
    kind: Literal["event", "schedule"]
    source_event_id: UUID | None
    source_instance_id: UUID | None
    source_task_id: UUID | None
    due: AwareDatetime | None
    service_id: UUID
    trace_id: UUID
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class TriggerStartLink(Definition):
    id: UUID
    occurrence_id: UUID
    command_id: UUID
    instance_id: UUID
    applicant_id: UUID
    service_id: UUID
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
