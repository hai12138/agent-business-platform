"""Pushing inbox reminders to WeChat: delivery, the pending summary and the keepalive notice.

Policy (CR-CHANNEL-CLAWBOT 4.7): first with the context token, then once without one (both done by
`ClawbotService.send_text`); still refused as stale/paused means `pending` (no more retries, one
summary on the person's next message); rate limits and network errors retry with a backoff, three
attempts at most. The inbox row always stays; this only records the WeChat outcome."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

from .domain import ChannelError
from .repository import ClawbotStore
from .service import ClawbotService

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 60
SUMMARY_LISTED = 10
STALE_CODES = frozenset({"clawbot_stale_session", "clawbot_paused"})
KEEPALIVE_TEXT = "回复任意内容，即可继续接收业务提醒。"


def summary_text(messages: list[str]) -> str:
    lines = [f"{i}. {text}" for i, text in enumerate(messages[:SUMMARY_LISTED], 1)]
    if len(messages) > SUMMARY_LISTED:
        lines.append(f"…等 {len(messages)} 条")
    return f"你有 {len(messages)} 条未送达的提醒：\n" + "\n".join(lines)


class ReminderDelivery:
    def __init__(
        self,
        store: ClawbotStore,
        service: ClawbotService,
        public_base_url: str | None = None,
        clock: Callable[[], datetime] | None = None,
        interval: float = 10.0,
    ) -> None:
        self.store, self.service = store, service
        self._base = (public_base_url or "").rstrip("/") or None
        self._clock = clock or (lambda: datetime.now(UTC))
        self._interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # -- new inbox rows -------------------------------------------------------------------------
    def deliver_cycle(self, limit: int = 50) -> int:
        sent = 0
        for row in self.store.due_deliveries(self._clock(), limit):
            try:
                sent += self._deliver(
                    row["notification_id"], row["binding_id"], row["message"], int(row["attempts"])
                )
            except Exception as error:  # noqa: BLE001 - one reminder never stops the cycle
                logger.warning("reminder delivery failed: %s", type(error).__name__)
        return sent

    def _deliver(self, notification_id: UUID, binding_id: UUID, message: str, attempts: int) -> int:
        text = message + (f"\n查看：{self._base}/h5" if self._base else "")
        attempts += 1
        try:
            ids = self.service.send_text(binding_id, text, "reminder")
        except ChannelError as error:
            if error.code in STALE_CODES:
                self.store.record_delivery(
                    notification_id, binding_id, "pending", attempts, error.code
                )
            elif attempts >= MAX_ATTEMPTS or error.code == "clawbot_binding_inactive":
                self.store.record_delivery(
                    notification_id, binding_id, "failed", attempts, error.code
                )
            else:
                retry_at = self._clock() + timedelta(seconds=BACKOFF_SECONDS * 2 ** (attempts - 1))
                self.store.record_delivery(
                    notification_id, binding_id, "retry", attempts, error.code, False, retry_at
                )
            return 0
        self.store.record_delivery(
            notification_id,
            binding_id,
            "sent",
            attempts,
            None,
            self.store.outbound_tokenless(ids[0]),
        )
        return 1

    # -- the person wrote again -----------------------------------------------------------------
    def flush_pending(self, binding_id: UUID) -> bool:
        """One summary of every undelivered reminder; called before the new message is handled."""
        pending = self.store.pending_deliveries(binding_id)
        if not pending:
            return False
        try:
            self.service.send_text(
                binding_id, summary_text([r["message"] for r in pending]), "summary"
            )
        except ChannelError as error:
            logger.warning("reminder summary failed: %s", error.code)
            return False
        self.store.mark_summary_sent(binding_id, [r["notification_id"] for r in pending])
        return True

    # -- keepalive ------------------------------------------------------------------------------
    def keepalive_cycle(self) -> int:
        sent = 0
        for row in self.store.keepalive_candidates(self._clock()):
            self.store.set_keepalive(
                row["binding_id"], row["context_at"]
            )  # once per window, even if refused
            try:
                self.service.send_text(row["binding_id"], KEEPALIVE_TEXT, "keepalive")
                sent += 1
            except ChannelError as error:
                logger.warning("keepalive failed: %s", error.code)
        return sent

    # -- thread ---------------------------------------------------------------------------------
    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()

        def run() -> None:
            while not self._stop.is_set():
                try:
                    self.deliver_cycle()
                    self.keepalive_cycle()
                except Exception as error:  # noqa: BLE001
                    logger.warning("reminder delivery cycle failed: %s", type(error).__name__)
                self._stop.wait(self._interval)

        self._thread = threading.Thread(target=run, name="clawbot-reminders", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
