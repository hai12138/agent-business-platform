from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_s4_event_delivery import delivery_database as delivery_database

from agent_platform_api.capability.errors import CapabilityNotFound
from agent_platform_api.events.delivery import EventDispatcher
from agent_platform_api.events.journal import EventJournalConsumer
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence import connection as connection_module
from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def _setup(dsn: str):  # type: ignore[no-untyped-def]
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    dispatcher = EventDispatcher(
        PostgresDeliveryRepository(dsn),
        (EventJournalConsumer(PostgresEventJournalRepository(dsn)),),
    )
    subscription = dispatcher.register(
        consumer="platform-event-journal",
        version=1,
        stream="identity_organization",
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    return identities, dispatcher, subscription


def test_new_events_are_still_scanned_and_an_idle_scan_inserts_nothing(
    delivery_database: str,
) -> None:
    identities, dispatcher, subscription = _setup(delivery_database)
    assert dispatcher.scan(subscription.id) == 0
    identities.create_platform_user()
    assert dispatcher.scan(subscription.id) >= 1
    assert dispatcher.scan(subscription.id) == 0
    assert any(item.state == "pending" for item in dispatcher.deliveries(subscription.id))


def test_an_idle_scan_never_takes_the_exclusive_latch(
    delivery_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _identities, dispatcher, subscription = _setup(delivery_database)
    assert dispatcher.scan(subscription.id) == 0
    modes: list[str] = []
    original = connection_module._security_latch

    def spy(connection, exclusive):  # type: ignore[no-untyped-def]
        result = original(connection, exclusive)
        modes.append(result[1])
        return result

    monkeypatch.setattr(connection_module, "_security_latch", spy)
    assert dispatcher.scan(subscription.id) == 0
    assert modes and set(modes) == {"share"}


def test_unknown_subscription_fails_as_before(delivery_database: str) -> None:
    _identities, dispatcher, _subscription = _setup(delivery_database)
    with pytest.raises(CapabilityNotFound):
        dispatcher.scan(uuid4())
