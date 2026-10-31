from collections.abc import Iterator
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_capability_database_provider import external_database as external_database
from test_capability_database_provider import external_database_endpoint
from test_integration_registry import integration_database as integration_database

from agent_platform_api.capability.discovery import CapabilityDiscovery
from agent_platform_api.capability.domain import CapabilityState
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.capability_migrations import CapabilityMigrationRunner
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.discovery_migrations import DiscoveryMigrationRunner
from agent_platform_api.persistence.discovery_repository import PostgresDiscoveryRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def discovery_database(integration_database: str) -> Iterator[str]:  # noqa: F811
    capabilities = CapabilityMigrationRunner(integration_database)
    discovery = DiscoveryMigrationRunner(integration_database)
    capabilities.up()
    discovery.up()
    try:
        yield integration_database
    finally:
        discovery.down()
        capabilities.down()


def test_openapi_discovery_is_durable_deduplicated_and_never_publishes(
    discovery_database: str,
) -> None:
    integrations = IntegrationRegistry(PostgresIntegrationRepository(discovery_database))
    registry = CapabilityRegistry(PostgresCapabilityRepository(discovery_database))
    service = CapabilityDiscovery(
        integrations, registry, PostgresDiscoveryRepository(discovery_database)
    )
    actor, trace = uuid4(), uuid4()
    source = integrations.create_source(
        name="Document source", kind="rest", actor_id=actor, trace_id=trace
    )
    document: dict[str, object] = {
        "openapi": "3.0.3",
        "info": {"title": "Synthetic", "version": "1"},
        "paths": {
            "/lookup": {
                "get": {"operationId": "readRecord", "responses": {"200": {"description": "OK"}}}
            },
            "/effects": {
                "post": {"operationId": "writeRecord", "responses": {"200": {"description": "OK"}}}
            },
        },
    }
    run = service.discover_openapi(source.id, document, actor_id=actor, trace_id=trace)
    assert [(item.name, item.kind) for item in run.candidates] == [
        ("writeRecord", "Action"),
        ("readRecord", "Query"),
    ]
    restarted = CapabilityDiscovery(
        integrations, registry, PostgresDiscoveryRepository(discovery_database)
    )
    assert restarted.discover_openapi(source.id, document, actor_id=actor, trace_id=uuid4()) == run
    assert len(registry.list()) == 2
    for item in run.candidates:
        assert registry.get(item.capability_id).state is CapabilityState.DETECTED
        with pytest.raises(CapabilityConflict):
            registry.resolve(item.capability_id, 1, for_binding=True)
    assert service.history(source.id) == (run,)
    integrations.disable_source(source.id, source.revision, actor_id=actor, trace_id=trace)
    with pytest.raises(CapabilityConflict, match="source_disabled"):
        service.discover_openapi(source.id, document, actor_id=actor, trace_id=trace)


def test_discovery_rejects_remote_reference_without_fetch_or_partial_candidates(
    discovery_database: str,
) -> None:
    integrations = IntegrationRegistry(PostgresIntegrationRepository(discovery_database))
    registry = CapabilityRegistry(PostgresCapabilityRepository(discovery_database))
    service = CapabilityDiscovery(
        integrations, registry, PostgresDiscoveryRepository(discovery_database)
    )
    source = integrations.create_source(
        name="Document source", kind="rest", actor_id=uuid4(), trace_id=uuid4()
    )
    with pytest.raises(CapabilityConflict, match="unsupported_api_document"):
        service.discover_openapi(
            source.id,
            {
                "openapi": "3.0.3",
                "paths": {"/lookup": {"$ref": "https://unapproved.example.test/path"}},
            },
            actor_id=uuid4(),
            trace_id=uuid4(),
        )
    assert registry.list() == ()
    assert service.history(source.id) == ()


def test_real_database_metadata_discovery_reads_only_reviewed_relation(
    discovery_database: str,
    external_database: tuple[str, str],
    monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    from agent_platform_api.capability.contracts import ProviderReference
    from agent_platform_api.integrations.configuration import PgBinding
    from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver
    from agent_platform_api.integrations.dispatcher import GovernedProviderFactory, NetworkPermit

    integrations = IntegrationRegistry(PostgresIntegrationRepository(discovery_database))
    registry = CapabilityRegistry(PostgresCapabilityRepository(discovery_database))
    actor, trace, credential = uuid4(), uuid4(), uuid4()
    source = integrations.create_source(
        name="DB source", kind="postgresql", actor_id=actor, trace_id=trace
    )
    database_name, role = external_database
    host, port = external_database_endpoint()
    binding = PgBinding(
        id=uuid4(),
        revision=1,
        source_id=source.id,
        environment="TEST",
        host=host,
        port=port,
        database=database_name,
        username=role,
        credential_ref=credential,
        approved_addresses=("127.0.0.1",),
        schema_name="public",
        table_name="inventory",
        columns=("sku", "available"),
    )
    integrations.bind(binding, actor_id=actor, trace_id=trace)
    monkeypatch.setenv("S4_TEST_DISCOVERY_PASSWORD", "s4-provider-test-only")
    provider = GovernedProviderFactory(
        integrations,
        EnvironmentCredentialResolver(
            {(credential, "TEST"): ("database_password", "S4_TEST_DISCOVERY_PASSWORD")}
        ),
        permits=(
            NetworkPermit(source.id, "TEST", host, port, ("127.0.0.1",), database_name),
        ),
        protected_databases=("s1_identity_test",),
    )
    service = CapabilityDiscovery(
        integrations, registry, PostgresDiscoveryRepository(discovery_database), provider
    )
    reference = ProviderReference(source_id=source.id, binding_id=binding.id, revision=1)
    run = service.discover_database(reference, actor_id=actor, trace_id=trace)
    assert run.metadata is not None
    assert [(column.name, column.data_type) for column in run.metadata.columns] == [
        ("sku", "text"),
        ("available", "integer"),
    ]
    assert len(run.candidates) == 1 and run.candidates[0].kind == "Query"
    assert registry.get(run.candidates[0].capability_id).state is CapabilityState.DETECTED
    assert service.discover_database(reference, actor_id=actor, trace_id=trace) == run
