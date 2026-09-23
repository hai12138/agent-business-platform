from collections.abc import Iterator
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.events.delivery import EventDispatcher
from agent_platform_api.events.journal import EventJournalConsumer
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.delivery_migrations import DeliveryMigrationRunner
from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
from agent_platform_api.persistence.fact_migrations import FactOutboxMigrationRunner
from agent_platform_api.persistence.fact_outbox_repository import PostgresFactOutboxRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.journal_migrations import JournalMigrationRunner
from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def delivery_database(database: str) -> Iterator[str]:  # noqa: F811
    facts, deliveries, journal = (
        FactOutboxMigrationRunner(database),
        DeliveryMigrationRunner(database),
        JournalMigrationRunner(database),
    )
    facts.up()
    deliveries.up()
    journal.up()
    try:
        yield database
    finally:
        journal.down()
        deliveries.down()
        facts.down()


def test_new_consumer_skips_history_and_consumes_future_fact_once_atomically(
    delivery_database: str,
) -> None:
    dsn = delivery_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    journal = PostgresEventJournalRepository(dsn)
    dispatcher = EventDispatcher(PostgresDeliveryRepository(dsn), (EventJournalConsumer(journal),))
    subscription = dispatcher.register(
        consumer="platform-event-journal",
        version=1,
        stream="identity_organization",
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    fresh = identities.create_platform_user()
    before = PostgresFactOutboxRepository(dsn).events()
    assert dispatcher.scan(subscription.id) == 1
    assert dispatcher.scan(subscription.id) == 0
    delivered = dispatcher.dispatch_one(subscription.id)
    assert delivered is not None and delivered.state == "delivered"
    assert dispatcher.dispatch_one(subscription.id) is None
    effects = journal.events()
    assert len(effects) == 1
    assert effects[0].payload["aggregate_id"] == str(fresh.id)
    assert PostgresFactOutboxRepository(dsn).events() == before
    assert [item.state for item in dispatcher.deliveries(subscription.id)] == [
        "skipped",
        "delivered",
    ]
    replay = dispatcher.register(
        consumer="platform-event-journal",
        version=1,
        stream="identity_organization",
        actor_id=owner.id,
        trace_id=uuid4(),
        start_policy="replay_existing",
    )
    assert dispatcher.scan(replay.id) == 2
    assert dispatcher.dispatch_one(replay.id) is not None
    assert dispatcher.dispatch_one(replay.id) is not None
    assert len(journal.events()) == 2


def test_consumer_unavailability_has_bounded_retry_blocks_overtaking_and_recovers(
    delivery_database: str,
) -> None:
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC) + timedelta(seconds=1)
    identities = IdentityService(PostgresIdentityRepository(delivery_database))
    owner = identities.create_platform_user()
    journal = PostgresEventJournalRepository(delivery_database)
    dispatcher = EventDispatcher(
        PostgresDeliveryRepository(delivery_database),
        (EventJournalConsumer(journal),),
        clock=lambda: now,
    )
    subscription = dispatcher.register(
        consumer="platform-event-journal",
        version=1,
        stream="identity_organization",
        actor_id=owner.id,
        trace_id=uuid4(),
        max_attempts=2,
    )
    identities.create_platform_user()
    identities.create_platform_user()
    assert dispatcher.scan(subscription.id) == 2
    JournalMigrationRunner(delivery_database).down()
    first = dispatcher.dispatch_one(subscription.id)
    assert first is not None and first.state == "retry" and first.attempts == 1
    assert dispatcher.dispatch_one(subscription.id) is None
    now += timedelta(seconds=60)
    second = dispatcher.dispatch_one(subscription.id)
    assert second is not None and second.id == first.id and second.state == "dead"
    assert dispatcher.dispatch_one(subscription.id) is None
    JournalMigrationRunner(delivery_database).up()
    assert journal.events() == ()
    dispatcher.recover(
        subscription.id,
        second.id,
        expected_revision=second.revision,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    recovered = dispatcher.dispatch_one(subscription.id)
    assert recovered is not None and recovered.state == "delivered" and recovered.attempts == 3
    assert dispatcher.dispatch_one(subscription.id) is not None
    assert len(journal.events()) == 2
    assert [attempt["outcome"] for attempt in dispatcher.attempts(subscription.id)] == [
        "retry",
        "dead",
        "recovered",
        "delivered",
        "delivered",
    ]


def test_legacy_stream_replay_is_explicit_and_preserves_original_facts(
    delivery_database: str,
) -> None:
    from business_fixtures import structurally_ready_blueprint

    from agent_platform_api.business.domain import Blueprint
    from agent_platform_api.business.service import ModelingService
    from agent_platform_api.events.delivery import Stream
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository
    from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
    from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
    from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
    from agent_platform_api.persistence.runtime_migrations import RuntimeMigrationRunner
    from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
    from agent_platform_api.runtime.service import RuntimeService

    dsn = delivery_database
    business_migration, runtime_migration = (
        BusinessMigrationRunner(dsn),
        RuntimeMigrationRunner(dsn),
    )
    business_migration.up()
    runtime_migration.up()
    try:
        identities = IdentityService(PostgresIdentityRepository(dsn))
        owner = identities.create_platform_user()
        issuer = "https://replay.example.test"
        identities.register_identity_provider(name="Replay fixture", issuer=issuer)
        identities.bind_identity(platform_user_id=owner.id, issuer=issuer, subject="owner")
        access, roles = PostgresAccessRepository(dsn), PostgresPlatformRoleRepository(dsn)
        access.bootstrap(owner.id, trusted_issuer=issuer)
        versions = PostgresBusinessRepository(dsn)
        modeling = ModelingService(versions)
        data = structurally_ready_blueprint().model_dump(mode="json")
        data.update(
            schema_version="2", runtime_definition={"human_tasks": [], "status_mappings": []}
        )
        business = modeling.create(
            Blueprint.model_validate(data), actor_id=owner.id, trace_id=uuid4()
        )
        version = modeling.freeze(business.id, 1, actor_id=owner.id, trace_id=uuid4())
        runtime = PostgresRuntimeRepository(dsn)
        RuntimeService(runtime, versions).deploy(
            business.id, version.id, actor_id=owner.id, key="replay", trace_id=uuid4()
        )
        before = (
            roles.list_outbox_events(),
            access.list_events(),
            versions.events(business.id),
            runtime.outbox(),
        )
        assert all(before)
        journal = PostgresEventJournalRepository(dsn)
        dispatcher = EventDispatcher(
            PostgresDeliveryRepository(dsn), (EventJournalConsumer(journal),)
        )
        streams: tuple[Stream, ...] = ("roles", "access", "business", "workflow")
        for stream in streams:
            future = dispatcher.register(
                consumer="platform-event-journal",
                version=1,
                stream=stream,
                actor_id=owner.id,
                trace_id=uuid4(),
            )
            assert dispatcher.scan(future.id) == 0
            assert dispatcher.dispatch_one(future.id) is None
            replay = dispatcher.register(
                consumer="platform-event-journal",
                version=1,
                stream=stream,
                actor_id=owner.id,
                trace_id=uuid4(),
                start_policy="replay_existing",
            )
            count = dispatcher.scan(replay.id)
            assert count > 0
            for _ in range(count):
                delivered = dispatcher.dispatch_one(replay.id)
                assert delivered is not None and delivered.state == "delivered"
            assert dispatcher.scan(replay.id) == 0
        assert {event.stream for event in journal.events()} == set(streams)
        assert (
            roles.list_outbox_events(),
            access.list_events(),
            versions.events(business.id),
            runtime.outbox(),
        ) == before
    finally:
        runtime_migration.down()
        business_migration.down()


def test_journal_deduplicates_identical_facts_but_rejects_conflicting_event_payload(
    delivery_database: str,
) -> None:
    from agent_platform_api.capability.errors import CapabilityConflict
    from agent_platform_api.events.delivery import EventEnvelope

    journal = PostgresEventJournalRepository(delivery_database)
    event = EventEnvelope(id=uuid4(), stream="workflow", payload={"state": "pending"})
    journal.record(event)
    journal.record(event)
    with pytest.raises(CapabilityConflict, match="event_identity_conflict"):
        journal.record(event.model_copy(update={"payload": {"state": "succeeded"}}))
    assert journal.events() == (event,)


def test_delivery_rollback_refuses_unknown_reference_and_keeps_consumption_available(
    delivery_database: str,
) -> None:
    import psycopg

    dsn = delivery_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    journal = PostgresEventJournalRepository(dsn)
    dispatcher = EventDispatcher(PostgresDeliveryRepository(dsn), (EventJournalConsumer(journal),))
    subscription = dispatcher.register(
        consumer="platform-event-journal",
        version=1,
        stream="identity_organization",
        actor_id=owner.id,
        trace_id=uuid4(),
        start_policy="replay_existing",
    )
    assert dispatcher.scan(subscription.id) == 1
    with psycopg.connect(dsn) as connection:
        connection.execute("""CREATE TABLE public.s4_delivery_rollback_reference (
            subscription_id uuid REFERENCES platform_delivery.subscriptions(id))""")
        connection.execute(
            "INSERT INTO public.s4_delivery_rollback_reference VALUES (%s)",
            (subscription.id,),
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            DeliveryMigrationRunner(dsn).down()
        DeliveryMigrationRunner(dsn).up()
        delivered = dispatcher.dispatch_one(subscription.id)
        assert delivered is not None and delivered.state == "delivered"
        assert len(journal.events()) == 1
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("DROP TABLE public.s4_delivery_rollback_reference")


def test_concurrent_dispatchers_share_one_consumer_receipt_and_effect(
    delivery_database: str,
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    identities = IdentityService(PostgresIdentityRepository(delivery_database))
    owner = identities.create_platform_user()
    journal = PostgresEventJournalRepository(delivery_database)
    dispatcher = EventDispatcher(
        PostgresDeliveryRepository(delivery_database),
        (EventJournalConsumer(journal),),
    )
    subscription = dispatcher.register(
        consumer="platform-event-journal",
        version=1,
        stream="identity_organization",
        actor_id=owner.id,
        trace_id=uuid4(),
        start_policy="replay_existing",
    )
    assert dispatcher.scan(subscription.id) == 1
    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = tuple(workers.map(dispatcher.dispatch_one, (subscription.id, subscription.id)))
    assert sum(outcome is not None for outcome in outcomes) == 1
    assert len(journal.events()) == len(dispatcher.attempts(subscription.id)) == 1
