# ruff: noqa: E501
"""Inbox reminders next to the node-completion notifications: a new todo for each current handler,
and due-soon / overdue notices from the node's business time limit.

Same style as `NodeNotificationWorker`: each task is handled in its own connection, every insert is
idempotent per (kind, task, recipient) and a failure is retried by the next cycle. Messages are
fixed templates; no business field value is ever read or written."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from agent_platform_api.business.domain import TIME_LIMIT_UNIT_SECONDS
from agent_platform_api.persistence.connection import platform_connection

logger = logging.getLogger(__name__)

OPEN_STATES = ("unclaimed", "assigned", "in_progress")
ASSIGNED_WINDOW = timedelta(days=2)
DUE_SOON_LEAD = timedelta(hours=1)
DUE_SOON_SHARE = 0.2
REMINDER_REVISION = 1
LOCAL_ZONE = ZoneInfo("Asia/Shanghai")

CANDIDATES_SQL = """
SELECT task.id, task.instance_id, task.node_id, task.state, task.candidate_ids, task.created_at,
       task.updated_at, instance.version_id
FROM platform_runtime.human_tasks task
JOIN platform_runtime.instances instance ON instance.id = task.instance_id
WHERE task.state = ANY(%s) AND instance.source <> 'admin_test' AND (%s::uuid IS NULL OR task.id > %s::uuid)
ORDER BY task.id LIMIT %s
"""
HANDLERS_SQL = """
SELECT participant.user_id, participant.state, participant.delegate_id
FROM platform_runtime.task_participants participant
WHERE participant.task_id = %s AND participant.state IN ('active', 'delegated')
"""


def due_at(created_at: datetime, seconds: int) -> datetime:
    return created_at + timedelta(seconds=seconds)


def lead_time(seconds: int) -> timedelta:
    return min(DUE_SOON_LEAD, timedelta(seconds=seconds * DUE_SOON_SHARE))


def assigned_message(business: str, node: str, instance_id: UUID) -> str:
    return f"【新待办】{business}·{node}，请及时处理（流程编号 {str(instance_id)[:8]}）"


def due_soon_message(business: str, node: str, instance_id: UUID, due: datetime) -> str:
    return f"【即将超时】{business}·{node}将于 {due.astimezone(LOCAL_ZONE):%H:%M} 到期（流程编号 {str(instance_id)[:8]}）"


def overdue_message(business: str, node: str, instance_id: UUID) -> str:
    return f"【已超时】{business}·{node}已超过办理时限（流程编号 {str(instance_id)[:8]}）"


def time_limit_seconds(blueprint: dict[str, Any], node_id: str) -> int | None:
    for task in (blueprint.get("runtime_definition") or {}).get("human_tasks", []):
        if task.get("node_id") == node_id:
            limit = task.get("time_limit")
            if isinstance(limit, dict) and limit.get("unit") in TIME_LIMIT_UNIT_SECONDS:
                return int(limit["amount"]) * TIME_LIMIT_UNIT_SECONDS[limit["unit"]]
    return None


class ReminderWorker:
    def __init__(self, dsn: str, clock: Callable[[], datetime] | None = None) -> None:
        self._dsn = dsn
        self._clock = clock or (lambda: datetime.now(UTC))
        self._after: UUID | None = None  # keyset cursor: every open task is visited in turn

    def run_once(self, limit: int = 100) -> list[tuple[UUID, str]]:
        """(task id, kind) of every reminder written in this cycle."""
        with platform_connection(self._dsn) as connection:
            tasks = connection.execute(
                CANDIDATES_SQL, (list(OPEN_STATES), self._after, self._after, limit)
            ).fetchall()
        self._after = tasks[-1][0] if len(tasks) >= limit else None  # a short page wraps around
        written: list[tuple[UUID, str]] = []
        for task in tasks:
            try:
                written.extend((task[0], kind) for kind in self.remind(task))
            except Exception:  # noqa: BLE001 - isolated; retried on the next cycle
                logger.exception("reminder cycle failed for one task")
        return written

    def remind(self, task: Any) -> list[str]:
        task_id, instance_id, node_id, state, candidates, created_at, updated_at, version_id = task
        now = self._clock()
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT snapshot->'blueprint' FROM platform_business.versions WHERE id = %s",
                (version_id,),
            ).fetchone()
            blueprint: dict[str, Any] = row[0] if row and row[0] else {}
            seconds = time_limit_seconds(blueprint, node_id)
            kinds: list[str] = []
            if now - updated_at <= ASSIGNED_WINDOW or now - created_at <= ASSIGNED_WINDOW:
                kinds.append("task_assigned")
            if seconds is not None:
                due = due_at(created_at, seconds)
                if now >= due:
                    kinds.append("task_overdue")
                elif now >= due - lead_time(seconds):
                    kinds.append("task_due_soon")
            if not kinds:
                return []
            handlers = self._handlers(connection, task_id, state, candidates)
            if not handlers:
                return []
            business = str((blueprint.get("metadata") or {}).get("name", "业务"))
            node = next(
                (
                    str(n.get("name"))
                    for n in (blueprint.get("workflow") or {}).get("nodes", [])
                    if n.get("id") == node_id
                ),
                node_id,
            )
            made: list[str] = []
            for kind in kinds:
                if kind == "task_assigned":
                    message = assigned_message(business, node, instance_id)
                elif kind == "task_overdue":
                    message = overdue_message(business, node, instance_id)
                else:
                    message = due_soon_message(
                        business, node, instance_id, due_at(created_at, seconds or 0)
                    )
                if self._insert(
                    connection, kind, task_id, instance_id, handlers, business, node, message, now
                ):
                    made.append(kind)
            return made

    @staticmethod
    def _handlers(connection: Any, task_id: UUID, state: str, candidates: list[UUID]) -> list[UUID]:
        if state == "unclaimed":
            people = set(candidates)
        else:
            people = {
                value
                for user, participant_state, delegate in connection.execute(
                    HANDLERS_SQL, (task_id,)
                ).fetchall()
                for value in ((user,) if participant_state == "active" else (delegate,))
                if value is not None
            }
        if not people:
            return []
        return sorted(
            (
                row[0]
                for row in connection.execute(
                    "SELECT id FROM platform_identity.platform_users WHERE id = ANY(%s) AND status = 'enabled'",
                    (list(people),),
                )
            ),
            key=str,
        )

    @staticmethod
    def _insert(
        connection: Any, kind: str, task_id: UUID, instance_id: UUID, recipients: list[UUID],
        business: str, node: str, message: str, now: datetime,
    ) -> int:  # fmt: skip
        count = 0
        for recipient in recipients:
            count += connection.execute(
                """INSERT INTO platform_runtime.node_notifications
                   (id, task_id, terminal_revision, recipient_id, instance_id, business_name, node_name, message, created_at, kind)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                (
                    uuid4(),
                    task_id,
                    REMINDER_REVISION,
                    recipient,
                    instance_id,
                    business,
                    node,
                    message,
                    now,
                    kind,
                ),
            ).rowcount
        return count
