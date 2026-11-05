"""Atomic trigger journals and links; never an engine or scheduler client."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg import sql
from psycopg.types.json import Jsonb

from agent_platform_api.automation.timers import AbsoluteTimer, TimerPhase, TimerState
from agent_platform_api.automation.trigger_domain import (
    TriggerActivation,
    TriggerOccurrence,
    TriggerStartLink,
)
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.delivery import Subscription
from agent_platform_api.plugin_runtime.domain import PluginRuntimeError
from agent_platform_api.plugin_runtime.records import RuntimeControl, checked, seal
from agent_platform_api.plugins.domain import canonical

from .connection import platform_connection, require_standalone_dispatch

_COLUMNS = {
    "trigger_activation": (
        "id",
        "deployment_id",
        "applicant_id",
        "actor_id",
        "idempotency_key",
        "trace_id",
        "created_at",
    ),
    "trigger_control": (
        "id",
        "activation_id",
        "revision",
        "enabled",
        "actor_id",
        "idempotency_key",
        "trace_id",
        "created_at",
    ),
    "trigger_occurrence": (
        "id",
        "activation_id",
        "binding_id",
        "kind",
        "source_event_id",
        "source_instance_id",
        "source_task_id",
        "due",
        "service_id",
        "trace_id",
        "created_at",
    ),
    "trigger_timer_state": ("id", "occurrence_id", "revision", "phase", "created_at"),
    "trigger_start_link": (
        "id",
        "occurrence_id",
        "command_id",
        "instance_id",
        "applicant_id",
        "service_id",
        "created_at",
    ),
}


class PostgresTriggerRuntime:
    def __init__(self, dsn: str):
        self.dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def require_dispatch_boundary(self) -> None:
        require_standalone_dispatch()

    def insert(self, table: str, value: Definition) -> None:
        columns = _COLUMNS[table]
        payload = value.model_dump(mode="json")
        with platform_connection(self.dsn) as c:
            c.execute(
                sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier("platform_plugins", table),
                    sql.SQL(",").join(
                        map(sql.Identifier, (*columns, "payload", "canonical", "integrity_hash"))
                    ),
                    sql.SQL(",").join(sql.Placeholder() for _ in range(len(columns) + 3)),
                ),
                tuple(getattr(value, name) for name in columns)
                + (
                    Jsonb(payload),
                    canonical(value.model_dump(mode="json", exclude={"integrity_hash"})),
                    payload["integrity_hash"],
                ),
            )
            c.execute(
                "INSERT INTO platform_plugins.trigger_outbox(id,kind,occurred_at) VALUES(%s,%s,%s)",
                (payload["id"], table, payload["created_at"]),
            )

    def _one[T: Definition](
        self, kind: type[T], table: str, where: str, values: tuple[object, ...]
    ) -> T | None:
        if table not in _COLUMNS:
            raise ValueError("invalid_trigger_table")
        with platform_connection(self.dsn) as c:
            row = c.execute(
                sql.SQL("SELECT payload FROM {} WHERE " + where).format(
                    sql.Identifier("platform_plugins", table)
                ),
                values,
            ).fetchone()
        return checked(kind, row[0]) if row else None

    def activation(self, identity: UUID) -> TriggerActivation:
        value = self._one(TriggerActivation, "trigger_activation", "id=%s", (identity,))
        if value is None:
            raise PluginRuntimeError("trigger_activation_not_found")
        return value

    def for_deployment(self, identity: UUID) -> TriggerActivation | None:
        return self._one(TriggerActivation, "trigger_activation", "deployment_id=%s", (identity,))

    def receipt(
        self, actor: UUID, key: UUID, *, control: bool = False
    ) -> TriggerActivation | RuntimeControl | None:
        if control:
            return self._one(
                RuntimeControl,
                "trigger_control",
                "actor_id=%s AND idempotency_key=%s",
                (actor, key),
            )
        return self._one(
            TriggerActivation,
            "trigger_activation",
            "actor_id=%s AND idempotency_key=%s",
            (actor, key),
        )

    def control(self, identity: UUID) -> RuntimeControl:
        value = self._one(
            RuntimeControl,
            "trigger_control",
            "activation_id=%s ORDER BY revision DESC LIMIT 1",
            (identity,),
        )
        if value is None:
            raise PluginRuntimeError("trigger_control_not_found")
        return value

    def subscribe(self, activation: UUID, principal: UUID, subscription: Subscription) -> None:
        with platform_connection(self.dsn) as c:
            c.execute(
                "INSERT INTO platform_plugins.trigger_subscription(activation_id,serv"
                "ice_id,subscription_id) VALUES(%s,%s,%s)",
                (activation, principal, subscription.id),
            )

    def subscriptions(self) -> tuple[tuple[UUID, UUID, UUID], ...]:
        with platform_connection(self.dsn) as c:
            return tuple(
                c.execute(
                    "SELECT s.activation_id,s.service_id,s.subscription_id FROM "
                    "platform_plugins.trigger_subscription s WHERE (SELECT enabled "
                    "FROM platform_plugins.trigger_control WHERE "
                    "activation_id=s.activation_id ORDER BY revision DESC LIMIT 1) "
                    "ORDER BY 1,2"
                ).fetchall()
            )

    def occurrence(self, identity: UUID) -> TriggerOccurrence:
        value = self._one(TriggerOccurrence, "trigger_occurrence", "id=%s", (identity,))
        if value is None:
            raise PluginRuntimeError("trigger_occurrence_not_found")
        return value

    def existing(
        self, activation: UUID, binding: UUID, event: UUID | None
    ) -> TriggerOccurrence | None:
        return self._one(
            TriggerOccurrence,
            "trigger_occurrence",
            "activation_id=%s AND binding_id=%s AND source_event_id IS NOT DISTINCT FROM %s",
            (activation, binding, event),
        )

    def timer(self, identity: UUID) -> AbsoluteTimer:
        occurrence = self.occurrence(identity)
        if occurrence.kind != "schedule" or occurrence.due is None:
            raise PluginRuntimeError("scheduled_trigger_required")
        return AbsoluteTimer(id=occurrence.id, due=occurrence.due, trace_id=occurrence.trace_id)

    def state(self, identity: UUID) -> TimerState:
        value = self._one(
            TimerState,
            "trigger_timer_state",
            "occurrence_id=%s ORDER BY revision DESC LIMIT 1",
            (identity,),
        )
        if value is None:
            raise PluginRuntimeError("trigger_timer_not_found")
        return value

    def advance(self, expected: TimerState, phase: TimerPhase, **values: object) -> TimerState:
        with self.transaction():
            if self.state(expected.occurrence_id) != expected:
                raise PluginRuntimeError("trigger_timer_changed")
            payload = expected.model_dump(exclude={"integrity_hash"})
            payload.update(
                id=uuid4(),
                revision=expected.revision + 1,
                phase=phase,
                created_at=datetime.now(UTC),
                error_code=None,
            )
            payload.update(values)
            value = seal(TimerState, **payload)
            self.insert("trigger_timer_state", value)
            return value

    def start_link(self, identity: UUID) -> TriggerStartLink | None:
        return self._one(TriggerStartLink, "trigger_start_link", "occurrence_id=%s", (identity,))

    def pending(self, after: UUID | None = None) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT o.id FROM platform_plugins.trigger_occurrence o WHERE NOT "
                "EXISTS(SELECT 1 FROM platform_plugins.trigger_start_link l WHERE "
                "l.occurrence_id=o.id) AND (%s::uuid IS NULL OR o.id>%s) AND "
                "(o.kind='event' OR (SELECT phase FROM "
                "platform_plugins.trigger_timer_state WHERE occurrence_id=o.id ORDER "
                "BY revision DESC LIMIT 1) NOT IN ('failed','suppressed')) ORDER BY "
                "o.id LIMIT 50",
                (after, after),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def recent(self, activation: UUID) -> tuple[TriggerOccurrence, ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT payload FROM platform_plugins.trigger_occurrence WHERE "
                "activation_id=%s ORDER BY created_at DESC,id DESC LIMIT 50",
                (activation,),
            ).fetchall()
        return tuple(checked(TriggerOccurrence, row[0]) for row in rows)
