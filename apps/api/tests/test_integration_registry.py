from collections.abc import Iterator
from uuid import uuid4

import pytest
from test_access_postgres import DSN, validated_test_dsn

from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.integrations.rest import RestBinding
from agent_platform_api.persistence.integration_migrations import IntegrationMigrationRunner
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def integration_database() -> Iterator[str]:
    assert DSN is not None
    dsn = validated_test_dsn(DSN)
    runner = IntegrationMigrationRunner(dsn)
    runner.up()
    try:
        yield dsn
    finally:
        runner.down()


def test_source_and_exact_binding_survive_restart_and_disable_blocks_new_resolution(
    integration_database: str,
) -> None:
    from agent_platform_api.capability.errors import CapabilityConflict

    actor, trace = uuid4(), uuid4()
    registry = IntegrationRegistry(PostgresIntegrationRepository(integration_database))
    source = registry.create_source(
        name="Controlled API", kind="rest", actor_id=actor, trace_id=trace
    )
    config = RestBinding(
        id=uuid4(),
        source_id=source.id,
        revision=1,
        environment="TEST",
        origin="http://127.0.0.1:18080",
        path="/query",
        approved_addresses=("127.0.0.1",),
    )
    binding = registry.bind(config, actor_id=actor, trace_id=trace)
    assert binding == config
    restarted = IntegrationRegistry(PostgresIntegrationRepository(integration_database))
    assert restarted.source(source.id) == source
    assert restarted.resolve(config.id, 1, "TEST") == config
    with pytest.raises(CapabilityConflict):
        registry.bind(
            config.model_copy(update={"path": "/changed"}), actor_id=actor, trace_id=trace
        )
    with pytest.raises(CapabilityConflict):
        restarted.resolve(config.id, 1, "PROD")
    registry.disable_source(source.id, source.revision, actor_id=actor, trace_id=trace)
    with pytest.raises(CapabilityConflict, match="source_disabled"):
        restarted.resolve(config.id, 1, "TEST")
    assert restarted.bindings(source.id) == (config,)
    assert [e.operation for e in registry.events(source.id)] == [
        "source.created",
        "binding.created",
        "source.disabled",
    ]


def test_binding_disable_applies_to_old_exact_references_without_rewriting_history(
    integration_database: str,
) -> None:
    from agent_platform_api.capability.errors import CapabilityConflict

    actor, trace = uuid4(), uuid4()
    registry = IntegrationRegistry(PostgresIntegrationRepository(integration_database))
    source = registry.create_source(name="Versioned", kind="rest", actor_id=actor, trace_id=trace)
    first = RestBinding(
        id=uuid4(),
        source_id=source.id,
        revision=1,
        environment="TEST",
        origin="http://127.0.0.1:18080",
        path="/query",
        approved_addresses=("127.0.0.1",),
    )
    registry.bind(first, actor_id=actor, trace_id=trace)
    second = first.model_copy(update={"revision": 2, "path": "/query-v2"})
    registry.bind(second, actor_id=actor, trace_id=trace)
    assert registry.resolve(first.id, 1, "TEST") == first
    registry.bind(
        second.model_copy(update={"revision": 3, "enabled": False}), actor_id=actor, trace_id=trace
    )
    restarted = IntegrationRegistry(PostgresIntegrationRepository(integration_database))
    with pytest.raises(CapabilityConflict, match="binding_disabled"):
        restarted.resolve(first.id, 1, "TEST")
    assert restarted.bindings(source.id)[:2] == (first, second)


def test_repository_failed_outbox_insert_rolls_back_source_change(
    integration_database: str,
) -> None:
    from agent_platform_api.capability.errors import CapabilityConflict

    actor, trace = uuid4(), uuid4()
    repository = PostgresIntegrationRepository(integration_database)
    registry = IntegrationRegistry(repository)
    source = registry.create_source(name="Atomic", kind="rest", actor_id=actor, trace_id=trace)
    existing_event = registry.events(source.id)[0]
    with pytest.raises(CapabilityConflict):
        repository.save_source(
            source.model_copy(update={"revision": 2, "enabled": False}),
            existing_event.model_copy(update={"revision": 2, "operation": "source.disabled"}),
            1,
        )
    assert registry.source(source.id) == source
    assert registry.events(source.id) == (existing_event,)


def test_migration_restrictive_down_preserves_sources_and_bindings(
    integration_database: str,
) -> None:
    import psycopg

    registry = IntegrationRegistry(PostgresIntegrationRepository(integration_database))
    source = registry.create_source(
        name="Retained", kind="rest", actor_id=uuid4(), trace_id=uuid4()
    )
    runner = IntegrationMigrationRunner(integration_database)
    runner.up()
    assert runner.is_applied()
    with psycopg.connect(integration_database) as connection:
        connection.execute("""CREATE TABLE public.s4_integration_rollback_reference (
            source_id uuid REFERENCES platform_integration.sources(id))""")
        connection.execute(
            "INSERT INTO public.s4_integration_rollback_reference VALUES (%s)",
            (source.id,),
        )
    try:
        with pytest.raises(psycopg.Error):
            runner.down()
        assert registry.source(source.id) == source
        assert len(registry.events(source.id)) == 1
    finally:
        with psycopg.connect(integration_database) as connection:
            connection.execute("DROP TABLE public.s4_integration_rollback_reference")
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert registry.sources() == ()
