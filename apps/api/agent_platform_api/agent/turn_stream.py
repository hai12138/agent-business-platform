"""Fan-out of the best-effort turn preview: one LISTEN connection and thread per API process."""

import asyncio
import base64
import hashlib
import json
import queue
import secrets
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from agent_platform_api.provider_execution.stream_preview import PREVIEW_CHANNEL

MAX_STREAMS_PER_SUBJECT = 4
QUEUE_LIMIT = 512


class TooManyStreams(Exception):
    pass


@dataclass(frozen=True)
class TicketGrant:
    subject: UUID
    conversation: UUID
    turn: UUID
    expires: float


class StreamTickets:
    """Process-local single-use tickets; only the sha256 of a ticket is kept."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, ttl: float = 60.0) -> None:
        self._clock, self._ttl = clock, ttl
        self._lock = threading.Lock()
        self._grants: dict[str, TicketGrant] = {}

    @staticmethod
    def _digest(ticket: str) -> str:
        return hashlib.sha256(ticket.encode()).hexdigest()

    def issue(self, subject: UUID, conversation: UUID, turn: UUID) -> str:
        ticket = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
        with self._lock:
            self._sweep()
            self._grants[self._digest(ticket)] = TicketGrant(
                subject, conversation, turn, self._clock() + self._ttl
            )
        return ticket

    def consume(self, ticket: str) -> TicketGrant | None:
        with self._lock:
            self._sweep()
            return self._grants.pop(self._digest(ticket), None)

    def _sweep(self) -> None:
        now = self._clock()
        for key in [k for k, grant in self._grants.items() if grant.expires <= now]:
            del self._grants[key]


class TurnStreamHub:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self.tickets = StreamTickets()
        self._lock = threading.Lock()
        self._subscribers: dict[str, dict[Any, asyncio.AbstractEventLoop | None]] = defaultdict(
            dict
        )
        self._per_subject: dict[UUID, int] = defaultdict(int)
        self._thread: threading.Thread | None = None

    def subscribe(
        self, turn_id: UUID, subject: UUID, loop: asyncio.AbstractEventLoop | None = None
    ) -> Any:
        """A queue.Queue, or an asyncio.Queue fed with call_soon_threadsafe when a loop is given."""
        with self._lock:
            if self._per_subject[subject] >= MAX_STREAMS_PER_SUBJECT:
                raise TooManyStreams
            self._per_subject[subject] += 1
            channel: Any = asyncio.Queue(QUEUE_LIMIT) if loop else queue.Queue(QUEUE_LIMIT)
            self._subscribers[str(turn_id)][channel] = loop
            if self._thread is None:
                self._thread = threading.Thread(target=self._listen, daemon=True)
                self._thread.start()
            return channel

    def unsubscribe(self, turn_id: UUID, subject: UUID, channel: Any) -> None:
        with self._lock:
            self._subscribers[str(turn_id)].pop(channel, None)
            if not self._subscribers[str(turn_id)]:
                del self._subscribers[str(turn_id)]
            self._per_subject[subject] = max(0, self._per_subject[subject] - 1)

    def dispatch(self, payload: str) -> None:
        try:
            event = json.loads(payload)
            turn = event["t"]
        except (ValueError, KeyError, TypeError):
            return
        with self._lock:
            targets = list(self._subscribers.get(turn, {}).items())
        for channel, loop in targets:
            try:
                if loop is None:
                    channel.put_nowait(event)
                else:
                    loop.call_soon_threadsafe(self._offer, channel, event)
            except (queue.Full, RuntimeError):
                pass

    @staticmethod
    def _offer(channel: Any, event: dict[str, object]) -> None:
        try:
            channel.put_nowait(event)
        except asyncio.QueueFull:
            pass

    def _listen(self) -> None:
        import time

        import psycopg

        while True:
            try:
                with psycopg.connect(self._dsn, autocommit=True) as connection:
                    connection.execute(f"LISTEN {PREVIEW_CHANNEL}")
                    for notification in connection.notifies():
                        self.dispatch(notification.payload)
            except Exception:  # noqa: BLE001 -- the preview is best effort; reconnect
                time.sleep(1.0)
