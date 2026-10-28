"""Actual product CLI, installed local consumers and SQL on owned disposable infrastructure.

No gateway/provider/Keycloak server, new consumer, workflow write or engine-private SQL is used.
Flowable is observed only through its public adapter on a separate verified owned PostgreSQL.
"""

import json
import os
from collections.abc import Callable
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from platform_delivery_owned_fixtures import DELIVERY_TABLES, FACT_TABLES, DeliveryScenario
from platform_delivery_owned_fixtures import delivery_flowable as delivery_flowable
from platform_delivery_owned_fixtures import delivery_scenario as delivery_scenario
from tools.business_policy_owned_workflow import OwnedWorkflow

from agent_platform_api.events.worker import build_installed_delivery
from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.environ.get("T23_OWNED_INTEGRATION") != "1",
                       reason="T23 owned PG/Flowable integration opt-in required"),
]


def test_product_cli_consumes_both_installed_consumers_and_preserves_unselected_after_restart(
    delivery_scenario: DeliveryScenario, delivery_flowable: OwnedWorkflow,
    request: pytest.FixtureRequest,
) -> None:
    case, engine = delivery_scenario, delivery_flowable
    case.pg.verify()
    engine.verify()
    assert case.pg.container_id != engine.database.container_id
    assert case.pg.volume != engine.database.volume and case.pg.port != engine.database.port
    adapter_factory: Callable[[], Any] = engine.adapter
    adapter = adapter_factory()
    before_health = adapter.health(str(uuid4()))
    assert before_health.error is None and before_health.engine_version in {"8.0.0", "8.0.0.0"}

    # Older facts exist before future-only registration and must stay skipped.
    old_model = case.model()
    identity = case.register("platform-event-journal", "identity_organization")
    metadata = case.register("model-metadata-journal", "model_governance")
    unselected = case.register("platform-event-journal", "model_governance")
    fresh_model = case.model()
    fresh_user = case.secured.identities.create_platform_user()
    dispatcher = build_installed_delivery(case.dsn, (identity.id, metadata.id)).dispatcher
    # Retain a real pending delivery in the unselected subscription, not only an empty list.
    assert dispatcher.scan(unselected.id) == 1
    untouched = case.subscription_snapshot(unselected.id)
    assert [item.state for item in untouched[1]] == ["skipped", "pending"]
    selected_before = tuple(case.subscription_snapshot(item.id) for item in (identity, metadata))
    facts = case.snapshot(FACT_TABLES)
    before = case.snapshot(DELIVERY_TABLES)

    assert "delivery" not in case.run((identity.id, metadata.id), enabled=False)
    assert case.snapshot(FACT_TABLES) == facts and case.snapshot(DELIVERY_TABLES) == before
    assert tuple(case.subscription_snapshot(item.id) for item in (identity, metadata)) == (
        selected_before
    )
    assert case.run((identity.id, metadata.id)).endswith("delivery completed=2\n")

    journal = PostgresEventJournalRepository(case.dsn).events()
    assert {(item.stream, item.payload["aggregate_id"]) for item in journal} == {
        ("identity_organization", str(fresh_user.id)), ("model_governance", str(fresh_model)),
    }
    assert all(item.payload["aggregate_id"] != str(old_model) for item in journal)
    for subscription in (identity, metadata):
        deliveries = dispatcher.deliveries(subscription.id)
        assert sum(item.state == "delivered" for item in deliveries) == 1
        assert all(item.state in ("skipped", "delivered") for item in deliveries)
        attempts = dispatcher.attempts(subscription.id)
        assert len(attempts) == 1 and attempts[0]["outcome"] == "delivered"
    with psycopg.connect(case.dsn) as connection:
        rows = connection.execute(
            "SELECT consumer,version,stream,event_id FROM platform_delivery.inbox"
        ).fetchall()
    assert {(row[0], row[1], row[2]) for row in rows} == {
        ("platform-event-journal", 1, "identity_organization"),
        ("model-metadata-journal", 1, "model_governance"),
    }
    assert {row[3] for row in rows} == {item.id for item in journal}
    assert case.subscription_snapshot(unselected.id) == untouched
    assert case.snapshot(FACT_TABLES) == facts
    completed = case.snapshot(DELIVERY_TABLES)

    # Each invocation is a fresh product process, then PostgreSQL itself is restarted.
    assert case.run((identity.id, metadata.id)).endswith("delivery completed=0\n")
    assert case.snapshot(DELIVERY_TABLES) == completed
    case.pg.restart()
    assert case.run((identity.id, metadata.id)).endswith("delivery completed=0\n")
    assert case.snapshot(DELIVERY_TABLES) == completed and case.snapshot(FACT_TABLES) == facts
    assert case.subscription_snapshot(unselected.id) == untouched

    after_health = adapter.health(str(uuid4()))
    assert after_health.error is None
    assert after_health.engine_version == before_health.engine_version
    engine.verify()
    case.pg.verify()
    request.node.user_properties.append(("t23_public_flowable_observation", json.dumps({
        "before_version": before_health.engine_version,
        "after_version": after_health.engine_version,
        "before_error": before_health.error, "after_error": after_health.error,
        "independent_platform_pg": case.pg.container_id,
        "independent_flowable_pg": engine.database.container_id,
    })))


@pytest.mark.parametrize(("max_attempts", "state"), [(3, "retry"), (1, "dead")])
def test_product_cli_does_not_count_actual_failed_delivery_as_completed(
    delivery_scenario: DeliveryScenario, max_attempts: int, state: str,
) -> None:
    case = delivery_scenario
    # An explicitly misconfigured subscription is rejected by the real installed
    # ModelMetadataConsumer. No invented consumer, mutated fact or fake result is injected.
    subscription = case.register("model-metadata-journal", "identity_organization",
                                 max_attempts=max_attempts)
    case.secured.identities.create_platform_user()
    facts = case.snapshot(FACT_TABLES)

    assert case.run((subscription.id,)).endswith("delivery completed=0\n")

    dispatcher = build_installed_delivery(case.dsn, (subscription.id,)).dispatcher
    failed = [item for item in dispatcher.deliveries(subscription.id) if item.state != "skipped"]
    assert len(failed) == 1 and failed[0].state == state and failed[0].attempts == 1
    attempts = dispatcher.attempts(subscription.id)
    assert len(attempts) == 1 and attempts[0]["outcome"] == state
    assert PostgresEventJournalRepository(case.dsn).events() == ()
    with psycopg.connect(case.dsn) as connection:
        assert connection.execute("SELECT count(*) FROM platform_delivery.inbox").fetchone() == (0,)
    assert case.snapshot(FACT_TABLES) == facts
    if state == "dead":
        retained = case.snapshot(DELIVERY_TABLES)
        assert case.run((subscription.id,)).endswith("delivery completed=0\n")
        assert case.snapshot(DELIVERY_TABLES) == retained and case.snapshot(FACT_TABLES) == facts
