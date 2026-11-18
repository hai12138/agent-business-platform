from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.events.delivery import Delivery, EventEnvelope, Stream, Subscription

from .connection import platform_connection, platform_shared_latch, require_standalone_dispatch

# Fixed platform-owned queries only. No caller text is substituted into SQL.
_STREAMS: dict[Stream, tuple[str, str]] = {
    "notification_channels": (
        "platform_channel.outbox",
        "SELECT id, payload, sequence AS position FROM platform_channel.outbox",
    ),
    "plugins": (
        "platform_plugins.outbox",
        "SELECT id, payload, sequence AS position FROM platform_plugins.outbox",
    ),
    "content": (
        "platform_content.outbox",
        "SELECT id, payload, sequence AS position FROM platform_content.outbox",
    ),
    "model_governance": (
        "platform_model_governance.outbox",
        "SELECT id, payload, sequence AS position FROM platform_model_governance.outbox",
    ),
    "discovery_jobs": (
        "platform_discovery_job.outbox",
        "SELECT id, payload, sequence AS position FROM platform_discovery_job.outbox",
    ),
    "capability_operations": (
        "platform_capability_operation.outbox",
        "SELECT id, payload, sequence AS position FROM platform_capability_operation.outbox",
    ),
    "identity_organization": (
        "platform_fact.outbox",
        "SELECT id, to_jsonb(e) AS payload, sequence AS position FROM platform_fact.outbox e",
    ),
    "roles": (
        "platform_role.outbox",
        """SELECT id, to_jsonb(e) AS payload,
        row_number() OVER (ORDER BY occurred_at,id) AS position FROM platform_role.outbox e""",
    ),
    "access": (
        "platform_access.outbox",
        """SELECT id, to_jsonb(e) AS payload,
        row_number() OVER (ORDER BY occurred_at,id) AS position FROM platform_access.outbox e""",
    ),
    "business": (
        "platform_business.outbox",
        """SELECT e.id, to_jsonb(a) || to_jsonb(e) AS payload,
        row_number() OVER (ORDER BY e.occurred_at,e.id) AS position
        FROM platform_business.outbox e JOIN platform_business.audit a ON a.id=e.id""",
    ),
    "business_policies": (
        "platform_business_policy.outbox",
        """SELECT o.id, jsonb_build_object(
            'command_id', r.command_id, 'actor_id', r.actor_id, 'business_id', r.business_id,
            'policy_id', r.policy_id, 'operation', r.operation,
            'definition_version', r.definition_version, 'head_etag', r.head_etag,
            'enabled', r.enabled, 'applied_at', r.applied_at,
            'authority_version', a.authority_version, 'trace_id', a.trace_id) AS payload,
            o.sequence AS position FROM platform_business_policy.outbox o
            JOIN platform_business_policy.audit a ON a.id=o.id
            JOIN platform_business_policy.command_receipts r ON r.command_id=a.id""",
    ),
    "workflow": (
        "platform_runtime.outbox",
        """SELECT a.id, to_jsonb(a) AS payload,
        row_number() OVER (ORDER BY a.occurred_at,a.id) AS position
        FROM platform_runtime.outbox e JOIN platform_runtime.events a ON a.id=e.event_id""",
    ),
    "capabilities": (
        "platform_capability.outbox",
        "SELECT id, payload, sequence AS position FROM platform_capability.outbox",
    ),
    "integrations": (
        "platform_integration.outbox",
        "SELECT id, payload, sequence AS position FROM platform_integration.outbox",
    ),
    "invocations": (
        "platform_capability_runtime.outbox",
        "SELECT id, payload, sequence AS position FROM platform_capability_runtime.outbox",
    ),
    "egress": (
        "platform_egress.outbox",
        "SELECT id, payload, sequence AS position FROM platform_egress.outbox",
    ),
    "discovery": (
        "platform_integration.discovery_outbox",
        "SELECT id, payload, sequence AS position FROM platform_integration.discovery_outbox",
    ),
    "capability_tests": (
        "platform_capability_test.outbox",
        "SELECT id, payload || jsonb_build_object('event_type',operation) AS payload, "
        "sequence AS position FROM platform_capability_test.outbox",
    ),
    "callbacks": (
        "platform_capability_callback.outbox",
        "SELECT id, payload, sequence AS position FROM platform_capability_callback.outbox",
    ),
}
_DELIVERY_COLUMNS = (
    "id, sequence, subscription_id, revision, state, attempts, next_attempt_at, payload AS event"
)


