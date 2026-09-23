from collections.abc import Iterator
from uuid import uuid4

import pytest
from capability_fixtures import ControlledContractTest, published_query
from test_access_postgres import DSN, validated_test_dsn

from agent_platform_api.capability.domain import CapabilityState
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.persistence.capability_migrations import CapabilityMigrationRunner
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def capability_database() -> Iterator[str]:
    assert DSN is not None
    dsn = validated_test_dsn(DSN)
    runner = CapabilityMigrationRunner(dsn)
    runner.up()
    try:
        yield dsn
    finally:
        runner.down()


def test_registry_survives_repository_restart_and_rollback_round_trip(
    capability_database: str,
) -> None:
    repository = PostgresCapabilityRepository(capability_database)
    registry = CapabilityRegistry(repository, ControlledContractTest())
    published = published_query(registry)
    restarted = CapabilityRegistry(PostgresCapabilityRepository(capability_database))
    assert restarted.resolve(published.id, 1) == published
    assert [event.operation for event in repository.events(published.id)] == [
        "detected",
        "configured",
        "reviewed",
        "tested",
        "published",
    ]
    with pytest.raises(CapabilityConflict, match="revision_conflict"):
        repository.save(published, repository.events(published.id)[0], expected_revision=1)
    assert restarted.get(published.id) == published
    registry.disable(published.id, 1, actor_id=uuid4(), trace_id=uuid4())
    assert restarted.get(published.id).contract == published.contract
    runner = CapabilityMigrationRunner(capability_database)
    runner.up()
    assert runner.is_applied()
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert restarted.list() == ()


def test_failed_event_write_and_forged_published_edit_leave_history_unchanged(
    capability_database: str,
) -> None:
    repository = PostgresCapabilityRepository(capability_database)
    registry = CapabilityRegistry(repository, ControlledContractTest())
    first = published_query(registry)
    previous_events = repository.events(first.id)
    forged = first.model_copy(update={"name": "Silently rewritten", "revision": first.revision + 1})
    new_event = previous_events[-1].model_copy(update={"id": uuid4(), "operation": "forged"})
    with pytest.raises(CapabilityConflict, match="immutable"):
        repository.save(forged, new_event, first.revision)
    assert registry.get(first.id) == first
    assert repository.events(first.id) == previous_events
    # The event's duplicate identity makes the fact+event transaction fail atomically.
    disabled = first.model_copy(
        update={"state": CapabilityState.DISABLED, "revision": first.revision + 1}
    )
    with pytest.raises(CapabilityConflict):
        repository.save(disabled, previous_events[-1], first.revision)
    assert registry.get(first.id) == first
    assert repository.events(first.id) == previous_events


def test_down_refuses_unknown_downstream_reference_without_erasing_catalog(
    capability_database: str,
) -> None:
    import psycopg

    registry = CapabilityRegistry(
        PostgresCapabilityRepository(capability_database), ControlledContractTest()
    )
    first = published_query(registry)
    with psycopg.connect(capability_database) as connection:
        connection.execute("""CREATE TABLE public.s4_rollback_reference (
            id uuid, version integer, FOREIGN KEY (id, version)
            REFERENCES platform_capability.catalog(id, version))""")
        connection.execute(
            "INSERT INTO public.s4_rollback_reference VALUES (%s, %s)", (first.id, 1)
        )
    try:
        with pytest.raises(psycopg.Error):
            CapabilityMigrationRunner(capability_database).down()
        assert registry.get(first.id) == first
        assert len(registry.repository.events(first.id)) == 5
    finally:
        with psycopg.connect(capability_database) as connection:
            connection.execute("DROP TABLE public.s4_rollback_reference")
