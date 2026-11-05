"""Append-only SLA records, original task event sources and timer dispatch journal."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg import sql
from psycopg.types.json import Jsonb

from agent_platform_api.automation.domain import SlaActivation, SlaNotice, SlaOccurrence, SlaRead
from agent_platform_api.automation.timers import AbsoluteTimer, TimerPhase, TimerState
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.delivery import Subscription
from agent_platform_api.plugin_runtime.domain import PluginRuntimeError
from agent_platform_api.plugin_runtime.records import RuntimeControl, checked, seal
from agent_platform_api.plugins.domain import canonical

from .connection import platform_connection, require_standalone_dispatch

_COLUMNS = {
    "sla_activation": (
        "id",
        "deployment_id",
        "actor_id",
        "idempotency_key",
        "trace_id",
        "created_at",
    ),
    "sla_control": (
        "id",
        "activation_id",
        "revision",
        "enabled",
        "actor_id",
        "idempotency_key",
        "trace_id",
        "created_at",
    ),
    "sla_occurrence": (
        "id",
        "activation_id",
        "binding_id",
        "source_event_id",
        "instance_id",
        "task_id",
        "service_id",
        "due",
        "trace_id",
        "created_at",
    ),
    "sla_timer_state": ("id", "occurrence_id", "revision", "phase", "created_at"),
    "sla_notice": (
        "id",
        "occurrence_id",
        "timer_state_id",
        "recipient_id",
        "channel_id",
        "channel_version",
        "state",
        "created_at",
    ),
    "sla_read": ("id", "notice_id", "actor_id", "idempotency_key", "trace_id", "created_at"),
}


class PostgresSlaRuntime:
    def __init__(self, dsn: str) -> None:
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
                "INSERT INTO platform_plugins.sla_outbox(id,kind,occurred_at) VALUES(%s,%s,%s)",
                (payload["id"], table, payload["created_at"]),
            )

    def _get[T: Definition](self, kind: type[T], table: str, identity: UUID) -> T:
        if table not in _COLUMNS:
            raise ValueError("invalid_sla_table")
        with platform_connection(self.dsn) as c:
            row = c.execute(
                sql.SQL("SELECT payload FROM {} WHERE id=%s").format(
                    sql.Identifier("platform_plugins", table)
                ),
                (identity,),
            ).fetchone()
        if row is None:
            raise PluginRuntimeError("sla_record_not_found")
        return checked(kind, row[0])

    def activation(self, identity: UUID) -> SlaActivation:
        return self._get(SlaActivation, "sla_activation", identity)

    def for_deployment(self, identity: UUID) -> SlaActivation | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.sla_activation WHERE deployment_id=%s",
                (identity,),
            ).fetchone()
        return checked(SlaActivation, row[0]) if row else None

    def receipt(
        self, actor: UUID, key: UUID, *, control: bool = False
    ) -> SlaActivation | RuntimeControl | None:
        table = "sla_control" if control else "sla_activation"
        with platform_connection(self.dsn) as c:
            row = c.execute(
                sql.SQL("SELECT payload FROM {} WHERE actor_id=%s AND idempotency_key=%s").format(
                    sql.Identifier("platform_plugins", table)
                ),
                (actor, key),
            ).fetchone()
        if row is None:
            return None
        return checked(RuntimeControl, row[0]) if control else checked(SlaActivation, row[0])

    def control(self, identity: UUID) -> RuntimeControl:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.sla_control WHERE activation_id=%s "
                "ORDER BY revision DESC LIMIT 1",
                (identity,),
            ).fetchone()
        if row is None:
            raise PluginRuntimeError("sla_control_not_found")
        return checked(RuntimeControl, row[0])

    def link(self, activation: UUID, service: UUID, subscription: Subscription) -> None:
        with platform_connection(self.dsn) as c:
            c.execute(
                "INSERT INTO "
                "platform_plugins.sla_subscription(activation_id,service_id,subscription_id) "
                "VALUES(%s,%s,%s)",
                (activation, service, subscription.id),
            )

    def subscriptions(self) -> tuple[tuple[UUID, UUID, UUID], ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT s.activation_id,s.service_id,s.subscription_id FROM "
                "platform_plugins.sla_subscription s WHERE (SELECT enabled FROM "
                "platform_plugins.sla_control WHERE activation_id=s.activation_id ORDER BY "
                "revision DESC LIMIT 1) ORDER BY 1,2"
            ).fetchall()
        return tuple(rows)

    def occurrence(self, identity: UUID) -> SlaOccurrence:
        return self._get(SlaOccurrence, "sla_occurrence", identity)

    def existing(self, activation: UUID, binding: UUID, task: UUID) -> SlaOccurrence | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.sla_occurrence WHERE activation_id=%s "
                "AND binding_id=%s AND task_id=%s",
                (activation, binding, task),
            ).fetchone()
        return checked(SlaOccurrence, row[0]) if row else None

    def timer(self, identity: UUID) -> AbsoluteTimer:
        row = self.occurrence(identity)
        return AbsoluteTimer(id=row.id, due=row.due, trace_id=row.trace_id)

    def state(self, identity: UUID) -> TimerState:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.sla_timer_state WHERE occurrence_id=%s "
                "ORDER BY revision DESC LIMIT 1",
                (identity,),
            ).fetchone()
        if row is None:
            raise PluginRuntimeError("sla_state_not_found")
        return checked(TimerState, row[0])

    def advance(self, expected: TimerState, phase: TimerPhase, **values: object) -> TimerState:
        with self.transaction():
            if self.state(expected.occurrence_id) != expected:
                raise PluginRuntimeError("sla_state_changed")
            payload = expected.model_dump(exclude={"integrity_hash"})
            payload.update(
                id=uuid4(),
                revision=expected.revision + 1,
                phase=phase,
                created_at=datetime.now(UTC),
                error_code=None,
            )
            payload.update(values)
            result = seal(TimerState, **payload)
            self.insert("sla_timer_state", result)
            return result

    def pending(self, after: UUID | None = None) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT o.id FROM platform_plugins.sla_occurrence o JOIN LATERAL (SELECT "
                "phase FROM platform_plugins.sla_timer_state WHERE occurrence_id=o.id ORDER "
                "BY revision DESC LIMIT 1) s ON true WHERE (s.phase NOT IN "
                "('fired','failed','suppressed') OR s.phase='fired' AND NOT EXISTS(SELECT 1 "
                "FROM platform_plugins.sla_notice n WHERE n.occurrence_id=o.id)) AND "
                "(%s::uuid IS NULL OR o.id>%s) ORDER BY o.id LIMIT 50",
                (after, after),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def recent(self, activation: UUID) -> tuple[SlaOccurrence, ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT payload FROM platform_plugins.sla_occurrence WHERE activation_id=%s "
                "ORDER BY created_at DESC,id DESC LIMIT 50",
                (activation,),
            ).fetchall()
        return tuple(checked(SlaOccurrence, row[0]) for row in rows)

    def notice(self, identity: UUID) -> SlaNotice:
        return self._get(SlaNotice, "sla_notice", identity)

    def notice_for(self, occurrence: UUID) -> SlaNotice | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.sla_notice WHERE occurrence_id=%s",
                (occurrence,),
            ).fetchone()
        return checked(SlaNotice, row[0]) if row else None

    def notices(self, actor: UUID, after: UUID | None, limit: int) -> tuple[SlaNotice, ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT payload FROM platform_plugins.sla_notice WHERE recipient_id=%s AND "
                "state='queued' AND (%s::uuid IS NULL OR id>%s) ORDER BY id LIMIT %s",
                (actor, after, after, limit),
            ).fetchall()
        return tuple(checked(SlaNotice, row[0]) for row in rows)

    def read(self, notice: UUID) -> SlaRead | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_plugins.sla_read WHERE notice_id=%s", (notice,)
            ).fetchone()
        return checked(SlaRead, row[0]) if row else None
