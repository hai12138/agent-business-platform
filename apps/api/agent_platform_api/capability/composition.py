"""Explicit TEST-only S4 composition shared by the API and controlled worker."""

from dataclasses import dataclass

from psycopg.conninfo import conninfo_to_dict

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.integrations import source_key
from agent_platform_api.integrations.credential_store import (
    CompositeCredentialResolver,
    SourceCredentialStore,
)
from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver
from agent_platform_api.integrations.discovery_jobs import DatabaseDiscoveryJobs
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory, NetworkPermit
from agent_platform_api.integrations.network_permits import NetworkPermitStore
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.integrations.settings import IntegrationSettings
from agent_platform_api.integrations.source_key import SourceKey, SourceKeyError
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.callback_repository import PostgresCallbackRepository
from agent_platform_api.persistence.capability_operation_repository import (
    PostgresCapabilityOperationRepository,
)
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.capability_test_repository import (
    PostgresCapabilityTestRepository,
)
from agent_platform_api.persistence.discovery_job_repository import PostgresDiscoveryJobRepository
from agent_platform_api.persistence.discovery_repository import PostgresDiscoveryRepository
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.persistence.tenant_resolver import PostgresTenantResolver

from .authorization import CapabilityAuthorization
from .callbacks import CallbackReceiptService
from .discovery import CapabilityDiscovery
from .invocation import InvocationLedger
from .modeling_catalog import EnterpriseResourceCatalog
from .operations import CapabilityOperations
from .runtime import CapabilityRuntime
from .service import CapabilityRegistry
from .testing import ContractTesting


@dataclass(frozen=True)
class CapabilityServices:
    sources: IntegrationRegistry
    registry: CapabilityRegistry
    testing: ContractTesting
    runtime: CapabilityRuntime
    callbacks: CallbackReceiptService
    providers: GovernedProviderFactory
    catalog: EnterpriseResourceCatalog
    operations: CapabilityOperations
    discovery: CapabilityDiscovery
    discovery_jobs: DatabaseDiscoveryJobs
    credential_store: SourceCredentialStore | None = None
    permit_store: NetworkPermitStore | None = None


def load_source_key() -> SourceKey | None:
    """The source credential master key when the setup tool created one; never created here."""
    path = source_key.discover()
    if path is None:
        return None
    try:
        return source_key.read(path)
    except SourceKeyError:
        return None


def build_capability_services(
    dsn: str,
    settings: IntegrationSettings,
    *,
    authorization: AuthorizationService | None = None,
) -> CapabilityServices:
    """No migration, bootstrap, implicit policy, I/O or credential disclosure at construction."""
    database = conninfo_to_dict(dsn).get("dbname")
    if not isinstance(database, str) or not database:
        raise ValueError("integration_configuration_invalid")
    sources = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    registry = CapabilityRegistry(PostgresCapabilityRepository(dsn))
    credential_store = SourceCredentialStore(dsn, load_source_key())
    permit_store = NetworkPermitStore(dsn)
    providers = GovernedProviderFactory(
        sources,
        CompositeCredentialResolver(
            credential_store,
            EnvironmentCredentialResolver(
                {
                    (credential.id, credential.environment): (credential.kind, credential.variable)
                    for credential in settings.credentials
                }
            ),
        ),
        stored_permits=lambda: tuple(
            NetworkPermit(p.source_id, "TEST", p.host, p.port, p.addresses, p.database)
            for p in permit_store.all()
        ),
        permits=tuple(
            NetworkPermit(
                permit.source_id,
                permit.environment,
                permit.host,
                permit.port,
                permit.addresses,
                permit.database,
            )
            for permit in settings.network_permits
        ),
        protected_databases=(database, "platform", "keycloak", "flowable"),
    )
    authority = CapabilityAuthorization(
        PostgresAccessRepository(dsn),
        PostgresPrincipalDirectory(dsn),
        authorization
        if authorization is not None
        else AuthorizationService(CasbinAuthorizationEngine(), tenants=PostgresTenantResolver(dsn)),
        PostgresEgressRepository(dsn),
    )
    test_repository = PostgresCapabilityTestRepository(dsn)
    ledger = InvocationLedger(PostgresInvocationRepository(dsn))
    runtime = CapabilityRuntime(ledger, registry, authority, providers)
    discovery = CapabilityDiscovery(sources, registry, PostgresDiscoveryRepository(dsn), providers)
    return CapabilityServices(
        sources,
        registry,
        ContractTesting(test_repository, registry, authority, providers),
        runtime,
        CallbackReceiptService(
            PostgresCallbackRepository(dsn), ledger, registry, authority, providers
        ),
        providers,
        EnterpriseResourceCatalog(
            PostgresModelingResourceCatalog(dsn),
            registry,
            test_repository,
            authority,
            providers,
        ),
        CapabilityOperations(PostgresCapabilityOperationRepository(dsn), runtime),
        discovery,
        DatabaseDiscoveryJobs(PostgresDiscoveryJobRepository(dsn), discovery, authority, providers),
        credential_store,
        permit_store,
    )
