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
from .credential_store import (
    CredentialView,
    RevealedCredential,
    SecretInput,
    SourceCredentialStore,
    StoredKind,
)
from .discovery_jobs import DatabaseDiscoveryJobs, DiscoveryJob
from .domain import BindingConfiguration, DataSource, SourceKind
from .network_permits import NetworkPermitStore, PermitInput, PermitView
from .registry import IntegrationRegistry


class IntegrationApplication:
    def __init__(
        self,
        access: AccessApplication,
        registry: IntegrationRegistry,
        discovery: CapabilityDiscovery | None = None,
        jobs: DatabaseDiscoveryJobs | None = None,
        credentials: IntegrationCredentialCatalog | None = None,
        credential_store: SourceCredentialStore | None = None,
        permit_store: NetworkPermitStore | None = None,
    ) -> None:
        self.access, self.registry = access, registry
        self.authority = ManagementAuthorization(access)
        self.discovery = discovery
        self.jobs = jobs
        self.credentials = credentials
        self.credential_store = credential_store
        self.permit_store = permit_store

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
        found = self.credentials.references(kind)
        if (
            self.credential_store is None
            or not self.credential_store.enabled
            or kind == "callback_secret"
        ):
            return found
        return (
            *found,
            *(
                CredentialReference(id=c.id, name=c.name, kind=kind, available=True, stored=True)
                for c in self.credential_store.by_kind(kind)
                if c.source_id is None or source_id is None or c.source_id == source_id
            ),
        )

    # -- page-entered credentials -----------------------------------------------------------
    def _store(self) -> SourceCredentialStore:
        if self.credential_store is None or not self.credential_store.enabled:
            raise CapabilityUnavailable("source_credential_key_unavailable")
        return self.credential_store

    def _manage(self, source_id: UUID | None) -> None:
        if source_id is None:
            self.authority.require("create", "data_source", None)
        else:
            self.registry.source(source_id)
            self.authority.require("update", "data_source", source_id)

    def create_credential(
        self, *, name: str, kind: StoredKind, secret: SecretInput, source_id: UUID | None
    ) -> CredentialView:
        self._manage(source_id)
        return self._store().create(
            name=name, kind=kind, secret=secret, source_id=source_id,
            actor_id=self.access.current_subject().id, trace_id=uuid4(),
        )  # fmt: skip

    def replace_credential(
        self, credential_id: UUID, *, secret: SecretInput, name: str | None
    ) -> CredentialView:
        store = self._store()
        self._manage(store.source_of(credential_id))
        return store.replace(
            credential_id, secret=secret, name=name,
            actor_id=self.access.current_subject().id, trace_id=uuid4(),
        )  # fmt: skip

    def credential(self, credential_id: UUID) -> CredentialView:
        store = self._store()
        view = store.get(credential_id)
        if view.source_id is None:
            self.authority.require("create", "data_source", None)
        else:
            self.authority.require("read", "data_source", view.source_id)
        return view

    def credentials_of(self, kind: StoredKind | None) -> tuple[CredentialView, ...]:
        store = self._store()
        self.authority.require_query("data_source")
        return tuple(
            view
            for view in store.by_kind(kind)
            if (
                self.authority.decision("create", "data_source", None).allowed
                if view.source_id is None
                else self.authority.decision("read", "data_source", view.source_id).allowed
            )
        )

    def disable_credential(self, credential_id: UUID) -> CredentialView:
        store = self._store()
        self._manage(store.source_of(credential_id))
        return store.disable(
            credential_id, actor_id=self.access.current_subject().id, trace_id=uuid4()
        )

    def reveal_credential(self, credential_id: UUID) -> RevealedCredential:
        store = self._store()
        self._manage(store.source_of(credential_id))
        return store.reveal(
            credential_id, actor_id=self.access.current_subject().id, trace_id=uuid4()
        )

    # -- network permits --------------------------------------------------------------------
    def _permits(self) -> NetworkPermitStore:
        if self.permit_store is None:
            raise CapabilityUnavailable("network_permits_unavailable")
        return self.permit_store

    def pin_permit(self, source_id: UUID, body: PermitInput) -> PermitView:
        self.authority.require("update", "data_source", source_id)
        self.registry.source(source_id)
        return self._permits().pin(
            source_id, body, actor_id=self.access.current_subject().id, trace_id=uuid4()
        )

    def permits(self, source_id: UUID) -> tuple[PermitView, ...]:
        self.authority.require("read", "data_source", source_id)
        return self._permits().for_source(source_id)

    def resolve_permit_again(self, source_id: UUID, permit_id: UUID) -> PermitView:
        self.authority.require("update", "data_source", source_id)
        store = self._permits()
        if store.get(permit_id).source_id != source_id:
            raise CapabilityNotFound("permit_not_found")
        return store.resolve_again(
            permit_id, actor_id=self.access.current_subject().id, trace_id=uuid4()
        )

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
