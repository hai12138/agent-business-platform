"""Worker step of confirmed browser actions and answered secure inputs.

The API only records the user's decision. This step runs where the browser contexts live: it
verifies the page and target are unchanged (else the action is invalidated), performs the action
or types the user's input, records the outcome and screenshot, and never calls a model."""

from __future__ import annotations

import logging
import threading
from typing import Any
from uuid import UUID

from .pending import PendingActions
from .session import BrowserError, BrowserSessions
from .tools import BrowserLedger

logger = logging.getLogger(__name__)


class BrowserActionWorker:
    def __init__(
        self,
        sessions: BrowserSessions,
        pending: PendingActions,
        ledger: BrowserLedger,
        uploads: Any = None,
    ) -> None:
        self._sessions, self._pending, self._ledger, self._uploads = (
            sessions,
            pending,
            ledger,
            uploads,
        )

    def run_once(self, limit: int = 5) -> int:
        handled = 0
        for row in self._pending.ready(limit):
            self._handle(row)
            handled += 1
        return handled

    def _audit(
        self,
        row: dict[str, Any],
        tool: str,
        action: str,
        outcome: str,
        code: str | None,
        snapshot: dict[str, Any] | None,
    ) -> None:
        self._ledger.record(
            {
                "conversation_id": row["conversation_id"],
                "turn_id": row["turn_id"],
                "run_id": row["run_id"],
                "owner_id": row["owner_id"],
                "tool_name": tool,
                "url": snapshot["url"] if snapshot else row["page_url"],
                "page_title": snapshot["title"] if snapshot else None,
                "action": action[:500],
                "screenshot": snapshot["screenshot"] if snapshot else None,
                "outcome": outcome,
                "error_code": code,
                "duration_ms": 0,
            }
        )

    def _handle(self, row: dict[str, Any]) -> None:
        identity: UUID = row["id"]
        conversation: UUID = row["conversation_id"]
        owner: UUID = row["owner_id"]
        spec = self._spec(row)
        if not self._sessions.has_session(conversation):
            self._pending.finish(identity, "invalidated", "context_reclaimed")
            return
        try:
            if row["kind"] == "ask_user":
                self._ask(row, spec)
            else:
                self._act(row, spec)
        except BrowserError as error:
            state = "invalidated" if error.code == "page_changed" else "failed"
            self._pending.finish(identity, state, error.code)
            tool = "browser_ask_user" if row["kind"] == "ask_user" else "browser_act"
            self._audit(
                row, tool, f"{row['action']}未执行：{error.code}", "error", error.code, None
            )
        except Exception:  # noqa: BLE001 - a stable code only; nothing from the page or input leaks
            logger.exception("browser pending action failed")
            self._pending.finish(identity, "failed", "browser_action_failed")
        _ = owner

    @staticmethod
    def _spec(row: dict[str, Any]) -> dict[str, Any]:
        with_spec = row.get("spec")
        return with_spec if isinstance(with_spec, dict) else {}

    def _act(self, row: dict[str, Any], spec: dict[str, Any]) -> None:
        file = None
        if spec.get("action") == "upload":
            file = (
                self._uploads.fetch(
                    row["conversation_id"], row["owner_id"], str(spec.get("attachment_id"))
                )
                if self._uploads is not None
                else None
            )
            if file is None:
                raise BrowserError("upload_file_missing")
        snapshot = self._sessions.act(
            row["conversation_id"],
            int(spec["ref"]),
            str(spec["action"]),
            row["fingerprint"],
            spec.get("value"),
            file,
        )
        self._pending.finish(
            row["id"],
            "executed",
            None,
            snapshot["screenshot"],
            row["conversation_id"],
            row["owner_id"],
        )
        self._audit(
            row, "browser_act", f"已执行：{row['action']} {row['target']}", "ok", None, snapshot
        )

    def _ask(self, row: dict[str, Any], spec: dict[str, Any]) -> None:
        text = self._pending.take_input(row["id"], row["owner_id"])
        if text is None:
            self._pending.finish(row["id"], "failed", "input_unreadable")
            return
        length = len(text)
        try:
            self._sessions.fill_secret(
                row["conversation_id"], int(spec["ref"]), row["fingerprint"], text
            )
        finally:
            del text
        self._pending.finish(row["id"], "executed")
        self._audit(
            row,
            "browser_ask_user",
            f"用户输入已填入（{length} 个字符，内容不记录）",
            "ok",
            None,
            None,
        )

    def start(self, interval: float = 1.0) -> threading.Event:
        stop = threading.Event()

        def loop() -> None:
            while not stop.wait(interval):
                try:
                    self.run_once()
                except Exception:  # noqa: BLE001 - retried on the next tick
                    logger.exception("browser action worker tick failed")

        threading.Thread(target=loop, daemon=True, name="browser-actions").start()
        return stop
