"""Platform notification journals and original Workflow Outbox sources."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from psycopg import sql
from psycopg.types.json import Jsonb

from agent_platform_api.business.domain import Definition
from agent_platform_api.events.delivery import Subscription
from agent_platform_api.plugin_runtime.domain import (
    NotificationActivation,
    NotificationIntent,
    NotificationOccurrence,
    PluginRuntimeError,
)
from agent_platform_api.plugin_runtime.records import NotificationRead, RuntimeControl, checked
from agent_platform_api.plugins.domain import canonical
from agent_platform_api.runtime.domain import RuntimeEvent

from .connection import platform_connection

_COLUMNS = {
    "runtime_activation": (
        "id",
        "business_id",
        "version_id",
        "deployment_id",
        "actor_id",
        "trace_id",
        "idempotency_key",
        "request_digest",
        "created_at",
    ),
    "runtime_occurrence": (
        "id",
        "activation_id",
        "binding_id",
        "source_event_id",
        "command_id",
        "instance_id",
        "task_id",
        "terminal_revision",
        "service_id",
        "trace_id",
        "created_at",
    ),
    "notification_intent": (
        "id",
        "occurrence_id",
        "channel_id",
        "channel_version",
        "recipient_id",
        "state",
        "blocked_reason",
        "created_at",
    ),
    "runtime_control": (
        "id",
        "activation_id",
        "revision",
        "enabled",
        "actor_id",
        "trace_id",
        "idempotency_key",
        "request_digest",
        "reason",
        "created_at",
    ),
    "notification_read": (
        "id",
        "intent_id",
        "actor_id",
        "trace_id",
        "idempotency_key",
        "created_at",
    ),
}


class PostgresNotificationRuntime:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def _insert(self, table: str, value: Definition) -> None:
        columns = (*_COLUMNS[table], "payload", "canonical", "integrity_hash")
        payload = value.model_dump(mode="json")
        parameters = tuple(getattr(value, name) for name in _COLUMNS[table]) + (
            Jsonb(payload),
            canonical(value.model_dump(mode="json", exclude={"integrity_hash"})),
            payload["integrity_hash"],
        )
        with platform_connection(self.dsn) as c:
            c.execute(
                sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier("platform_plugins", table),
                    sql.SQL(",").join(map(sql.Identifier, columns)),
                    sql.SQL(",").join(sql.Placeholder() for _ in columns),
                ),
                parameters,
            )

    def activation(self, identity: UUID) -> NotificationActivation:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.runtime_activation WHERE id=%s", (identity,)
            ).fetchone()
        if not row:
            raise PluginRuntimeError("notification_activation_not_found")
        return checked(NotificationActivation, row[0])

    def for_deployment(self, deployment: UUID) -> NotificationActivation | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.runtime_activation WHERE deployment_id=%s",
                (deployment,),
            ).fetchone()
        return checked(NotificationActivation, row[0]) if row else None

    def activation_receipt(self, actor: UUID, key: UUID) -> NotificationActivation | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.runtime_activation WHERE actor_id=%s "
                "AND idempotency_key=%s",
                (actor, key),
            ).fetchone()
        return checked(NotificationActivation, row[0]) if row else None

    def save_activation(self, value: NotificationActivation) -> None:
        self._insert("runtime_activation", value)
        self._event(value.id, None, "activated", value.actor_id, value.trace_id, value.created_at)

    def control(self, activation: UUID) -> RuntimeControl:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.runtime_control WHERE "
                "activation_id=%s ORDER BY revision DESC LIMIT 1",
                (activation,),
            ).fetchone()
        if not row:
            raise PluginRuntimeError("notification_control_not_found")
        return checked(RuntimeControl, row[0])

    def control_receipt(self, actor: UUID, key: UUID) -> RuntimeControl | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.runtime_control WHERE actor_id=%s AND "
                "idempotency_key=%s",
                (actor, key),
            ).fetchone()
        return checked(RuntimeControl, row[0]) if row else None

    def save_control(self, value: RuntimeControl) -> None:
        self._insert("runtime_control", value)
        self._control_event(value.id, "runtime_control", value.actor_id, value.trace_id)

    def link(self, activation: UUID, service: UUID, subscription: Subscription) -> None:
        with platform_connection(self.dsn) as c:
            c.execute(
                "INSERT INTO platform_plugins.runtime_subscription "
                "(activation_id,service_id,subscription_id) VALUES (%s,%s,%s)",
                (activation, service, subscription.id),
            )

    def subscriptions(self, active_only: bool = True) -> tuple[tuple[UUID, UUID, UUID], ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT s.activation_id,s.service_id,s.subscription_id FROM "
                "platform_plugins.runtime_subscription s JOIN LATERAL (SELECT enabled FROM "
                "platform_plugins.runtime_control c WHERE c.activation_id=s.activation_id "
                "ORDER BY revision DESC LIMIT 1) current ON true WHERE current.enabled OR "
                "NOT %s ORDER BY s.activation_id,s.service_id",
                (active_only,),
            ).fetchall()
        return tuple(rows)

    def source(self, identity: UUID) -> RuntimeEvent | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT to_jsonb(e) FROM platform_runtime.events e JOIN "
                "platform_runtime.outbox o ON o.event_id=e.id WHERE e.id=%s",
                (identity,),
            ).fetchone()
        return RuntimeEvent.model_validate(row[0]) if row else None

    def occurrence(self, identity: UUID) -> NotificationOccurrence:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.runtime_occurrence WHERE id=%s", (identity,)
            ).fetchone()
        if not row:
            raise PluginRuntimeError("notification_occurrence_not_found")
        return checked(NotificationOccurrence, row[0])

    def recent(self, activation: UUID) -> tuple[NotificationOccurrence, ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT payload FROM platform_plugins.runtime_occurrence WHERE activation_id=%s "
                "ORDER BY created_at DESC,id DESC LIMIT 50",
                (activation,),
            ).fetchall()
        return tuple(checked(NotificationOccurrence, row[0]) for row in rows)

    def existing_occurrence(
        self, activation: UUID, binding: UUID, task: UUID, command: UUID
    ) -> bool:
        with platform_connection(self.dsn) as c:
            return (
                c.execute(
                    "SELECT 1 FROM platform_plugins.runtime_occurrence WHERE "
                    "activation_id=%s AND binding_id=%s AND task_id=%s AND command_id=%s",
                    (activation, binding, task, command),
                ).fetchone()
                is not None
            )

    def save_occurrence(
        self, occurrence: NotificationOccurrence, intent: NotificationIntent
    ) -> None:
        self._insert("runtime_occurrence", occurrence)
        self._insert("notification_intent", intent)
        self._event(
            occurrence.activation_id,
            occurrence.id,
            "intent_recorded",
            occurrence.service_id,
            occurrence.trace_id,
            occurrence.created_at,
        )

    def intent(self, identity: UUID) -> NotificationIntent:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.notification_intent WHERE id=%s", (identity,)
            ).fetchone()
        if not row:
            raise PluginRuntimeError("notification_intent_not_found")
        return checked(NotificationIntent, row[0])

    def intents(
        self, actor: UUID, after: UUID | None, limit: int
    ) -> tuple[NotificationIntent, ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT payload FROM platform_plugins.notification_intent WHERE "
                "recipient_id=%s AND state=%s AND (%s::uuid IS NULL OR id>%s::uuid) ORDER "
                "BY id LIMIT %s",
                (actor, "queued", after, after, limit),
            ).fetchall()
        return tuple(checked(NotificationIntent, row[0]) for row in rows)

    def read(self, intent: UUID, actor: UUID) -> NotificationRead | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.notification_read WHERE intent_id=%s "
                "AND actor_id=%s",
                (intent, actor),
            ).fetchone()
        return checked(NotificationRead, row[0]) if row else None

    def save_read(self, value: NotificationRead) -> None:
        self._insert("notification_read", value)
        self._control_event(value.id, "notification_read", value.actor_id, value.trace_id)

    def read_receipt(self, actor: UUID, key: UUID) -> NotificationRead | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.notification_read WHERE actor_id=%s "
                "AND idempotency_key=%s",
                (actor, key),
            ).fetchone()
        return checked(NotificationRead, row[0]) if row else None

    def _control_event(self, identity: UUID, operation: str, actor: UUID, trace: UUID) -> None:
        with platform_connection(self.dsn) as c:
            c.execute(
                "INSERT INTO platform_plugins.control_outbox "
                "(id,operation,actor_id,trace_id) VALUES (%s,%s,%s,%s)",
                (identity, operation, actor, trace),
            )

    def _event(
        self,
        activation: UUID,
        occurrence: UUID | None,
        operation: str,
        actor: UUID,
        trace: UUID,
        time: object,
    ) -> None:
        identity = uuid4()
        payload = dict(
            schema="local-notification-runtime.v1",
            id=str(identity),
            activation_id=str(activation),
            occurrence_id=str(occurrence) if occurrence else None,
            operation=operation,
            actor_id=str(actor),
            trace_id=str(trace),
        )
        with platform_connection(self.dsn) as c:
            c.execute(
                "INSERT INTO platform_plugins.runtime_outbox "
                "(id,activation_id,occurrence_id,operation,actor_id,trace_id,occurred_at,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (identity, activation, occurrence, operation, actor, trace, time, Jsonb(payload)),
            )
