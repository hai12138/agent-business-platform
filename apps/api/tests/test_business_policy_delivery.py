"""Original local worker/dispatcher/Inbox, on owned PG and explicit subscriptions only."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_schema import BUSINESS, USER
from test_business_policy_write_failures import snapshot

from agent_platform_api.business.policy_commands import RevisePolicy, SetPolicyState
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.events.delivery import EventDispatcher
from agent_platform_api.events.journal import EventJournalConsumer
from agent_platform_api.events.worker import EventDeliveryWorker
from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

pytestmark = pytest.mark.integration
STREAM = "business_policies"


def setup(f, **kwargs):
    journal = PostgresEventJournalRepository(f.pg.dsn)
    return journal, EventDispatcher(PostgresDeliveryRepository(f.pg.dsn),
                                   (EventJournalConsumer(journal),), **kwargs)


def subscribe(dispatcher, **kwargs):
    values = dict(consumer="platform-event-journal", version=1, stream=STREAM,
                  actor_id=USER, trace_id=uuid4())
    return dispatcher.register(**{**values, **kwargs})


def test_explicit_future_and_replay_deduplicate_original_worker_and_preserve_legacy(
    secured_policy, monkeypatch  # noqa: F811
):
    f = secured_policy
    journal, dispatcher = setup(f)
    with psycopg.connect(f.pg.dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_delivery.subscriptions").fetchone() == (0,)
    for options in ({"consumer": "uninstalled"}, {"version": 2}):
        with pytest.raises(CapabilityConflict, match="consumer_not_installed"):
            subscribe(dispatcher, **options)
    future = subscribe(dispatcher)
    assert [d.state for d in dispatcher.deliveries(future.id)] == ["skipped"]
    body = create_request(f)
    result = f.service.command("writer", BUSINESS, "create", body)
    results = [result]
    for operation, request in (
        ("revise", RevisePolicy(**{**body.model_dump(), "expected_etag": 1,
                                  "idempotency_key": uuid4()})),
        ("enable", SetPolicyState(expected_etag=2, idempotency_key=uuid4(), confirmed=True)),
        ("disable", SetPolicyState(expected_etag=3, idempotency_key=uuid4(), confirmed=True)),
    ):
        results.append(f.service.command("writer", BUSINESS, operation, request,
                                         result.receipt.policy_id))
    with psycopg.connect(f.pg.dsn) as c:
        before = snapshot(c)
    seen, consume = [], EventJournalConsumer.consume

    def observe(consumer, event):
        seen.append((event.stream, event.id))
        consume(consumer, event)

    monkeypatch.setattr(EventJournalConsumer, "consume", observe)
    assert dispatcher.scan(future.id) == 4 and dispatcher.scan(future.id) == 0
    worker = EventDeliveryWorker(dispatcher, (future.id,))
    assert [d.state for d in worker.run_once()] == ["delivered"] * 4
    expected_fields = {"command_id", "actor_id", "business_id", "policy_id", "operation",
                       "definition_version", "head_etag", "enabled", "applied_at",
                       "authority_version", "trace_id"}
    for event, result in zip(journal.events(), results, strict=True):
        assert event.stream == STREAM and event.id == result.command_id
        assert set(event.payload) == expected_fields
        assert event.payload["command_id"] == str(event.id)
        for key in ("actor_id", "business_id", "policy_id", "operation", "definition_version",
                    "head_etag", "enabled"):
            assert event.payload[key] == result.receipt.model_dump(mode="json")[key]
        assert datetime.fromisoformat(event.payload["applied_at"]) == result.receipt.applied_at
    replay = subscribe(dispatcher, start_policy="replay_existing")
    _, restarted = setup(f)
    assert len(EventDeliveryWorker(restarted, (future.id, replay.id)).run_once()) == 5
    assert EventDeliveryWorker(restarted, (future.id, replay.id)).run_once() == ()
    assert len(journal.events()) == len(seen) == len(set(seen)) == 5
    legacy = subscribe(dispatcher, stream="identity_organization")
    fresh = f.identities.create_platform_user()
    assert len(EventDeliveryWorker(dispatcher, (legacy.id,)).run_once()) == 1
    assert journal.events()[-1].payload["aggregate_id"] == str(fresh.id)
    with psycopg.connect(f.pg.dsn) as c:
        assert snapshot(c) == before
        assert c.execute("SELECT count(*) FROM platform_delivery.inbox WHERE stream=%s",
                         (STREAM,)).fetchone() == (5,)


@pytest.mark.parametrize("stage", ["journal", "inbox", "delivery", "attempt"])
def test_original_delivery_transaction_rolls_back_effect_and_dedup_receipt(
    secured_policy, monkeypatch, stage  # noqa: F811
):
    f, now = secured_policy, datetime.now(UTC) + timedelta(seconds=30)
    journal, dispatcher = setup(f, clock=lambda: now)
    subscription = subscribe(dispatcher)
    f.service.command("writer", BUSINESS, "create", create_request(f))
    with psycopg.connect(f.pg.dsn) as c:
        before = snapshot(c)
    dispatcher.scan(subscription.id)
    prefixes = {"journal": "INSERT INTO platform_event_journal.entries",
                "inbox": "INSERT INTO platform_delivery.inbox",
                "delivery": "UPDATE platform_delivery.deliveries SET state='delivered'",
                "attempt": "INSERT INTO platform_delivery.attempts"}
    execute, failures = psycopg.Connection.execute, []

    def fail_once(c, query, *args, **kwargs):
        if (not failures and isinstance(query, str)
            and query.strip().startswith(prefixes[stage])):
            failures.append(stage)
            return execute(c, "SELECT 1/0")
        return execute(c, query, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", fail_once)
        failed = dispatcher.dispatch_one(subscription.id)
    assert failures == [stage] and failed.state == "retry" and failed.attempts == 1
    assert journal.events() == () and dispatcher.dispatch_one(subscription.id) is None
    with psycopg.connect(f.pg.dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_delivery.inbox").fetchone() == (0,)
        assert snapshot(c) == before
    now += timedelta(seconds=60)
    assert dispatcher.dispatch_one(subscription.id).state == "delivered"
    assert dispatcher.dispatch_one(subscription.id) is None and len(journal.events()) == 1
    assert [a["outcome"] for a in dispatcher.attempts(subscription.id)] == ["retry", "delivered"]
    with psycopg.connect(f.pg.dsn) as c:
        assert snapshot(c) == before
