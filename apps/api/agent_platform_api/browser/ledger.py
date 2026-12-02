"""Postgres audit ledger of browser steps and screenshots (platform_browser)."""

from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID, uuid4

import psycopg


class PostgresBrowserLedger:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def record(self, step: dict[str, Any]) -> UUID:
        identity, shot = uuid4(), None
        with psycopg.connect(self._dsn) as connection:
            png: bytes | None = step.get("screenshot")
            if png:
                shot = uuid4()
                connection.execute(
                    "INSERT INTO platform_browser.screenshot"
                    " (id, conversation_id, owner_id, png, byte_length, sha256)"
                    " VALUES (%s,%s,%s,%s,%s,%s)",
                    (
                        shot,
                        step["conversation_id"],
                        step["owner_id"],
                        png,
                        len(png),
                        hashlib.sha256(png).hexdigest(),
                    ),
                )
            connection.execute(
                "INSERT INTO platform_browser.step (id, conversation_id, turn_id, run_id, owner_id,"
                " tool_name, url, page_title, action, screenshot_id, outcome, error_code,"
                " duration_ms) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    identity,
                    step["conversation_id"],
                    step["turn_id"],
                    step["run_id"],
                    step["owner_id"],
                    step["tool_name"],
                    (step.get("url") or None) and step["url"][:4000],
                    (step.get("page_title") or None) and step["page_title"][:500],
                    step["action"][:500],
                    shot,
                    step["outcome"],
                    step.get("error_code"),
                    step.get("duration_ms", 0),
                ),
            )
        return identity

    def screenshot(self, step_id: UUID, owner_id: UUID) -> bytes | None:
        """The PNG of a step, only for the conversation's owner."""
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT s.png FROM platform_browser.step t"
                " JOIN platform_browser.screenshot s ON s.id = t.screenshot_id"
                " WHERE t.id = %s AND t.owner_id = %s",
                (step_id, owner_id),
            ).fetchone()
        return None if row is None else bytes(row[0])
