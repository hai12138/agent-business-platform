from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from pydantic import Field, JsonValue

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.models import ContractModel

Stream = Literal[
    "notification_channels",
    "plugins",
    "content",
    "model_governance",
    "identity_organization",
    "roles",
    "access",
    "business",
    "business_policies",
    "workflow",
    "capabilities",
    "integrations",
    "invocations",
    "egress",
    "discovery",
    "capability_tests",
    "callbacks",
    "capability_operations",
    "discovery_jobs",
]


class EventEnvelope(ContractModel):
    id: UUID
    stream: Stream
    schema_version: Literal[1] = 1
    payload: dict[str, JsonValue]


class Subscription(ContractModel):
    id: UUID
    consumer: str = Field(min_length=1, max_length=100)
    version: int = Field(ge=1)
    stream: Stream
    start_policy: Literal["future_only", "replay_existing"] = "future_only"
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    enabled: bool = True
    max_attempts: int = Field(default=3, ge=1, le=10)


class Delivery(ContractModel):
    id: UUID
    sequence: int
    subscription_id: UUID
    revision: int
    state: Literal["pending", "skipped", "delivered", "retry", "dead"]
    attempts: int
    next_attempt_at: datetime
    event: EventEnvelope


class LocalConsumer(Protocol):
    name: str
    version: int

    def consume(self, event: EventEnvelope) -> None: ...


class DeliveryRepository(Protocol):
    def require_dispatch_boundary(self) -> None: ...
    def transaction(self) -> AbstractContextManager[None]: ...
    def register(self, subscription: Subscription) -> Subscription: ...
    def subscription(self, subscription_id: UUID) -> Subscription: ...
    def peek(self, subscription_id: UUID) -> Subscription: ...
    def has_unscanned(self, subscription: Subscription) -> bool: ...
    def scan(self, subscription: Subscription, state: Literal["pending", "skipped"]) -> int: ...
    def next(self, subscription_id: UUID) -> Delivery | None: ...
    def received(self, subscription: Subscription, event: EventEnvelope) -> bool: ...
    def acknowledge(self, subscription: Subscription, delivery: Delivery) -> Delivery: ...
    def deliveries(self, subscription_id: UUID) -> tuple[Delivery, ...]: ...
    def failed(self, delivery: Delivery, subscription: Subscription, now: datetime) -> Delivery: ...
    def recover(
        self, delivery_id: UUID, expected: int, actor_id: UUID, trace_id: UUID, now: datetime
    ) -> Delivery: ...
    def attempts(self, subscription_id: UUID) -> tuple[dict[str, object], ...]: ...


class EventDispatcher:
    """Installed local consumers only; never invokes a network effect inside this transaction."""

    def __init__(
        self,
        repository: DeliveryRepository,
        consumers: tuple[LocalConsumer, ...],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.repository = repository
        self.clock = clock
        self.consumers = {(consumer.name, consumer.version): consumer for consumer in consumers}
        if len(self.consumers) != len(consumers):
            raise CapabilityConflict("ambiguous_consumer_version")

    def register(
        self,
        *,
        consumer: str,
        version: int,
        stream: Stream,
        actor_id: UUID,
        trace_id: UUID,
        start_policy: Literal["future_only", "replay_existing"] = "future_only",
        max_attempts: int = 3,
    ) -> Subscription:
        if (consumer, version) not in self.consumers:
            raise CapabilityConflict("consumer_not_installed")
        value = Subscription(
            id=uuid4(),
            consumer=consumer,
            version=version,
            stream=stream,
            actor_id=actor_id,
            trace_id=trace_id,
            start_policy=start_policy,
            created_at=datetime.now(UTC),
            max_attempts=max_attempts,
        )
        with self.repository.transaction():
            self.repository.register(value)
            if start_policy == "future_only":
                self.repository.scan(value, "skipped")
        return value

    def scan(self, subscription_id: UUID) -> int:
        # Read-only check under the shared latch first: the exclusive transaction below runs only
        # when some source event has no delivery row yet, so an idle stream never takes it.
        peeked = self.repository.peek(subscription_id)
        self._consumer(peeked)
        if not self.repository.has_unscanned(peeked):
            return 0
        with self.repository.transaction():
            subscription = self.repository.subscription(subscription_id)
            self._consumer(subscription)
            return self.repository.scan(subscription, "pending")

    def deliveries(self, subscription_id: UUID) -> tuple[Delivery, ...]:
        self.repository.subscription(subscription_id)
        return self.repository.deliveries(subscription_id)

    def dispatch_one(self, subscription_id: UUID) -> Delivery | None:
        self.repository.require_dispatch_boundary()
        delivery: Delivery | None = None
        try:
            with self.repository.transaction():
                subscription = self.repository.subscription(subscription_id)
                consumer = self._consumer(subscription)
                delivery = self.repository.next(subscription_id)
                if (
                    delivery is None
                    or delivery.state == "dead"
                    or delivery.next_attempt_at > self.clock()
                ):
                    return None
                if not self.repository.received(subscription, delivery.event):
                    consumer.consume(delivery.event)
                return self.repository.acknowledge(subscription, delivery)
        except Exception:
            if delivery is None:
                raise
            # Consumer effect and receipt rolled back together. Persist only a normalized failure.
            return self.repository.failed(delivery, subscription, self.clock())

    def attempts(self, subscription_id: UUID) -> tuple[dict[str, object], ...]:
        self.repository.subscription(subscription_id)
        return self.repository.attempts(subscription_id)

    def recover(
        self,
        subscription_id: UUID,
        delivery_id: UUID,
        *,
        expected_revision: int,
        actor_id: UUID,
        trace_id: UUID,
    ) -> Delivery:
        with self.repository.transaction():
            subscription = self.repository.subscription(subscription_id)
            self._consumer(subscription)
            if not any(
                item.id == delivery_id for item in self.repository.deliveries(subscription_id)
            ):
                raise CapabilityConflict("delivery_not_in_subscription")
            return self.repository.recover(
                delivery_id, expected_revision, actor_id, trace_id, self.clock()
            )

    def _consumer(self, subscription: Subscription) -> LocalConsumer:
        consumer = self.consumers.get((subscription.consumer, subscription.version))
        if not subscription.enabled or consumer is None:
            raise CapabilityConflict("consumer_unavailable")
        return consumer
