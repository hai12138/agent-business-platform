from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_capability_invocation import action_command
from test_capability_invocation import invocation_database as invocation_database

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.invocation import InvocationLedger
from agent_platform_api.capability.operations import CapabilityOperation
from agent_platform_api.persistence.capability_operation_migrations import (
    CapabilityOperationMigrationRunner,
)
from agent_platform_api.persistence.capability_operation_repository import (
    PostgresCapabilityOperationRepository,
)
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def operation_database(invocation_database: str) -> Iterator[str]:
    runner = CapabilityOperationMigrationRunner(invocation_database)
    runner.up()
    try:
        yield invocation_database
    finally:
        runner.down()


def test_durable_operation_keeps_exact_intent_and_does_not_requeue_claimed_work(
    operation_database: str,
) -> None:
    invocation = InvocationLedger(PostgresInvocationRepository(operation_database)).enqueue(
        action_command()
    )
    repository = PostgresCapabilityOperationRepository(operation_database)
    now = datetime.now(UTC)
    queued = CapabilityOperation(
        id=uuid4(),
        request_id=uuid4(),
        kind="reconcile",
        invocation_id=invocation.id,
        expected_revision=invocation.revision,
        actor=Subject(uuid4(), SubjectKind.HUMAN),
        trace_id=uuid4(),
        created_at=now,
        updated_at=now,
    )
    assert repository.save(queued, None) == queued
    assert repository.find(queued.request_id) == queued
    assert repository.pending(1) == (queued,)
    claimed = repository.save(queued.model_copy(update={"revision": 2, "state": "running"}), 1)
    restarted = PostgresCapabilityOperationRepository(operation_database)
    assert restarted.get(queued.id) == claimed
    assert restarted.pending() == ()
    with pytest.raises(CapabilityConflict):
        repository.save(claimed.model_copy(update={"revision": 3, "state": "queued"}), 2)
    with pytest.raises(CapabilityConflict):
        repository.save(
            claimed.model_copy(
                update={
                    "revision": 3,
                    "state": "unknown",
                    "actor": Subject(uuid4(), SubjectKind.HUMAN),
                }
            ),
            2,
        )
    unknown = repository.save(claimed.model_copy(update={"revision": 3, "state": "unknown"}), 2)
    assert restarted.pending() == ()
    assert repository.events(queued.id) == (queued, claimed, unknown)
    from agent_platform_api.events.delivery import EventDispatcher
    from agent_platform_api.events.journal import EventJournalConsumer
    from agent_platform_api.persistence.delivery_migrations import DeliveryMigrationRunner
    from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
    from agent_platform_api.persistence.journal_migrations import JournalMigrationRunner
    from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

    delivery_migration = DeliveryMigrationRunner(operation_database)
    journal_migration = JournalMigrationRunner(operation_database)
    delivery_migration.up()
    journal_migration.up()
    try:
        journal = PostgresEventJournalRepository(operation_database)
        dispatcher = EventDispatcher(
            PostgresDeliveryRepository(operation_database), (EventJournalConsumer(journal),)
        )
        subscription = dispatcher.register(
            consumer="platform-event-journal",
            version=1,
            stream="capability_operations",
            actor_id=queued.actor.id,
            trace_id=uuid4(),
            start_policy="replay_existing",
        )
        assert dispatcher.scan(subscription.id) == 3
        for _ in range(3):
            assert dispatcher.dispatch_one(subscription.id) is not None
        assert [event.payload["state"] for event in journal.events()] == [
            "queued",
            "running",
            "unknown",
        ]
        assert repository.events(queued.id) == (queued, claimed, unknown)
    finally:
        journal_migration.down()
        delivery_migration.down()
    assert (
        InvocationLedger(PostgresInvocationRepository(operation_database)).get(invocation.id)
        == invocation
    )


def test_operation_and_outbox_abort_together_and_migration_restricts_rollback(
    operation_database: str,
) -> None:
    import psycopg

    invocation = InvocationLedger(PostgresInvocationRepository(operation_database)).enqueue(
        action_command()
    )
    repository = PostgresCapabilityOperationRepository(operation_database)
    now = datetime.now(UTC)
    queued = CapabilityOperation(
        id=uuid4(),
        request_id=uuid4(),
        kind="compensate",
        invocation_id=invocation.id,
        expected_revision=1,
        actor=Subject(uuid4(), SubjectKind.HUMAN),
        trace_id=uuid4(),
        created_at=now,
        updated_at=now,
    )
    with pytest.raises(RuntimeError, match="abort_fixture_transaction"):
        with repository.transaction():
            repository.save(queued, None)
            raise RuntimeError("abort_fixture_transaction")
    assert repository.find(queued.request_id) is None and repository.events(queued.id) == ()
    repository.save(queued, None)
    runner = CapabilityOperationMigrationRunner(operation_database)
    runner.up()
    with psycopg.connect(operation_database) as connection:
        connection.execute(
            "CREATE TABLE public.s4_operation_rollback_reference "
            "(id uuid REFERENCES platform_capability_operation.operations(id))"
        )
        connection.execute(
            "INSERT INTO public.s4_operation_rollback_reference VALUES (%s)", (queued.id,)
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert repository.get(queued.id) == queued and repository.events(queued.id) == (queued,)
    finally:
        with psycopg.connect(operation_database) as connection:
            connection.execute("DROP TABLE public.s4_operation_rollback_reference")
    runner.down()
    runner.up()
    assert repository.pending() == ()
