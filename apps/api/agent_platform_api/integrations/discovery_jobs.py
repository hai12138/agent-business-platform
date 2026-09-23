from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from pydantic import Field

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.authorization import CapabilityAuthorization
from agent_platform_api.capability.contracts import ProviderReference
from agent_platform_api.capability.discovery import (
    CapabilityDiscovery,
    DatabaseMetadata,
    DiscoveryRun,
)
from agent_platform_api.capability.errors import CapabilityConflict, CapabilityError
from agent_platform_api.capability.models import ContractModel


class DiscoveryJob(ContractModel):
    id: UUID
    request_id: UUID
    binding: ProviderReference
    actor: Subject
    trace_id: UUID
    revision: int = Field(default=1, ge=1)
    state: Literal["queued", "running", "completed", "failed", "rejected"] = "queued"
    created_at: datetime
    updated_at: datetime
    result_id: UUID | None = None


class DiscoveryJobRepository(Protocol):
    def require_dispatch_boundary(self) -> None: ...
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, job_id: UUID) -> DiscoveryJob: ...
    def find(self, request_id: UUID) -> DiscoveryJob | None: ...
    def pending(self, limit: int = 100) -> tuple[DiscoveryJob, ...]: ...
    def save(self, value: DiscoveryJob, expected: int | None) -> DiscoveryJob: ...
    def events(self, job_id: UUID) -> tuple[DiscoveryJob, ...]: ...


class DiscoveryProvider(Protocol):
    def require_database_metadata(self, reference: ProviderReference) -> None: ...
    def discover_database(
        self, reference: ProviderReference, environment: str
    ) -> DatabaseMetadata: ...


class DatabaseDiscoveryJobs:
    def __init__(
        self,
        repository: DiscoveryJobRepository,
        discovery: CapabilityDiscovery,
        authority: CapabilityAuthorization,
        provider: DiscoveryProvider,
    ) -> None:
        self.repository, self.discovery = repository, discovery
        self.authority, self.provider = authority, provider

    def _admit(self, value: DiscoveryJob) -> None:
        self.authority.require_discovery(value.binding.source_id, value.actor, value.trace_id)
        self.provider.require_database_metadata(value.binding)

    def prepare(
        self, binding: ProviderReference, *, actor: Subject, request_id: UUID, trace_id: UUID
    ) -> DiscoveryJob:
        now = datetime.now(UTC)
        value = DiscoveryJob(
            id=uuid4(),
            request_id=request_id,
            binding=binding,
            actor=actor,
            trace_id=trace_id,
            created_at=now,
            updated_at=now,
        )
        error: CapabilityError | AccessDeniedError | None = None
        with self.repository.transaction():
            try:
                self._admit(value)
                previous = self.repository.find(request_id)
                if previous is not None:
                    if previous.binding != binding or previous.actor != actor:
                        raise CapabilityConflict("discovery_request_conflict")
                    return previous
                value = self.repository.save(value, None)
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        return value

    def dispatch(self, job_id: UUID) -> DiscoveryJob:
        self.repository.require_dispatch_boundary()
        with self.repository.transaction():
            current = self.repository.get(job_id)
            if current.state != "queued":
                return current
            try:
                self._admit(current)
            except (CapabilityError, AccessDeniedError):
                return self._transition(current, "rejected")
            claimed = self._transition(current, "running")
        try:
            observed = self.provider.discover_database(claimed.binding, "TEST")
            observed = DatabaseMetadata.model_validate(observed.model_dump(mode="json"))
            if observed.binding != claimed.binding:
                raise CapabilityConflict("metadata_binding_mismatch")
        except Exception:
            with self.repository.transaction():
                current = self.repository.get(job_id)
                if current != claimed:
                    return current
                return self._transition(current, "failed")
        with self.repository.transaction():
            current = self.repository.get(job_id)
            if current != claimed:
                return current
            try:
                self._admit(current)
            except (CapabilityError, AccessDeniedError):
                return self._transition(current, "rejected")
            run = self.discovery.observe_database(
                observed, actor_id=current.actor.id, trace_id=current.trace_id
            )
            return self._transition(current, "completed", run)

    def run_once(self, limit: int = 100) -> tuple[DiscoveryJob, ...]:
        return tuple(self.dispatch(job.id) for job in self.repository.pending(limit))

    def _transition(
        self,
        value: DiscoveryJob,
        state: Literal["running", "completed", "failed", "rejected"],
        result: DiscoveryRun | None = None,
    ) -> DiscoveryJob:
        return self.repository.save(
            value.model_copy(
                update={
                    "revision": value.revision + 1,
                    "state": state,
                    "updated_at": datetime.now(UTC),
                    "result_id": result.id if result else None,
                }
            ),
            value.revision,
        )