class PostgresDeliveryRepository:
    def require_dispatch_boundary(self) -> None:
        require_standalone_dispatch()

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def register(self, subscription: Subscription) -> Subscription:
        subscription = Subscription.model_validate(subscription.model_dump(mode="json"))
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_delivery.subscriptions (id,payload) VALUES (%s,%s)",
                (subscription.id, Jsonb(subscription.model_dump(mode="json"))),
            )
        return subscription

    def subscription(self, subscription_id: UUID) -> Subscription:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_delivery.subscriptions WHERE id=%s FOR UPDATE",
                (subscription_id,),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("subscription_not_found")
        return Subscription.model_validate(row[0])

    def peek(self, subscription_id: UUID) -> Subscription:
        """The subscription without the row lock; the locking read stays in the scan path."""
        with platform_shared_latch(), platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_delivery.subscriptions WHERE id=%s",
                (subscription_id,),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("subscription_not_found")
        return Subscription.model_validate(row[0])

    def has_unscanned(self, subscription: Subscription) -> bool:
        """Read-only: is there a source event without a delivery row for this subscription."""
        table, source = _STREAMS[subscription.stream]
        with platform_shared_latch(), platform_connection(self._dsn) as connection:
            exists = connection.execute("SELECT to_regclass(%s)", (table,)).fetchone()
            if exists is None or exists[0] is None:
                return True  # the scan path reports the unavailable stream exactly as before
            row = connection.execute(
                "SELECT 1 FROM ("
                + source
                + ") source WHERE NOT EXISTS (SELECT 1 FROM platform_delivery.deliveries d "
                "WHERE d.subscription_id=%s AND d.event_id=source.id) LIMIT 1",
                (subscription.id,),
            ).fetchone()
        return row is not None

    def scan(self, subscription: Subscription, state: Literal["pending", "skipped"]) -> int:
        table, source = _STREAMS[subscription.stream]
        with platform_connection(self._dsn) as connection:
            exists = connection.execute("SELECT to_regclass(%s)", (table,)).fetchone()
            if exists is None or exists[0] is None:
                raise CapabilityConflict("event_stream_unavailable")
            # The inserted records, not a high-water cursor, track every immutable event identity.
            query = (
                """WITH inserted AS (
                INSERT INTO platform_delivery.deliveries (id,subscription_id,event_id,payload,state)
                SELECT gen_random_uuid(), %s, source.id,
                    jsonb_build_object('id', source.id, 'stream', %s::text, 'schema_version', 1,
                                       'payload', source.payload), %s
                FROM ("""
                + source
                + """) source ORDER BY source.position
                ON CONFLICT (subscription_id,event_id) DO NOTHING RETURNING id)
                SELECT count(*) FROM inserted"""
            )
            row = connection.execute(
                query, (subscription.id, subscription.stream, state)
            ).fetchone()
        return int(row[0]) if row else 0

    def next(self, subscription_id: UUID) -> Delivery | None:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT "
                + _DELIVERY_COLUMNS
                + """ FROM platform_delivery.deliveries
                WHERE subscription_id=%s AND state NOT IN ('skipped','delivered')
                ORDER BY sequence LIMIT 1 FOR UPDATE""",
                (subscription_id,),
            ).fetchone()
        return Delivery.model_validate(row) if row else None

    def received(self, subscription: Subscription, event: EventEnvelope) -> bool:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """SELECT 1 FROM platform_delivery.inbox
                WHERE consumer=%s AND version=%s AND stream=%s AND event_id=%s""",
                (subscription.consumer, subscription.version, event.stream, event.id),
            ).fetchone()
        return row is not None

    def acknowledge(self, subscription: Subscription, delivery: Delivery) -> Delivery:
        if (
            delivery.subscription_id != subscription.id
            or delivery.event.stream != subscription.stream
        ):
            raise CapabilityConflict("delivery_subscription_mismatch")
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            connection.execute(
                """INSERT INTO platform_delivery.inbox (consumer,version,stream,event_id)
                VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (
                    subscription.consumer,
                    subscription.version,
                    delivery.event.stream,
                    delivery.event.id,
                ),
            )
            row = connection.execute(
                """UPDATE platform_delivery.deliveries SET state='delivered',
                revision=revision+1, attempts=attempts+1, cycle_attempts=cycle_attempts+1
                WHERE id=%s AND revision=%s
                RETURNING """
                + _DELIVERY_COLUMNS,
                (delivery.id, delivery.revision),
            ).fetchone()
            if row is None:
                raise CapabilityConflict("delivery_revision_conflict")
            connection.execute(
                """INSERT INTO platform_delivery.attempts (id,delivery_id,revision,outcome)
                VALUES (%s,%s,%s,'delivered')""",
                (uuid4(), delivery.id, delivery.revision + 1),
            )
        return Delivery.model_validate(row)

    def deliveries(self, subscription_id: UUID) -> tuple[Delivery, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                "SELECT "
                + _DELIVERY_COLUMNS
                + """ FROM platform_delivery.deliveries
                WHERE subscription_id=%s ORDER BY sequence""",
                (subscription_id,),
            ).fetchall()
        return tuple(Delivery.model_validate(row) for row in rows)

    def failed(self, delivery: Delivery, subscription: Subscription, now: datetime) -> Delivery:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                """SELECT cycle_attempts, revision FROM platform_delivery.deliveries
                WHERE id=%s FOR UPDATE""",
                (delivery.id,),
            ).fetchone()
            if row is None:
                raise CapabilityNotFound("delivery_not_found")
            if row["revision"] != delivery.revision:
                current = connection.execute(
                    "SELECT "
                    + _DELIVERY_COLUMNS
                    + " FROM platform_delivery.deliveries WHERE id=%s",
                    (delivery.id,),
                ).fetchone()
                return Delivery.model_validate(current)
            attempts = row["cycle_attempts"] + 1
            state = "dead" if attempts >= subscription.max_attempts else "retry"
            updated = connection.execute(
                """UPDATE platform_delivery.deliveries SET state=%s, revision=revision+1,
                attempts=attempts+1, cycle_attempts=cycle_attempts+1, next_attempt_at=%s
                WHERE id=%s AND revision=%s RETURNING """
                + _DELIVERY_COLUMNS,
                (
                    state,
                    now + timedelta(seconds=min(300, 5 * 2 ** (attempts - 1))),
                    delivery.id,
                    delivery.revision,
                ),
            ).fetchone()
            connection.execute(
                """INSERT INTO platform_delivery.attempts (id,delivery_id,revision,outcome)
                VALUES (%s,%s,%s,%s)""",
                (uuid4(), delivery.id, delivery.revision + 1, state),
            )
        return Delivery.model_validate(updated)

    def recover(
        self,
        delivery_id: UUID,
        expected: int,
        actor_id: UUID,
        trace_id: UUID,
        now: datetime,
    ) -> Delivery:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                """UPDATE platform_delivery.deliveries SET state='pending', revision=revision+1,
                cycle_attempts=0, next_attempt_at=%s WHERE id=%s AND revision=%s AND state='dead'
                RETURNING """
                + _DELIVERY_COLUMNS,
                (now, delivery_id, expected),
            ).fetchone()
            if row is None:
                raise CapabilityConflict("delivery_recovery_conflict")
            connection.execute(
                """INSERT INTO platform_delivery.attempts
                (id,delivery_id,revision,outcome,actor_id,trace_id)
                VALUES (%s,%s,%s,'recovered',%s,%s)""",
                (uuid4(), delivery_id, expected + 1, actor_id, trace_id),
            )
        return Delivery.model_validate(row)

    def attempts(self, subscription_id: UUID) -> tuple[dict[str, object], ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT a.* FROM platform_delivery.attempts a
                JOIN platform_delivery.deliveries d ON d.id=a.delivery_id
                WHERE d.subscription_id=%s ORDER BY a.occurred_at, a.id""",
                (subscription_id,),
            ).fetchall()
        return tuple(rows)
