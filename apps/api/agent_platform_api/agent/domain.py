from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.business.domain import Definition, ResourceReference


class RouterConfiguration(Definition):
    mode: Literal["authorized_intent"] = "authorized_intent"
    ambiguous: Literal["clarify"] = "clarify"
    no_match: Literal["clarify"] = "clarify"


BaseCapabilityId = Literal[
    "current_time",
    "attachments",
    "knowledge_search",
    "process_analytics",
    "browser",
    "scheduled_tasks",
]


class DataSpaceGrant(Definition):
    """An assembled data space and what the agent may do in it (CR-DATA-SPACES-20261221)."""

    space_id: UUID
    access: Literal["read", "write", "build"] = "read"


class AgentConfiguration(Definition):
    """Composition only; current entry/availability policies are not immutable authority."""

    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)
    instruction: str = Field(default="", max_length=16000)
    model_policy: ResourceReference | None = None
    model: ResourceReference | None = Field(default=None, exclude_if=lambda value: value is None)
    publication_ids: tuple[UUID, ...] = Field(default=(), max_length=100)
    extra_knowledge: tuple[ResourceReference, ...] = Field(default=(), max_length=100)
    channel_intent: tuple[Literal["web", "h5", "wechat"], ...] = ("web", "h5")
    router: RouterConfiguration = RouterConfiguration()
    base_capabilities: tuple[BaseCapabilityId, ...] | None = Field(
        default=None, max_length=10, exclude_if=lambda value: value is None
    )
    data_qa_models: tuple[UUID, ...] = Field(
        default=(), max_length=20, exclude_if=lambda value: not value
    )
    data_spaces: tuple[DataSpaceGrant, ...] = Field(
        default=(), max_length=20, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def unique_references(self) -> Self:
        references = (
            *self.extra_knowledge,
            *((self.model_policy,) if self.model_policy else ()),
            *((self.model,) if self.model else ()),
        )
        if any(reference.version.lower() in ("latest", "current", "*") for reference in references):
            raise ValueError("exact_agent_reference_required")
        if (
            len(set(self.publication_ids)) != len(self.publication_ids)
            or len(set(self.base_capabilities or ())) != len(self.base_capabilities or ())
            or len(set(self.data_qa_models)) != len(self.data_qa_models)
            or len({item.space_id for item in self.data_spaces}) != len(self.data_spaces)
            or len(set(self.channel_intent)) != len(self.channel_intent)
            or len({(r.resource_id, r.version) for r in self.extra_knowledge})
            != len(self.extra_knowledge)
        ):
            raise ValueError("duplicate_agent_reference")
        return self


class Agent(Definition):
    id: UUID
    revision: int = Field(ge=1)
    configuration: AgentConfiguration
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class AgentRevision(Definition):
    agent_id: UUID
    revision: int = Field(ge=1)
    configuration: AgentConfiguration
    actor_id: UUID
    trace_id: UUID
    created_at: datetime


class AssembledCapability(Definition):
    publication_id: UUID
    candidate_id: UUID
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    business_id: UUID
    business_version_id: UUID
    business_hash: str = Field(pattern="^[a-f0-9]{64}$")
    capability_id: UUID
    capability_version: str = Field(min_length=1, max_length=200)


class AgentVersion(Definition):
    id: UUID
    agent_id: UUID
    revision: int = Field(ge=1)
    configuration: AgentConfiguration
    capabilities: tuple[AssembledCapability, ...]
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")
    actor_id: UUID
    trace_id: UUID
    frozen_at: datetime


class AgentUsage(Definition):
    """Where an agent is still published or switched on; each must end before it is deleted."""

    kind: Literal[
        "release_deployment",
        "release_channel",
        "runtime_availability",
        "wechat_binding",
        "wechat_enrollment",
    ]
    label: str = Field(min_length=1, max_length=200)


class AgentEvent(Definition):
    id: UUID
    aggregate_id: UUID
    operation: str
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class AgentRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def create(self, config: AgentConfiguration, actor_id: UUID, trace_id: UUID) -> Agent: ...
    def get(self, agent_id: UUID) -> Agent: ...
    def list_agents(self, limit: int, offset: int) -> tuple[Agent, ...]: ...
    def update(
        self,
        agent_id: UUID,
        expected: int,
        config: AgentConfiguration,
        actor_id: UUID,
        trace_id: UUID,
    ) -> Agent: ...
    def history(self, agent_id: UUID) -> tuple[AgentRevision, ...]: ...
    def versions(self, agent_id: UUID) -> tuple[AgentVersion, ...]: ...
    def version(self, agent_id: UUID, version_id: UUID) -> AgentVersion: ...
    def store_version(self, version: AgentVersion) -> None: ...
    def events(self, agent_id: UUID) -> tuple[AgentEvent, ...]: ...
    def deleted(self, agent_id: UUID) -> bool: ...
    def delete(self, agent_id: UUID, actor_id: UUID, trace_id: UUID) -> None: ...
    def usages(self, agent_id: UUID) -> tuple[AgentUsage, ...]: ...
