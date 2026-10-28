"""Explicit installed-local-consumer worker; never registers or replays subscriptions."""

import argparse
import os
import time
from collections.abc import Sequence
from uuid import UUID

from agent_platform_api.capability.errors import CapabilityConflict

from .delivery import Delivery, EventDispatcher


class EventDeliveryWorker:
    def __init__(self, dispatcher: EventDispatcher, subscriptions: tuple[UUID, ...]) -> None:
        if not 1 <= len(subscriptions) <= 32 or len(set(subscriptions)) != len(subscriptions):
            raise CapabilityConflict("invalid_worker_subscriptions")
        self.dispatcher, self.subscriptions = dispatcher, subscriptions
        self.offset = 0

    def run_once(self, limit: int = 100) -> tuple[Delivery, ...]:
        if not 1 <= limit <= 100:
            raise CapabilityConflict("invalid_worker_limit")
        ordered = self.subscriptions[self.offset :] + self.subscriptions[: self.offset]
        self.offset = (self.offset + 1) % len(self.subscriptions)
        for subscription in ordered:
            self.dispatcher.scan(subscription)
        active = list(ordered)
        results: list[Delivery] = []
        while active and len(results) < limit:
            subscription = active.pop(0)
            delivery = self.dispatcher.dispatch_one(subscription)
            if delivery is not None:
                results.append(delivery)
                if delivery.state == "delivered":
                    active.append(subscription)
        return tuple(results)


def build_installed_delivery(dsn: str, subscriptions: tuple[UUID, ...]) -> EventDeliveryWorker:
    """The consumers already registered for local delivery. This adds no new consumer."""
    from agent_platform_api.model_governance.events import ModelMetadataConsumer
    from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
    from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

    from .journal import EventJournalConsumer

    return EventDeliveryWorker(
        EventDispatcher(
            PostgresDeliveryRepository(dsn),
            (
                EventJournalConsumer(PostgresEventJournalRepository(dsn)),
                ModelMetadataConsumer(PostgresEventJournalRepository(dsn)),
            ),
        ),
        subscriptions,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subscription", type=UUID, action="append", required=True)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--poll", action="store_true")
    args = parser.parse_args(argv)
    try:
        if os.environ.get("PLATFORM_EVENT_DELIVERY") != "enabled":
            raise ValueError("event_delivery_not_enabled")
        worker = build_installed_delivery(
            os.environ["PLATFORM_DATABASE_URL"], tuple(args.subscription)
        )
        while True:
            for delivery in worker.run_once(args.limit):
                print(f"{delivery.id} {delivery.state}", flush=True)
            if not args.poll:
                return 0
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    except Exception:
        print("FAIL: event delivery unavailable; durable events retained", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
