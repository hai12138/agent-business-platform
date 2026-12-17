# ruff: noqa: E501
"""Scheduled tasks and their runs (platform_agent.scheduled_tasks / scheduled_task_runs).

A task starts as a proposal the agent made in a conversation; only the owner's confirmation makes
it active. Pause, resume and delete are the owner's own settings."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.agent.session_time import platform_zone

from .recurrence import describe, next_due

_COLUMNS = (
    "id, owner_id, agent_id, configuration_id, channel, mode, source_conversation_id, source_turn_id, "
    "source_run_id, title, instruction, recurrence, end_date, replaces_id, state, end_reason, anchor_at, "
    "next_run_at, consecutive_failures, created_at, decided_at, updated_at"
)
_KEYS = tuple(c.strip() for c in _COLUMNS.split(","))
OPEN_STATES = ("active", "paused")
MAX_FAILURES = 3


class ScheduleError(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code, self.status = code, status


def _row(value: Any) -> dict[str, Any] | None:
    return None if value is None else dict(zip(_KEYS, value, strict=True))


def _end(row: dict[str, Any]) -> str | None:
    value = row.get("end_date")
    return value.isoformat() if isinstance(value, date) else value


def schedule_text(row: dict[str, Any]) -> str:
    return describe(row["recurrence"], _end(row))


def compute_next(row: dict[str, Any], after: datetime) -> datetime | None:
    zone, _label = platform_zone()
    anchor = row.get("anchor_at") or after
    return next_due(row["recurrence"], after, zone, anchor=anchor, end_date=_end(row))


def schedule_first_run(row: dict[str, Any]) -> str | None:
    """The next due time a proposal would get if confirmed now (platform zone text)."""
    now = datetime.now(UTC)
    due = (
        compute_next(row | {"anchor_at": now}, now)
        if row["state"] == "proposed"
        else row["next_run_at"]
    )
    if due is None:
        return None
    zone, _label = platform_zone()
    return str(due.astimezone(zone).strftime("%Y-%m-%d %H:%M"))


class ScheduledTasks:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _connect(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self._dsn)

    # -- proposals ------------------------------------------------------------------------------
    def conversation(self, conversation_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT owner_id, agent_id, configuration_id, channel, mode FROM platform_conversation.heads WHERE id=%s",
                (conversation_id,),
            ).fetchone()
        return (
            None
            if row is None
            else dict(
                zip(
                    ("owner_id", "agent_id", "configuration_id", "channel", "mode"),
                    row,
                    strict=True,
                )
            )
        )

    def is_run_conversation(self, conversation_id: UUID) -> bool:
        with self._connect() as c:
            row = c.execute(
                "SELECT 1 FROM platform_agent.scheduled_task_runs WHERE conversation_id=%s LIMIT 1",
                (conversation_id,),
            ).fetchone()
        return row is not None

    def propose(
        self,
        *,
        conversation_id: UUID,
        turn_id: UUID,
        run_id: UUID,
        owner_id: UUID,
        title: str,
        instruction: str,
        recurrence: dict[str, Any],
        end_date: str | None,
        replaces_id: UUID | None,
    ) -> dict[str, Any]:
        """A new proposal supersedes a proposed one of the same conversation."""
        head = self.conversation(conversation_id)
        if head is None or head["owner_id"] != owner_id:
            raise ScheduleError("schedule_conversation_unavailable", 404)
        if replaces_id is not None:
            replaced = self.get(replaces_id, owner_id)
            if (
                replaced is None
                or replaced["agent_id"] != head["agent_id"]
                or replaced["state"] not in OPEN_STATES
            ):
                raise ScheduleError("schedule_not_found", 404)
        identity = uuid4()
        with self._connect() as c:
            c.execute(
                "UPDATE platform_agent.scheduled_tasks SET state='superseded', updated_at=now() "
                "WHERE source_conversation_id=%s AND state='proposed'",
                (conversation_id,),
            )
            c.execute(
                "INSERT INTO platform_agent.scheduled_tasks (id, owner_id, agent_id, configuration_id, channel, mode, "
                "source_conversation_id, source_turn_id, source_run_id, title, instruction, recurrence, end_date, "
                "replaces_id, state) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'proposed')",
                (
                    identity,
                    owner_id,
                    head["agent_id"],
                    head["configuration_id"],
                    head["channel"],
                    head["mode"],
                    conversation_id,
                    turn_id,
                    run_id,
                    title,
                    instruction,
                    Jsonb(recurrence),
                    end_date,
                    replaces_id,
                ),
            )
        row = self.get(identity)
        assert row is not None
        return row

    def get(self, identity: UUID, owner: UUID | None = None) -> dict[str, Any] | None:
        with self._connect() as c:
            return _row(
                c.execute(
                    f"SELECT {_COLUMNS} FROM platform_agent.scheduled_tasks WHERE id=%s"
                    + (" AND owner_id=%s" if owner else ""),
                    (identity, owner) if owner else (identity,),
                ).fetchone()
            )

    def for_run(self, run_id: UUID) -> list[dict[str, Any]]:
        with self._connect() as c:
            rows = c.execute(
                f"SELECT {_COLUMNS} FROM platform_agent.scheduled_tasks WHERE source_run_id=%s ORDER BY created_at, id",
                (run_id,),
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def confirm(self, identity: UUID, owner: UUID, now: datetime | None = None) -> dict[str, Any]:
        moment = now or datetime.now(UTC)
        row = self.get(identity, owner)
        if row is None:
            raise ScheduleError("schedule_not_found", 404)
        if row["state"] != "proposed":
            raise ScheduleError("schedule_not_open")
        first = compute_next(row | {"anchor_at": moment}, moment)
        if first is None:
            raise ScheduleError("schedule_no_future_run")
        with self._connect() as c:
            done = c.execute(
                "UPDATE platform_agent.scheduled_tasks SET state='active', anchor_at=%s, next_run_at=%s, "
                "decided_at=%s, updated_at=%s WHERE id=%s AND owner_id=%s AND state='proposed'",
                (moment, first, moment, moment, identity, owner),
            ).rowcount
            if not done:
                raise ScheduleError("schedule_not_open")
            if row["replaces_id"] is not None:
                c.execute(
                    "UPDATE platform_agent.scheduled_tasks SET state='replaced', next_run_at=NULL, end_reason='replaced', "
                    "updated_at=%s WHERE id=%s AND owner_id=%s AND state IN ('active','paused')",
                    (moment, row["replaces_id"], owner),
                )
        confirmed = self.get(identity, owner)
        assert confirmed is not None
        return confirmed

    def decline(self, identity: UUID, owner: UUID) -> dict[str, Any]:
        with self._connect() as c:
            done = c.execute(
                "UPDATE platform_agent.scheduled_tasks SET state='declined', decided_at=now(), updated_at=now() "
                "WHERE id=%s AND owner_id=%s AND state='proposed'",
                (identity, owner),
            ).rowcount
        row = self.get(identity, owner)
        if row is None:
            raise ScheduleError("schedule_not_found", 404)
        if not done:
            raise ScheduleError("schedule_not_open")
        return row

    # -- the owner's settings -------------------------------------------------------------------
    def owned(self, owner: UUID, agent_id: UUID) -> list[dict[str, Any]]:
        with self._connect() as c:
            rows = c.execute(
                f"SELECT {_COLUMNS} FROM platform_agent.scheduled_tasks WHERE owner_id=%s AND agent_id=%s "
                "AND state IN ('active','paused') ORDER BY created_at, id",
                (owner, agent_id),
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def last_run(self, task_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT due_at, status, error_code FROM platform_agent.scheduled_task_runs WHERE task_id=%s "
                "ORDER BY due_at DESC LIMIT 1",
                (task_id,),
            ).fetchone()
        return None if row is None else {"due_at": row[0], "status": row[1], "error_code": row[2]}

    def pause(self, identity: UUID, owner: UUID, agent_id: UUID) -> dict[str, Any]:
        return self._set(identity, owner, agent_id, "active", "paused")

    def resume(
        self, identity: UUID, owner: UUID, agent_id: UUID, now: datetime | None = None
    ) -> dict[str, Any]:
        return self._set(identity, owner, agent_id, "paused", "active", now)

    def delete(self, identity: UUID, owner: UUID, agent_id: UUID) -> dict[str, Any]:
        return self._set(identity, owner, agent_id, None, "deleted")

    def _set(
        self,
        identity: UUID,
        owner: UUID,
        agent_id: UUID,
        source: str | None,
        target: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        moment = now or datetime.now(UTC)
        row = self.get(identity, owner)
        if row is None or row["agent_id"] != agent_id or row["state"] not in OPEN_STATES:
            raise ScheduleError("schedule_not_found", 404)
        if source is not None and row["state"] != source:
            raise ScheduleError("schedule_already_" + row["state"])
        following = compute_next(row, moment) if target == "active" else None
        if target == "active" and following is None:
            raise ScheduleError("schedule_no_future_run")
        with self._connect() as c:
            c.execute(
                "UPDATE platform_agent.scheduled_tasks SET state=%s, next_run_at=%s, consecutive_failures=0, "
                "end_reason=NULL, updated_at=%s WHERE id=%s AND owner_id=%s AND state IN ('active','paused')",
                (target, following, moment, identity, owner),
            )
        changed = self.get(identity, owner)
        assert changed is not None
        return changed

    # -- runs -----------------------------------------------------------------------------------
    def claim_due(
        self, now: datetime, limit: int = 20
    ) -> list[tuple[dict[str, Any], UUID, datetime]]:
        """Due active tasks: each gets a run row for its due time and moves on to its next due time
        (missed occurrences are not repeated). Returns (task, run id, due time)."""
        claimed: list[tuple[dict[str, Any], UUID, datetime]] = []
        with self._connect() as c:
            rows = c.execute(
                f"SELECT {_COLUMNS} FROM platform_agent.scheduled_tasks WHERE state='active' AND next_run_at <= %s "
                "ORDER BY next_run_at, id LIMIT %s FOR UPDATE SKIP LOCKED",
                (now, limit),
            ).fetchall()
            for raw in rows:
                row = dict(zip(_KEYS, raw, strict=True))
                due = row["next_run_at"]
                following = compute_next(row, max(now, due))
                run_id = uuid4()
                inserted = c.execute(
                    "INSERT INTO platform_agent.scheduled_task_runs (id, task_id, due_at, status) "
                    "VALUES (%s,%s,%s,'running') ON CONFLICT (task_id, due_at) DO NOTHING",
                    (run_id, row["id"], due),
                ).rowcount
                c.execute(
                    "UPDATE platform_agent.scheduled_tasks SET next_run_at=%s, state=%s, end_reason=%s, updated_at=%s WHERE id=%s",
                    (
                        following,
                        "active" if following else "ended",
                        None if following else "finished",
                        now,
                        row["id"],
                    ),
                )
                if inserted:
                    claimed.append((row, run_id, due))
        return claimed

    def started(self, run_id: UUID, conversation_id: UUID, turn_id: UUID) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_agent.scheduled_task_runs SET conversation_id=%s, turn_id=%s WHERE id=%s",
                (conversation_id, turn_id, run_id),
            )

    def running(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT r.id, r.task_id, r.due_at, r.conversation_id, r.turn_id, t.status, r.started_at "
                "FROM platform_agent.scheduled_task_runs r LEFT JOIN platform_conversation.turns t ON t.id = r.turn_id "
                "WHERE r.status='running' ORDER BY r.started_at LIMIT %s",
                (limit,),
            ).fetchall()
        keys = (
            "id",
            "task_id",
            "due_at",
            "conversation_id",
            "turn_id",
            "turn_status",
            "started_at",
        )
        return [dict(zip(keys, r, strict=True)) for r in rows]

    def answer(self, turn_id: UUID) -> str:
        """The agent's text of the turn, in order."""
        with self._connect() as c:
            rows = c.execute(
                "SELECT m.text FROM platform_conversation.session_messages m JOIN platform_conversation.session_runs r "
                "ON r.id = m.run_id WHERE r.turn_id=%s ORDER BY m.step_index, m.seq",
                (turn_id,),
            ).fetchall()
        return "\n\n".join(str(r[0]) for r in rows if r[0])

    def pending_offers(self, turn_id: UUID) -> int:
        """Business operations the run proposed that still wait for the owner's confirmation."""
        with self._connect() as c:
            row = c.execute(
                "SELECT count(*) FROM platform_conversation.session_tool_results r "
                "JOIN platform_conversation.session_tool_calls c ON c.id = r.tool_call_id "
                "LEFT JOIN platform_agent.action_confirmations k ON k.offer_id = r.offer_id "
                "WHERE c.turn_id=%s AND r.offer_id IS NOT NULL AND k.id IS NULL",
                (turn_id,),
            ).fetchone()
        return int(row[0]) if row else 0

    def finish(
        self,
        run_id: UUID,
        status: str,
        error_code: str | None,
        message: str,
        now: datetime | None = None,
    ) -> None:
        """Ends the run, keeps the failure count of the task (pausing it after MAX_FAILURES) and
        writes the owner's inbox row."""
        moment = now or datetime.now(UTC)
        with self._connect() as c:
            row = c.execute(
                "UPDATE platform_agent.scheduled_task_runs SET status=%s, error_code=%s, finished_at=%s "
                "WHERE id=%s AND status='running' RETURNING task_id, conversation_id",
                (status, error_code, moment, run_id),
            ).fetchone()
            if row is None:
                return
            task_id, conversation_id = row
            task = c.execute(
                "UPDATE platform_agent.scheduled_tasks SET consecutive_failures = CASE WHEN %s THEN 0 ELSE consecutive_failures + 1 END, "
                "updated_at=%s WHERE id=%s RETURNING owner_id, agent_id, title, consecutive_failures, state",
                (status == "succeeded", moment, task_id),
            ).fetchone()
            assert task is not None
            owner, agent_id, title, failures, state = task
            if status != "succeeded" and failures >= MAX_FAILURES and state == "active":
                c.execute(
                    "UPDATE platform_agent.scheduled_tasks SET state='paused', next_run_at=NULL, end_reason='failed_repeatedly', "
                    "updated_at=%s WHERE id=%s",
                    (moment, task_id),
                )
                message += f"\n\n已连续 {failures} 次失败，任务已暂停；处理好原因后可在对话中让智能体恢复。"
            agent = c.execute(
                "SELECT payload->'configuration'->>'name' FROM platform_agent.agents WHERE id=%s",
                (agent_id,),
            ).fetchone()
            c.execute(
                "INSERT INTO platform_runtime.node_notifications (id, task_id, terminal_revision, recipient_id, instance_id, "
                "business_name, node_name, message, created_at, kind, conversation_id, agent_id, scheduled_run_id) "
                "VALUES (%s, NULL, 1, %s, NULL, %s, %s, %s, %s, 'scheduled_task', %s, %s, %s) ON CONFLICT DO NOTHING",
                (
                    uuid4(),
                    owner,
                    (agent[0] if agent and agent[0] else "智能体")[:200],
                    title,
                    message[:4000],
                    moment,
                    conversation_id,
                    agent_id,
                    run_id,
                ),
            )
