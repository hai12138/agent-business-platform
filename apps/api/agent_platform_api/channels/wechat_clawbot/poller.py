"""Receive loops of the ClawBot channel: one long-polling thread per active binding."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from .client import ClawbotError, ILinkClient
from .domain import MAX_BINDINGS_POLLED, Binding, InboundHandler, InboundMessage, parse_message
from .repository import ClawbotStore
from .service import ClawbotService

logger = logging.getLogger(__name__)
PAUSE = timedelta(hours=1)
BACKOFF_START, BACKOFF_MAX = 5.0, 300.0
HELP = "可用指令：帮助、当前智能体。其他文字会交给当前对接的智能体。"
NO_AGENT = "还没有选择对接的智能体，请在平台门户里选择"
NOT_YET = "已收到。智能体对接正在开通中。"
TEXT_ONLY = "暂时只支持文字消息，请在网页端发送图片和文件。"


class DefaultInboundHandler:
    """Step 2a: control commands only; the agent bridge replaces this in step 2b."""

    def __init__(self, store: ClawbotStore, agent_name: Callable[[UUID], str | None]) -> None:
        self._store, self._agent_name = store, agent_name

    def handle(self, binding: Binding, message: InboundMessage) -> str | None:
        if message.kind not in ("text", "voice"):
            return TEXT_ONLY
        command = message.text.strip()
        if command == "帮助":
            return HELP
        if command == "当前智能体":
            current = self._store.binding(binding.id)
            name = (
                None
                if current is None or current.current_agent_id is None
                else self._agent_name(current.current_agent_id)
            )
            return name or NO_AGENT
        return NOT_YET


class ClawbotPoller:
    def __init__(
        self,
        store: ClawbotStore,
        service: ClawbotService,
        client: Callable[[], ILinkClient],
        handler: InboundHandler,
        clock: Callable[[], datetime] | None = None,
        reconcile_seconds: float = 30.0,
        delivery: Any = None,
    ) -> None:
        self.delivery = delivery
        self.store, self.service, self._client, self.handler = store, service, client, handler
        self._clock = clock or (lambda: datetime.now(UTC))
        self._reconcile = reconcile_seconds
        self._threads: dict[UUID, tuple[threading.Thread, threading.Event]] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._manager: threading.Thread | None = None

    # -- one cycle ------------------------------------------------------------------------------
    def poll_once(self, binding_id: UUID) -> int | None:
        """One getupdates cycle; the number of messages handled, or None while paused. Errors other
        than a pause propagate (the loop backs off)."""
        binding = self.store.binding(binding_id)
        if binding is None or binding.state != "active":
            return None
        state = self.store.state(binding_id)
        if state["paused_until"] is not None and state["paused_until"] > self._clock():
            return None
        credentials = self.store.credentials(binding_id)
        owner = binding.platform_user_id
        try:
            body = self._client().getupdates(credentials, state["cursor"] or "")
        except ClawbotError as error:
            if error.kind == "paused":
                self.store.save_poll(
                    binding_id, owner, paused_until=self._clock() + PAUSE, error_code=error.code
                )
                return None
            self.store.save_poll(binding_id, owner, error_code=error.code)
            raise
        cursor = body.get("get_updates_buf")
        self.store.save_poll(
            binding_id, owner, cursor=cursor if cursor else None, clear_pause=True, clear_error=True
        )
        handled = 0
        for raw in body.get("msgs") or []:
            if isinstance(raw, dict) and self._one(binding, raw):
                handled += 1
        return handled

    def _one(self, binding: Binding, raw: dict) -> bool:  # type: ignore[type-arg]
        parsed = parse_message(raw)
        if parsed is None:
            return False
        external, kind, text = parsed
        if raw.get("from_user_id") != binding.ilink_user_id:
            if self.store.add_inbound(binding.id, external, kind, "", "ignored") is not None:
                logger.warning(
                    "clawbot message from another sender ignored: binding=%s", binding.id
                )
            return False
        stored = self.store.add_inbound(binding.id, external, kind, text, "received")
        if stored is None:
            return False
        context = raw.get("context_token")
        if isinstance(context, str) and context:
            self.store.save_poll(
                binding.id, binding.platform_user_id, context=(context, binding.ilink_user_id)
            )
        if self.delivery is not None:
            try:
                self.delivery.flush_pending(binding.id)
            except Exception as error:  # noqa: BLE001
                logger.warning("clawbot summary failed: %s", type(error).__name__)
        message = InboundMessage(stored, external, kind, text, self._clock())
        try:
            reply = self.handler.handle(binding, message)
            if reply:
                self.service.send_text(binding.id, reply, "reply")
        except Exception as error:  # noqa: BLE001 - one message never stops the loop
            logger.warning(
                "clawbot message handling failed: %s", getattr(error, "code", type(error).__name__)
            )
        return True

    # -- threads --------------------------------------------------------------------------------
    def _loop(self, binding_id: UUID, stop: threading.Event) -> None:
        delay = BACKOFF_START
        while not stop.is_set() and not self._stop.is_set():
            try:
                result = self.poll_once(binding_id)
                delay = BACKOFF_START
                if result is None:
                    current = self.store.binding(binding_id)
                    if current is None or current.state != "active":
                        return
                    stop.wait(60.0)
            except ClawbotError:
                stop.wait(delay)
                delay = min(delay * 2, BACKOFF_MAX)
            except Exception as error:  # noqa: BLE001
                logger.warning("clawbot poll failed: %s", type(error).__name__)
                stop.wait(delay)
                delay = min(delay * 2, BACKOFF_MAX)

    def start_binding(self, binding_id: UUID) -> None:
        with self._lock:
            known = self._threads.get(binding_id)
            if known is not None and known[0].is_alive():
                return
            if len(self._threads) >= MAX_BINDINGS_POLLED:
                logger.warning("clawbot poller cap reached")
                return
            stop = threading.Event()
            thread = threading.Thread(
                target=self._loop,
                args=(binding_id, stop),
                name=f"clawbot-{binding_id}",
                daemon=True,
            )
            self._threads[binding_id] = (thread, stop)
            thread.start()

    def stop_binding(self, binding_id: UUID) -> None:
        with self._lock:
            known = self._threads.pop(binding_id, None)
        if known is not None:
            known[1].set()

    def reconcile(self) -> None:
        try:
            self.service.retire_superseded()
        except Exception as error:  # noqa: BLE001
            logger.warning("clawbot rebinding reconcile failed: %s", type(error).__name__)
        active = set(self.store.active_ids())
        for binding_id in active:
            self.start_binding(binding_id)
        for binding_id in list(self._threads):
            if binding_id not in active:
                self.stop_binding(binding_id)

    def running(self) -> set[UUID]:
        with self._lock:
            return {i for i, (t, _) in self._threads.items() if t.is_alive()}

    def start(self) -> None:
        if self._manager is not None:
            return
        self._stop.clear()

        def run() -> None:
            while not self._stop.is_set():
                try:
                    self.reconcile()
                except Exception as error:  # noqa: BLE001
                    logger.warning("clawbot reconcile failed: %s", type(error).__name__)
                self._stop.wait(self._reconcile)

        self._manager = threading.Thread(target=run, name="clawbot-poller", daemon=True)
        self._manager.start()
        if self.delivery is not None:
            self.delivery.start()

    def stop(self) -> None:
        self._stop.set()
        if self.delivery is not None:
            self.delivery.stop()
        with self._lock:
            threads = list(self._threads.values())
            self._threads.clear()
        for _, event in threads:
            event.set()
        if self._manager is not None:
            self._manager.join(timeout=2)
            self._manager = None
