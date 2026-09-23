import os
import subprocess
import sys
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_s4_event_delivery import delivery_database as delivery_database

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.events.delivery import EventDispatcher
from agent_platform_api.events.journal import EventJournalConsumer
from agent_platform_api.events.worker import EventDeliveryWorker
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
from agent_platform_api.persistence.fact_outbox_repository import PostgresFactOutboxRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_explicit_worker_preserves_history_bounds_delivery_and_restarts_without_duplicate(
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
    fresh = tuple(identities.create_platform_user() for _ in range(2))
    facts = PostgresFactOutboxRepository(dsn).events()
    command = [
        sys.executable,
        "-m",
        "agent_platform_api.events.worker",
        "--subscription",
        str(subscription.id),
        "--limit",
        "1",
    ]
    environment = {**os.environ, "PLATFORM_DATABASE_URL": dsn, "PYTHONPATH": "apps/api"}
    environment.pop("PLATFORM_EVENT_DELIVERY", None)
    denied = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=20)
    assert denied.returncode == 1 and "durable events retained" in denied.stdout
    assert journal.events() == ()
    environment["PLATFORM_EVENT_DELIVERY"] = "enabled"
    first = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=20)
    assert first.returncode == 0, first.stdout + first.stderr
    assert len(journal.events()) == 1
    second = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=20)
    assert second.returncode == 0, second.stdout + second.stderr
    assert {event.payload["aggregate_id"] for event in journal.events()} == {
        str(user.id) for user in fresh
    }
    third = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=20)
    assert third.returncode == 0 and third.stdout == ""
    assert len(dispatcher.attempts(subscription.id)) == 2
    assert [item.state for item in dispatcher.deliveries(subscription.id)] == [
        "skipped",
        "delivered",
        "delivered",
    ]
    assert PostgresFactOutboxRepository(dsn).events() == facts
    assert "postgresql" not in first.stdout + first.stderr


@pytest.mark.parametrize("scenario", ["disabled", "uninstalled", "duplicate", "empty", "limit"])
def test_worker_invalid_configuration_cannot_consume_or_register_history(
    delivery_database: str, scenario: str
) -> None:
    from datetime import UTC, datetime

    from agent_platform_api.events.delivery import Subscription

    identities = IdentityService(PostgresIdentityRepository(delivery_database))
    owner = identities.create_platform_user()
    journal = PostgresEventJournalRepository(delivery_database)
    repository = PostgresDeliveryRepository(delivery_database)
    dispatcher = EventDispatcher(repository, (EventJournalConsumer(journal),))
    subscription = repository.register(
        Subscription(
            id=uuid4(),
            consumer="not-installed" if scenario == "uninstalled" else "platform-event-journal",
            version=1,
            stream="identity_organization",
            actor_id=owner.id,
            trace_id=uuid4(),
            created_at=datetime.now(UTC),
            enabled=scenario != "disabled",
        )
    )
    configured = (
        (subscription.id, subscription.id)
        if scenario == "duplicate"
        else (() if scenario == "empty" else (subscription.id,))
    )
    with pytest.raises(CapabilityConflict):
        EventDeliveryWorker(dispatcher, configured).run_once(0 if scenario == "limit" else 1)
    assert repository.deliveries(subscription.id) == ()
    assert repository.attempts(subscription.id) == ()
    assert journal.events() == ()
