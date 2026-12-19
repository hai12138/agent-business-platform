from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID

from agent_platform_api.capability.contracts import CapabilityContract, ProviderReference
from agent_platform_api.capability.discovery import DatabaseMetadata
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.provider import ProviderPort

from .callback import CallbackVerifier, EventProvider
from .configuration import CallbackBinding, MysqlBinding, PgBinding, RestBinding
from .credentials import CredentialPort
from .mysql import MysqlProvider
from .mysql_metadata import MysqlMetadataReader
from .mysql_rows import MysqlRowReader
from .postgres import PostgresProvider
from .postgres_catalog import PostgresCatalogReader
from .postgres_metadata import PostgresMetadataReader
from .postgres_rows import PostgresRowReader
from .readers import CatalogReaderPort, RowReaderPort
from .registry import IntegrationRegistry
from .rest import RestProvider
from .rest_rows import RestRowReader


@dataclass(frozen=True)
class NetworkPermit:
    """Operator-owned deployment configuration, never accepted from a Data Source HTTP request."""

    source_id: UUID
    environment: str
    host: str
    port: int
    addresses: tuple[str, ...]
    database: str | None = None


class GovernedProviderFactory:
    def __init__(
        self,
        registry: IntegrationRegistry,
        credentials: CredentialPort,
        *,
        permits: tuple[NetworkPermit, ...],
        protected_databases: tuple[str, ...],
        stored_permits: Callable[[], tuple[NetworkPermit, ...]] | None = None,
    ) -> None:
        self.registry, self.credentials = registry, credentials
        self.operator_permits = tuple(permits)
        self._stored_permits = stored_permits
        self.protected_databases = frozenset(name.lower() for name in protected_databases)

    @property
    def permits(self) -> tuple[NetworkPermit, ...]:
        """Operator settings plus the permits an administrator pinned in the page."""
        if self._stored_permits is None:
            return self.operator_permits
        return (*self.operator_permits, *self._stored_permits())

    def resolve(self, contract: CapabilityContract) -> ProviderPort:
        binding = self.checked_binding(contract.provider, contract.environment)
        if isinstance(binding, RestBinding):
            return RestProvider(binding, self.credentials)
        if isinstance(binding, CallbackBinding):
            if contract.kind != "Event":
                raise CapabilityConflict("event_binding_required")
            return EventProvider(binding, self.credentials)
        if isinstance(binding, MysqlBinding):
            return MysqlProvider(binding, self.credentials)
        return PostgresProvider(binding, self.credentials)

    def callback(self, contract: CapabilityContract) -> CallbackVerifier:
        if contract.event is None:
            raise CapabilityConflict("event_contract_required")
        reference = contract.event.callback_provider
        if reference is None and contract.kind == "Event":
            reference = contract.provider
        if reference is None:
            raise CapabilityConflict("callback_binding_required")
        binding = self.checked_binding(reference, contract.environment)
        if not isinstance(binding, CallbackBinding):
            raise CapabilityConflict("callback_binding_required")
        return CallbackVerifier(binding, self.credentials)

    def discover_database(self, reference: ProviderReference, environment: str) -> DatabaseMetadata:
        binding = self.checked_binding(reference, environment)
        if isinstance(binding, MysqlBinding):
            return MysqlMetadataReader(binding, self.credentials).read()
        if not isinstance(binding, PgBinding):
            raise CapabilityConflict("database_binding_required")
        return PostgresMetadataReader(binding, self.credentials).read()

    def catalog_reader(self, reference: ProviderReference) -> CatalogReaderPort:
        binding = self.checked_binding(reference, "TEST")
        if isinstance(binding, MysqlBinding):
            return MysqlRowReader(binding, self.credentials)
        if not isinstance(binding, PgBinding):
            raise CapabilityConflict("database_binding_required")
        return PostgresCatalogReader(binding, self.credentials)

    def row_reader(self, reference: ProviderReference) -> RowReaderPort:
        binding = self.checked_binding(reference, "TEST")
        if isinstance(binding, MysqlBinding):
            return MysqlRowReader(binding, self.credentials)
        if not isinstance(binding, PgBinding):
            raise CapabilityConflict("database_binding_required")
        return PostgresRowReader(binding, self.credentials)

    def rest_row_reader(self, reference: ProviderReference) -> RestRowReader:
        binding = self.checked_binding(reference, "TEST")
        if not isinstance(binding, RestBinding):
            raise CapabilityConflict("rest_binding_required")
        return RestRowReader(binding, self.credentials)

    def require_database_metadata(self, reference: ProviderReference) -> None:
        if not isinstance(self.checked_binding(reference, "TEST"), PgBinding | MysqlBinding):
            raise CapabilityConflict("database_binding_required")

    def checked_binding(
        self, reference: ProviderReference, environment: str
    ) -> RestBinding | PgBinding | MysqlBinding | CallbackBinding:
        binding = self.registry.resolve(reference.binding_id, reference.revision, environment)
        if binding.source_id != reference.source_id:
            raise CapabilityConflict("source_mismatch")
        if isinstance(binding, CallbackBinding):
            return binding  # Inbound only: no outbound endpoint or network permit is borrowed.
        if isinstance(binding, RestBinding):
            parsed = urlsplit(binding.origin)
            host, port, database = (
                parsed.hostname,
                parsed.port or (443 if parsed.scheme == "https" else 80),
                None,
            )
        elif isinstance(binding, PgBinding | MysqlBinding):
            host, port, database = binding.host, binding.port, binding.database
            if database.lower() in self.protected_databases:
                raise CapabilityConflict("platform_database_prohibited")
        if not any(
            (permit.source_id, permit.environment, permit.host, permit.port, permit.database)
            == (binding.source_id, binding.environment, host, port, database)
            and set(binding.approved_addresses) <= set(permit.addresses)
            for permit in self.permits
        ):
            raise CapabilityConflict("destination_not_approved")
        return binding
