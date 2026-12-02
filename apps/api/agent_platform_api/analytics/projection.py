"""Incremental, idempotent projection of runtime process data into the analytics store."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

logger = logging.getLogger(__name__)

OPEN_STATES = ("completed", "cancelled")
RETURN_ACTIONS = ("return",)
TRANSFER_ACTIONS = ("transfer", "delegate")

_INSTANCES = """SELECT i.id, i.business_id, i.version_id, i.applicant_id, i.source, i.fields,
       i.business_status_id, i.workflow_state, i.created_at, i.updated_at, b.tenant_id
FROM platform_runtime.instances i JOIN platform_business.businesses b ON b.id = i.business_id
WHERE (i.updated_at, i.id) > (%s, %s) ORDER BY i.updated_at, i.id LIMIT %s"""
_INSTANCE = """SELECT i.id, i.business_id, i.version_id, i.applicant_id, i.source, i.fields,
       i.business_status_id, i.workflow_state, i.created_at, i.updated_at, b.tenant_id
FROM platform_runtime.instances i JOIN platform_business.businesses b ON b.id = i.business_id
WHERE i.id = %s"""
_TASK_STREAM = """SELECT id, instance_id, updated_at FROM platform_runtime.human_tasks
WHERE (updated_at, id) > (%s, %s) ORDER BY updated_at, id LIMIT %s"""
_TASKS = """SELECT id, node_id, state, created_at, updated_at FROM platform_runtime.human_tasks
WHERE instance_id = %s ORDER BY created_at, id"""
_PARTICIPANTS = """SELECT p.task_id, p.user_id, p.delegate_id, p.state, p."order"
FROM platform_runtime.task_participants p
JOIN platform_runtime.human_tasks t ON t.id = p.task_id
WHERE t.instance_id = %s ORDER BY p.task_id, p."order\""""
_COMPLETIONS = """SELECT aggregate_id, max(occurred_at) FROM platform_runtime.events
WHERE instance_id = %s AND event_type = 'task.completed' GROUP BY aggregate_id"""
_FINISH = """SELECT max(occurred_at) FROM platform_runtime.events
WHERE instance_id = %s AND event_type IN ('instance.completed', 'instance.cancelled')"""
_COMMANDS = """SELECT task_id, payload->'request'->>'action', count(*)
FROM platform_runtime.task_commands WHERE instance_id = %s GROUP BY 1, 2"""
_UNIT = """SELECT unit.id, unit.name FROM platform_organization.organization_memberships m
JOIN platform_organization.organization_units unit ON unit.id = m.organization_unit_id
WHERE m.platform_user_id = %s AND m.status = 'active'
  AND m.effective_from <= now() AND (m.effective_to IS NULL OR now() < m.effective_to)
ORDER BY m.is_primary DESC, m.created_at, m.id LIMIT 1"""
_BLUEPRINT = "SELECT snapshot->'blueprint' FROM platform_business.versions WHERE id = %s"


@dataclass(frozen=True)
class ProjectionResult:
    instances: int
    caught_up: bool


