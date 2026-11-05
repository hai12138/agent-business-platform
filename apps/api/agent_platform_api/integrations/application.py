from uuid import UUID, uuid4, uuid5

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.capability.contracts import ProviderReference
from agent_platform_api.capability.discovery import CapabilityDiscovery, DiscoveryRun
from agent_platform_api.capability.errors import (
    CapabilityConflict,
    CapabilityNotFound,
    CapabilityUnavailable,
)
from agent_platform_api.capability.management import ManagementAuthorization

from .credential_catalog import CredentialKind, CredentialReference, IntegrationCredentialCatalog
from .discovery_jobs import DatabaseDiscoveryJobs, DiscoveryJob
from .domain import BindingConfiguration, DataSource, SourceKind
from .registry import IntegrationRegistry


class IntegrationApplication:
    def __init__(
        self,
        access: AccessApplication,
        registry: IntegrationRegistry,
        discovery: CapabilityDiscovery | None = None,
        jobs: DatabaseDiscoveryJobs | None = None,
        credentials: IntegrationCredentialCatalog | None = None,
    ) -> None:
        self.access, self.registry = access, registry
        self.authority = ManagementAuthorization(access)
        self.discovery = discovery
        self.jobs = jobs
        self.credentials = credentials

    def credential_references(
        self, kind: CredentialKind, source_id: UUID | None
    ) -> tuple[CredentialReference, ...]:
        if source_id is None:
            self.authority.require("create", "data_source", None)
        else:
            self.authority.require("read", "data_source", source_id)
            self.authority.require("update", "data_source", source_id)
            self.registry.source(source_id)
        if self.credentials is None:
            raise CapabilityUnavailable("integration_credentials_unavailable")
        return self.credentials.references(kind)

    def prepare_discovery(
        self, source_id: UUID, *, binding_id: UUID, binding_revision: int, request_id: UUID
    ) -> DiscoveryJob:
        self.authority.require("discover", "data_source", source_id)
        self.authority.require("create", "enterprise_capability", None)
        if self.jobs is None:
            raise CapabilityUnavailable("discovery_worker_unavailable")
        return self.jobs.prepare(
            ProviderReference(
                source_id=source_id, binding_id=binding_id, revision=binding_revision
            ),
            actor=self.access.current_subject(),
            request_id=request_id,
            trace_id=uuid4(),
        )

    def discovery_job(self, source_id: UUID, job_id: UUID) -> DiscoveryJob:
        self.authority.require("read", "data_source", source_id)
        if self.jobs is None:
            raise CapabilityUnavailable("discovery_worker_unavailable")
        value = self.jobs.repository.get(job_id)
        if value.binding.source_id != source_id:
            raise CapabilityConflict("discovery_source_mismatch")
        return value

    def discovery_request(self, source_id: UUID, request_id: UUID) -> DiscoveryJob:
        """Lookup never re-enqueues a possibly accepted external metadata request."""
        self.authority.require("read", "data_source", source_id)
        if self.jobs is None:
            raise CapabilityUnavailable("discovery_worker_unavailable")
        value = self.jobs.repository.find(request_id)
        if (
            value is None
            or value.binding.source_id != source_id
            or value.actor != self.access.current_subject()
        ):
            raise CapabilityNotFound("discovery_request_not_found")
        return value

    def discovery_history(self, source_id: UUID) -> tuple[DiscoveryRun, ...]:
        self.authority.require("read", "data_source", source_id)
        if self.discovery is None:
            raise CapabilityUnavailable("discovery_unavailable")
        return self.discovery.history(source_id)

    def discover_openapi(self, source_id: UUID, document: dict[str, object]) -> DiscoveryRun:
        self.authority.require("discover", "data_source", source_id)
        self.authority.require("create", "enterprise_capability", None)
        if self.discovery is None:
            raise CapabilityUnavailable("discovery_unavailable")
        return self.discovery.discover_openapi(
            source_id, document, actor_id=self.access.current_subject().id, trace_id=uuid4()
        )

    def create(self, *, name: str, kind: SourceKind, request_id: UUID | None = None) -> DataSource:
        self.authority.require("create", "data_source", None)
        return self.registry.create_source(
            name=name,
            kind=kind,
            actor_id=self.access.current_subject().id,
            trace_id=uuid4(),
            identifier=self._creation_id(request_id) if request_id is not None else None,
        )

    def _creation_id(self, request_id: UUID) -> UUID:
        return uuid5(self.access.current_subject().id, "data-source-create:" + str(request_id))

    def creation_request(self, request_id: UUID) -> DataSource:
        return self.source(self._creation_id(request_id))

    def source(self, source_id: UUID) -> DataSource:
        self.authority.require("read", "data_source", source_id)
        return self.registry.source(source_id)

    def sources(self, limit: int, offset: int) -> tuple[DataSource, ...]:
        if not 1 <= limit <= 100 or offset < 0:
            raise CapabilityConflict("invalid_page")
        self.authority.require_query("data_source")
        visible = tuple(
            source
            for source in self.registry.sources()
            if self.authority.decision("read", "data_source", source.id).allowed
        )
        return visible[offset : offset + limit]

    def bindings(self, source_id: UUID) -> tuple[BindingConfiguration, ...]:
        self.authority.require("read", "data_source", source_id)
        return tuple(b for b in self.registry.bindings(source_id) if b.environment == "TEST")

    def bind(self, source_id: UUID, config: BindingConfiguration) -> BindingConfiguration:
        self.authority.require("update", "data_source", source_id)
        if config.source_id != source_id:
            raise CapabilityConflict("binding_source_mismatch")
        if config.environment != "TEST":
            raise CapabilityConflict("execution_environment_not_enabled")
        return self.registry.bind(
            config, actor_id=self.access.current_subject().id, trace_id=uuid4()
        )

    def disable(self, source_id: UUID, expected_revision: int) -> DataSource:
        self.authority.require("disable", "data_source", source_id)
        return self.registry.disable_source(
            source_id,
            expected_revision,
            actor_id=self.access.current_subject().id,
            trace_id=uuid4(),
        )
