# ruff: noqa: E501
"""Inbox reminders next to the node-completion notifications: a new todo for each current handler,
and due-soon / overdue notices from the node's business time limit.

Same style as `NodeNotificationWorker`: each task is handled in its own connection, every insert is
idempotent per (kind, task, recipient) and a failure is retried by the next cycle. Messages are
templates plus the applicant and the key values of the application (the blueprint's 摘要 fields the
handlers may see, never a Sensitive or Restricted field) so a handler can recognise the work."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from agent_platform_api.business.domain import TIME_LIMIT_UNIT_SECONDS, Blueprint
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_repository import PostgresTaskRepository

from .returns import returned_from
from .summary import (
    EGRESS_EXCLUDED_CLASSIFICATIONS,
    EGRESS_VALUE_LIMIT,
    shorten,
    summary_items,
)
from .task_repository import all_instance_tasks
from .visibility import shown_at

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


NOTIFICATION_DETAIL_LIMIT = 200
RETURN_COMMENT_LIMIT = 100


def detail_text(applicant: str | None, items: list[tuple[str, str]]) -> str:
    """｜申请人 …｜label：value；… — the part that identifies the application; the business, node and
    number around it are never shortened."""
    parts: list[str] = []
    if applicant:
        parts.append(f"申请人 {applicant}")
    if items:
        parts.append("；".join(f"{label}：{value}" for label, value in items))
    return shorten("｜" + "｜".join(parts), NOTIFICATION_DETAIL_LIMIT) if parts else ""


def return_text(handler: str | None, comment: str) -> str:
    """Who sent the work back and why, on one line."""
    reason = shorten(" ".join(comment.split()), RETURN_COMMENT_LIMIT)
    return f"{handler or '处理人'} 退回：{reason}"


def assigned_message(
    business: str, node: str, instance_id: UUID, detail: str = "", returned: str = ""
) -> str:
    if returned:
        # the reason always fits; the applicant and summary are what gets cut
        room = max(NOTIFICATION_DETAIL_LIMIT - len(returned), 0)
        rest = shorten(detail, room) if detail and room > 1 else ""
        return f"【退回待办】{business}·{node}｜{returned}{rest}（流程编号 {str(instance_id)[:8]}）"
    head = f"{business}·{node}{detail}" if detail else f"{business}·{node}，请及时处理"
    return f"【新待办】{head}（流程编号 {str(instance_id)[:8]}）"


def due_soon_message(
    business: str, node: str, instance_id: UUID, due: datetime, detail: str = ""
) -> str:
    return f"【即将超时】{business}·{node}将于 {due.astimezone(LOCAL_ZONE):%H:%M} 到期{detail}（流程编号 {str(instance_id)[:8]}）"


def overdue_message(business: str, node: str, instance_id: UUID, detail: str = "") -> str:
    return f"【已超时】{business}·{node}已超过办理时限{detail}（流程编号 {str(instance_id)[:8]}）"


def _person_name(connection: Any, user_id: UUID) -> str | None:
    present = connection.execute(
        "SELECT to_regclass('platform_identity.human_profiles') IS NOT NULL"
    ).fetchone()
    if not present or not present[0]:
        return None
    row = connection.execute(
        "SELECT name FROM platform_identity.human_profiles WHERE platform_user_id = %s",
        (user_id,),
    ).fetchone()
    return str(row[0]) if row else None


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
            missing = self._missing(connection, kinds, task_id, handlers)
            if not missing:
                return []
            made: list[str] = []
            detail = self._detail(connection, blueprint, task_id, instance_id)
            for kind in missing:
                if kind == "task_assigned":
                    returned = self._returned(connection, blueprint, task_id, instance_id)
                    message = assigned_message(business, node, instance_id, detail, returned)
                elif kind == "task_overdue":
                    message = overdue_message(business, node, instance_id, detail)
                else:
                    message = due_soon_message(
                        business, node, instance_id, due_at(created_at, seconds or 0), detail
                    )
                if self._insert(
                    connection, kind, task_id, instance_id, handlers, business, node, message, now
                ):
                    made.append(kind)
            return made

    def _detail(
        self, connection: Any, blueprint: dict[str, Any], task_id: UUID, instance_id: UUID
    ) -> str:
        """The applicant and summary values the handlers may see; empty when anything is missing."""
        try:
            # A savepoint: a failed read must not abort the transaction that inserts the reminder.
            with connection.transaction():
                return self._read_detail(connection, blueprint, task_id, instance_id)
        except Exception:  # noqa: BLE001 - a reminder never fails because of its detail
            logger.warning("reminder detail unavailable for one task", exc_info=True)
            return ""

    def _returned(
        self, connection: Any, blueprint: dict[str, Any], task_id: UUID, instance_id: UUID
    ) -> str:
        """The reason line of a returned task; empty otherwise or when it cannot be read."""
        try:
            with connection.transaction():
                siblings = all_instance_tasks(PostgresTaskRepository(self._dsn), instance_id)
                task = next((t for t in siblings if t.id == task_id), None)
                if task is None:
                    return ""
                returned = returned_from(
                    Blueprint.model_validate(blueprint),
                    task,
                    siblings,
                    PostgresRuntimeRepository(self._dsn).return_commands(instance_id),
                )
                if returned is None:
                    return ""
                last = returned.commands[-1]
                return return_text(_person_name(connection, last.actor_id), last.comment)
        except Exception:  # noqa: BLE001 - a reminder never fails because of its reason
            logger.warning("return reason unavailable for one task", exc_info=True)
            return ""

    def _read_detail(
        self, connection: Any, blueprint: dict[str, Any], task_id: UUID, instance_id: UUID
    ) -> str:
        model = Blueprint.model_validate(blueprint)
        row = connection.execute(
            "SELECT fields, applicant_id FROM platform_runtime.instances WHERE id = %s",
            (instance_id,),
        ).fetchone()
        if row is None:
            return ""
        siblings = all_instance_tasks(PostgresTaskRepository(self._dsn), instance_id)
        task = next((t for t in siblings if t.id == task_id), None)
        if task is None:
            return ""
        items = summary_items(
            model,
            row[0] or {},
            visible=shown_at(model, task, siblings, row[0] or {}),
            exclude_classifications=EGRESS_EXCLUDED_CLASSIFICATIONS,
            limit=EGRESS_VALUE_LIMIT,
        )
        return detail_text(_person_name(connection, row[1]), [(i.label, i.value) for i in items])

    @staticmethod
    def _missing(connection: Any, kinds: list[str], task_id: UUID, people: list[UUID]) -> list[str]:
        """The kinds not yet written for every handler, so the detail is read only when needed."""
        present = set(
            connection.execute(
                "SELECT kind, recipient_id FROM platform_runtime.node_notifications "
                "WHERE task_id = %s AND terminal_revision = %s",
                (task_id, REMINDER_REVISION),
            ).fetchall()
        )
        return [kind for kind in kinds if any((kind, person) not in present for person in people)]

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