class Projection:
    """Reads the platform database read-only and writes only the analytics database."""

    def __init__(self, source_dsn: str, writer_dsn: str, batch: int = 200) -> None:
        self._source, self._writer, self._batch = source_dsn, writer_dsn, batch
        self._versions: dict[UUID, dict[str, Any]] = {}

    def run_until_idle(self, max_rounds: int = 1000) -> int:
        total = 0
        for _ in range(max_rounds):
            result = self.run_once()
            total += result.instances
            if result.caught_up:
                break
        return total

    def run_once(self) -> ProjectionResult:
        with (
            psycopg.connect(self._source) as source,
            psycopg.connect(self._writer) as target,
        ):
            source.read_only = True
            source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            as_of = source.execute("SELECT now()").fetchone()
            assert as_of is not None
            cursors = {
                row[0]: (row[1], row[2])
                for row in target.execute(
                    "SELECT stream, cursor_updated_at, cursor_id FROM analytics.projection_state"
                    " FOR UPDATE"
                )
            }
            after_i = _cursor(cursors["instances"])
            after_t = _cursor(cursors["tasks"])
            instance_rows = source.execute(_INSTANCES, (*after_i, self._batch)).fetchall()
            task_rows = source.execute(_TASK_STREAM, (*after_t, self._batch)).fetchall()
            ids = {row[0] for row in instance_rows} | {row[1] for row in task_rows}
            for instance_id in sorted(ids, key=str):
                self._project(source, target, instance_id)
            caught_up = len(instance_rows) < self._batch and len(task_rows) < self._batch
            if instance_rows:
                last = instance_rows[-1]
                _advance(target, "instances", last[9], last[0])
            if task_rows:
                last_task = task_rows[-1]
                _advance(target, "tasks", last_task[2], last_task[0])
            target.execute(
                "UPDATE analytics.projection_state SET last_run_at = now(), last_error = NULL,"
                " last_success_at = now(),"
                " data_as_of = CASE WHEN %s THEN %s ELSE data_as_of END",
                (caught_up, as_of[0]),
            )
            target.commit()
        return ProjectionResult(len(ids), caught_up)

    def record_failure(self, error: BaseException) -> None:
        try:
            with psycopg.connect(self._writer) as target:
                target.execute(
                    "UPDATE analytics.projection_state SET last_run_at = now(), last_error = %s",
                    (type(error).__name__,),
                )
        except psycopg.Error:
            logger.exception("analytics projection failure could not be recorded")

    def _version(self, source: psycopg.Connection[Any], version_id: UUID) -> dict[str, Any]:
        cached = self._versions.get(version_id)
        if cached is None:
            row = source.execute(_BLUEPRINT, (version_id,)).fetchone()
            blueprint = row[0] if row and row[0] else {}
            cached = {
                "statuses": {s["id"]: s.get("label") for s in blueprint.get("statuses", [])},
                "nodes": {
                    n["id"]: n.get("name")
                    for n in (blueprint.get("workflow") or {}).get("nodes", [])
                },
                "node_limits": {
                    t["node_id"]: _limit_seconds(t.get("time_limit"))
                    for t in (blueprint.get("runtime_definition") or {}).get("human_tasks", [])
                    if t.get("time_limit")
                },
                "process_limit": _limit_seconds(
                    (blueprint.get("runtime_definition") or {}).get("process_time_limit")
                ),
            }
            self._versions[version_id] = cached
        return cached

    def _project(
        self, source: psycopg.Connection[Any], target: psycopg.Connection[Any], instance_id: UUID
    ) -> None:
        with source.cursor(row_factory=dict_row) as cursor:
            instance = cursor.execute(_INSTANCE, (instance_id,)).fetchone()
        if instance is None:
            return
        version = self._version(source, instance["version_id"])
        tasks = source.execute(_TASKS, (instance_id,)).fetchall()
        participants = source.execute(_PARTICIPANTS, (instance_id,)).fetchall()
        completions = {row[0]: row[1] for row in source.execute(_COMPLETIONS, (instance_id,))}
        finish = source.execute(_FINISH, (instance_id,)).fetchone()
        commands: dict[tuple[UUID, str], int] = {
            (row[0], row[1]): row[2] for row in source.execute(_COMMANDS, (instance_id,))
        }
        unit = source.execute(_UNIT, (instance["applicant_id"],)).fetchone()
        started = instance["created_at"]
        done = instance["workflow_state"] in ("completed", "cancelled")
        completed_at = (
            (finish[0] if finish and finish[0] else instance["updated_at"]) if done else None
        )
        open_nodes = [t[1] for t in tasks if t[2] not in OPEN_STATES]
        current = open_nodes[0] if open_nodes else None
        target.execute(
            """INSERT INTO analytics.process_instance
               (instance_id, tenant_id, business_id, version_id, applicant_id, applicant_unit_id,
                applicant_unit_name, status_id, status_label, workflow_state, current_node_id,
                current_node_name, source, started_at, completed_at, duration_seconds, fields,
                source_updated_at, time_limit_seconds, projected_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, now())
               ON CONFLICT (instance_id) DO UPDATE SET
                 tenant_id=EXCLUDED.tenant_id, version_id=EXCLUDED.version_id,
                 applicant_unit_id=EXCLUDED.applicant_unit_id,
                 applicant_unit_name=EXCLUDED.applicant_unit_name, status_id=EXCLUDED.status_id,
                 status_label=EXCLUDED.status_label, workflow_state=EXCLUDED.workflow_state,
                 current_node_id=EXCLUDED.current_node_id,
                 current_node_name=EXCLUDED.current_node_name, completed_at=EXCLUDED.completed_at,
                 duration_seconds=EXCLUDED.duration_seconds, fields=EXCLUDED.fields,
                 source_updated_at=EXCLUDED.source_updated_at,
                 time_limit_seconds=EXCLUDED.time_limit_seconds, projected_at=now()""",
            (
                instance_id,
                instance["tenant_id"],
                instance["business_id"],
                instance["version_id"],
                instance["applicant_id"],
                unit[0] if unit else None,
                unit[1] if unit else None,
                instance["business_status_id"],
                version["statuses"].get(str(instance["business_status_id"])),
                instance["workflow_state"],
                current,
                version["nodes"].get(current) if current else None,
                instance["source"],
                started,
                completed_at,
                _seconds(started, completed_at),
                Jsonb(instance["fields"]),
                instance["updated_at"],
                version["process_limit"],
            ),
        )
        target.execute("DELETE FROM analytics.node_fact WHERE instance_id = %s", (instance_id,))
        target.execute("DELETE FROM analytics.participant WHERE instance_id = %s", (instance_id,))
        by_task: dict[UUID, list[Any]] = {}
        for row in participants:
            by_task.setdefault(row[0], []).append(row)
        for task_id, node_id, state, created_at, updated_at in tasks:
            rows = by_task.get(task_id, [])
            finished = completions.get(task_id) or (updated_at if state == "completed" else None)
            handler = next((r[1] for r in rows if r[3] == "completed"), None) or next(
                (r[1] for r in rows if r[3] == "active"), None
            )
            returns = sum(commands.get((task_id, a), 0) for a in RETURN_ACTIONS)
            transfers = sum(commands.get((task_id, a), 0) for a in TRANSFER_ACTIONS)
            target.execute(
                """INSERT INTO analytics.node_fact
                   (task_id, instance_id, tenant_id, business_id, version_id, node_id, node_name,
                    state, handler_id, outcome, started_at, completed_at, duration_seconds,
                    overdue, return_count, transfer_count, source_updated_at, time_limit_seconds)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL,%s,%s,%s,NULL,%s,%s,%s,%s)""",
                (
                    task_id,
                    instance_id,
                    instance["tenant_id"],
                    instance["business_id"],
                    instance["version_id"],
                    node_id,
                    version["nodes"].get(node_id),
                    state,
                    handler,
                    created_at,
                    finished,
                    _seconds(created_at, finished),
                    returns,
                    transfers,
                    updated_at,
                    version["node_limits"].get(node_id),
                ),
            )
        task_nodes = {t[0]: t[1] for t in tasks}
        people: dict[UUID, set[str]] = {instance["applicant_id"]: set()}
        for task_id, user_id, delegate_id, _state, _order in participants:
            for person in (user_id, delegate_id):
                if person is not None:
                    people.setdefault(person, set()).add(task_nodes[task_id])
        for person, nodes in people.items():
            target.execute(
                """INSERT INTO analytics.participant
                   (instance_id, user_id, tenant_id, business_id, is_applicant, handled_nodes)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (
                    instance_id,
                    person,
                    instance["tenant_id"],
                    instance["business_id"],
                    person == instance["applicant_id"],
                    sorted(nodes),
                ),
            )


_UNIT_SECONDS = {"minute": 60, "hour": 3600, "day": 86400, "week": 604800}


def _limit_seconds(limit: Any) -> int | None:
    if not isinstance(limit, dict) or limit.get("unit") not in _UNIT_SECONDS:
        return None
    return int(limit["amount"]) * _UNIT_SECONDS[limit["unit"]]


def _cursor(value: tuple[Any, Any]) -> tuple[datetime, UUID]:
    return (value[0], value[1])


def _advance(target: psycopg.Connection[Any], stream: str, at: datetime, identity: UUID) -> None:
    target.execute(
        "UPDATE analytics.projection_state SET cursor_updated_at = %s, cursor_id = %s"
        " WHERE stream = %s",
        (at, identity, stream),
    )


def _seconds(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    return max(0.0, (end - start).total_seconds())


class ProjectionLoop:
    """One bounded round per call with exponential backoff; never raises into the worker."""

    def __init__(self, projection: Projection, views: Any | None = None) -> None:
        self.projection, self.views = projection, views
        self._failures = 0
        self._next_attempt = 0.0

    def run_once(self, limit: int = 100) -> int:
        del limit
        if time.monotonic() < self._next_attempt:
            return 0
        try:
            projected = self.projection.run_until_idle(max_rounds=10)
            if self.views is not None:
                self.views.refresh()
        except Exception as error:  # noqa: BLE001 - isolated; retried after backoff
            self._failures += 1
            self._next_attempt = time.monotonic() + min(60.0, 2.0**self._failures)
            logger.exception("analytics projection failed")
            self.projection.record_failure(error)
            return 0
        self._failures = 0
        return projected
