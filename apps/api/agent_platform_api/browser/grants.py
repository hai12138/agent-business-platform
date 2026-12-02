# ruff: noqa: E501
"""Task-level browser authorization (platform_browser.task_grant): one plan the user confirms.

Inside a confirmed plan the agent's browser_act runs without a per-step confirmation; the plan
holds the sites, allowed actions, recipients, contents and attachments the user agreed to."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

_COLUMNS = "id, conversation_id, turn_id, run_id, owner_id, goal, sites, actions, recipients, details, attachment_ids, state, end_reason, created_at, decided_at, ended_at"
_KEYS = tuple(c.strip() for c in _COLUMNS.split(","))
OPEN_STATES = ("proposed", "active")


class GrantError(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code, self.status = code, status


class TaskGrants:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def propose(
        self,
        *,
        conversation_id: UUID,
        turn_id: UUID,
        run_id: UUID,
        owner_id: UUID,
        goal: str,
        sites: list[str],
        actions: list[str],
        recipients: list[str],
        details: list[dict[str, str]],
        attachment_ids: list[str],
    ) -> UUID:
        """A new plan replaces any proposed or active one of the conversation."""
        identity = uuid4()
        with psycopg.connect(self._dsn) as c:
            c.execute(
                "UPDATE platform_browser.task_grant SET state='superseded', ended_at=now() WHERE conversation_id=%s AND state IN ('proposed','active')",
                (conversation_id,),
            )
            c.execute(
                "INSERT INTO platform_browser.task_grant (id, conversation_id, turn_id, run_id, owner_id, goal, sites, actions, recipients, details, attachment_ids, state)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'proposed')",
                (
                    identity,
                    conversation_id,
                    turn_id,
                    run_id,
                    owner_id,
                    goal,
                    Jsonb(sites),
                    Jsonb(actions),
                    Jsonb(recipients),
                    Jsonb(details),
                    Jsonb(attachment_ids),
                ),
            )
        return identity

    def get(self, identity: UUID, owner: UUID | None = None) -> dict[str, Any] | None:
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.task_grant WHERE id=%s"
                + (" AND owner_id=%s" if owner else ""),
                (identity, owner) if owner else (identity,),
            ).fetchone()
        return None if row is None else dict(zip(_KEYS, row, strict=True))

    def for_run(self, run_id: UUID) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.task_grant WHERE run_id=%s ORDER BY created_at, id",
                (run_id,),
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def active(self, conversation_id: UUID, owner_id: UUID) -> dict[str, Any] | None:
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.task_grant WHERE conversation_id=%s AND owner_id=%s AND state='active'",
                (conversation_id, owner_id),
            ).fetchone()
        return None if row is None else dict(zip(_KEYS, row, strict=True))

    def latest(self, conversation_id: UUID, owner_id: UUID) -> dict[str, Any] | None:
        """The proposed or active plan, the most recent first."""
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.task_grant WHERE conversation_id=%s AND owner_id=%s AND state IN ('proposed','active') ORDER BY created_at DESC LIMIT 1",
                (conversation_id, owner_id),
            ).fetchone()
        return None if row is None else dict(zip(_KEYS, row, strict=True))

    def recent(self, conversation_id: UUID, minutes: int = 30) -> list[dict[str, Any]]:
        """Plans of the conversation that changed state lately, oldest first."""
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.task_grant WHERE conversation_id=%s AND state<>'proposed'"
                " AND coalesce(ended_at, decided_at, created_at) > now() - make_interval(mins => %s) ORDER BY coalesce(ended_at, decided_at, created_at)",
                (conversation_id, minutes),
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def _move(
        self, identity: UUID, owner: UUID, source: str, state: str, reason: str | None
    ) -> None:
        finished = state != "active"
        with psycopg.connect(self._dsn) as c:
            done = c.execute(
                "UPDATE platform_browser.task_grant SET state=%s, end_reason=%s, decided_at=coalesce(decided_at, now())"
                + (", ended_at=now()" if finished else "")
                + " WHERE id=%s AND owner_id=%s AND state=%s",
                (state, reason, identity, owner, source),
            ).rowcount
        if not done:
            if self.get(identity, owner) is None:
                raise GrantError("plan_not_found", 404)
            raise GrantError("plan_not_open")

    def confirm(self, identity: UUID, owner: UUID) -> None:
        self._move(identity, owner, "proposed", "active", None)

    def decline(self, identity: UUID, owner: UUID) -> None:
        self._move(identity, owner, "proposed", "declined", None)

    def end(self, identity: UUID, owner: UUID, reason: str = "user") -> None:
        self._move(identity, owner, "active", "ended", reason[:120])

    def end_conversation(self, conversation_id: UUID, reason: str = "context_reclaimed") -> int:
        """The browser context is gone: a plan about its page no longer authorizes anything."""
        with psycopg.connect(self._dsn) as c:
            return c.execute(
                "UPDATE platform_browser.task_grant SET state=CASE WHEN state='active' THEN 'ended' ELSE 'superseded' END, end_reason=%s, ended_at=now() WHERE conversation_id=%s AND state IN ('proposed','active')",
                (reason, conversation_id),
            ).rowcount
