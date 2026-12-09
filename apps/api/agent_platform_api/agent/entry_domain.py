from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal, Protocol, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition, SubjectOrgUnit, SubjectPerson

from .domain import AgentVersion


class HumanEntrySelector(Definition):
    kind: Literal["users"] = "users"
    user_ids: tuple[UUID, ...] = Field(min_length=1, max_length=200)


class BusinessRoleEntrySelector(Definition):
    kind: Literal["business_roles"] = "business_roles"
    role_ids: tuple[UUID, ...] = Field(min_length=1, max_length=200)


class SubjectEntrySelector(Definition):
    kind: Literal["subjects"] = "subjects"
    subjects: tuple[Annotated[SubjectPerson | SubjectOrgUnit, Field(discriminator="kind")], ...] = (
        Field(min_length=1, max_length=50)
    )


class AgentEntryPolicy(Definition):
    access: Annotated[
        HumanEntrySelector | BusinessRoleEntrySelector | SubjectEntrySelector,
        Field(discriminator="kind"),
    ]
    test_audience_user_ids: tuple[UUID, ...] = Field(min_length=1, max_length=200)
    channels: tuple[Literal["web", "h5", "wechat"], ...] = Field(min_length=1, max_length=3)
    # Omitted from the stored/hashed form while false so every existing revision keeps its digest.
    public_visitor: bool = Field(default=False, exclude_if=lambda value: value is False)

    @model_validator(mode="after")
    def unique_selectors(self) -> Self:
        selected = (
            self.access.user_ids
            if isinstance(self.access, HumanEntrySelector)
            else self.access.role_ids
            if isinstance(self.access, BusinessRoleEntrySelector)
            else ()
        )
        if any(
            len(set(values)) != len(values)
            for values in (selected, self.test_audience_user_ids, self.channels)
        ):
            raise ValueError("duplicate_entry_selector")
        return self


class AgentRuntimeConfiguration(Definition):
    id: UUID
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    revision: int = Field(ge=1)
    environment: Literal["TEST"] = "TEST"
    policy: AgentEntryPolicy
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    actor_id: UUID
    trace_id: UUID
    configured_at: datetime


class AgentRuntimeEvent(Definition):
    id: UUID
    configuration_id: UUID
    revision: int = Field(ge=1)
    operation: Literal["runtime.configured"] = "runtime.configured"
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class AgentEntryRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, identifier: UUID) -> AgentRuntimeConfiguration: ...
    def find(self, version_id: UUID) -> AgentRuntimeConfiguration | None: ...
    def list_configurations(
        self, limit: int, offset: int
    ) -> tuple[AgentRuntimeConfiguration, ...]: ...
    def save(self, config: AgentRuntimeConfiguration, expected: int) -> None: ...
    def history(self, identifier: UUID) -> tuple[AgentRuntimeConfiguration, ...]: ...
    def events(self, identifier: UUID) -> tuple[AgentRuntimeEvent, ...]: ...


class AgentAvailability(Protocol):
    """Trusted persisted matching test/deployment authority, never a client boolean."""

    def require(self, configuration: AgentRuntimeConfiguration) -> None: ...


@dataclass(frozen=True)
class AgentEntryContext:
    configuration: AgentRuntimeConfiguration
    version: AgentVersion
    subject: Subject
    channel: Literal["web", "h5", "wechat"]
    mode: Literal["candidate_test", "runtime"]
