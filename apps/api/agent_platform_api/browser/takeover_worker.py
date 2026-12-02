"""Worker step of human takeovers: refresh the live frame, replay the user's input in order, end
a takeover whose browser context is gone, and write one ledger step per finished takeover."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from .session import BrowserError, BrowserSessions
from .takeover import Takeovers
from .tools import BrowserLedger

logger = logging.getLogger(__name__)
FRAME_SECONDS = 1.0


class TakeoverWorker:
    def __init__(
        self, sessions: BrowserSessions, takeovers: Takeovers, ledger: BrowserLedger
    ) -> None:
        self._sessions, self._takeovers, self._ledger = sessions, takeovers, ledger
        self._last_frame: dict[Any, float] = {}

    def run_once(self, now: float | None = None) -> int:
        """One pass over the open takeovers; returns how many inputs were replayed."""
        moment = time.monotonic() if now is None else now
        replayed = 0
        for row in self._takeovers.open_ones():
            identity, conversation, owner = row["id"], row["conversation_id"], row["owner_id"]
            if not self._sessions.has_session(conversation):
                self._takeovers.end(identity, None, "context_reclaimed")
                continue
            for kind, value in self._takeovers.take_inputs(identity, owner):
                try:
                    self._sessions.apply_input(conversation, kind, value)
                except BrowserError:
                    logger.warning(
                        "takeover input %s was not applied", kind
                    )  # kind only, never the content
                replayed += 1
                self._last_frame.pop(identity, None)  # show the effect at once
            if moment - self._last_frame.get(identity, -FRAME_SECONDS) >= FRAME_SECONDS:
                self._frame(row)
                self._last_frame[identity] = moment
        self._report_ended()
        return replayed

    def _frame(self, row: dict[str, Any]) -> None:
        try:
            image, width, height = self._sessions.capture_frame(row["conversation_id"])
        except BrowserError:
            return
        self._takeovers.put_frame(row["id"], image, "image/jpeg", width, height)

    def _report_ended(self) -> None:
        for row in self._takeovers.unreported():
            screenshot = None
            try:
                if self._sessions.has_session(row["conversation_id"]):
                    screenshot = self._sessions.capture_frame(row["conversation_id"])[0]
            except BrowserError:
                screenshot = None
            counts = row["input_counts"] or {}
            parts = [
                f"点击 {counts.get('click', 0)}",
                f"拖动 {counts.get('drag', 0)}",
                f"滚动 {counts.get('wheel', 0)}",
                f"按键 {counts.get('key', 0)}",
                f"输入 {counts.get('text', 0)} 个字符",
            ]
            self._ledger.record(
                {
                    "conversation_id": row["conversation_id"],
                    "turn_id": row["turn_id"],
                    "run_id": row["run_id"],
                    "owner_id": row["owner_id"],
                    "tool_name": "browser_handoff",
                    "url": None,
                    "page_title": None,
                    "action": (
                        f"人工接管结束（{row['end_reason'] or 'user'}）："
                        f"{'，'.join(parts)}（输入内容不记录）"
                    ),
                    "screenshot": screenshot,
                    "outcome": "ok",
                    "error_code": None,
                    "duration_ms": int(
                        (row["ended_at"] - row["created_at"]).total_seconds() * 1000
                    ),
                }
            )
            self._takeovers.mark_reported(row["id"])
            self._last_frame.pop(row["id"], None)

    def start(self, interval: float = 0.1) -> threading.Event:
        stop = threading.Event()

        def loop() -> None:
            while not stop.wait(interval):
                try:
                    self.run_once()
                except Exception:  # noqa: BLE001 - retried on the next tick
                    logger.exception("takeover worker tick failed")

        threading.Thread(target=loop, daemon=True, name="browser-takeover").start()
        return stop
