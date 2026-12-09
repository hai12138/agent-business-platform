"""Best-effort streaming preview of a provider step: never part of the provider exchange."""

import json
import time
from collections.abc import Callable
from contextvars import ContextVar
from typing import Literal
from uuid import UUID

PREVIEW_CHANNEL = "agent_turn_stream"
MAX_PAYLOAD_BYTES = 7000
FLUSH_SECONDS = 0.06
FLUSH_CHARS = 1500
CURRENT_TURN: ContextVar[UUID | None] = ContextVar("agent_turn_stream_turn", default=None)
# True while the running turn belongs to a candidate_test conversation (agent test, multi-turn
# test, routing evaluation): the platform then asks the model for temperature 0.
TEST_CONVERSATION: ContextVar[bool] = ContextVar("agent_turn_test_conversation", default=False)

Kind = Literal["text", "thinking", "step_end", "turn_end"]
Publish = Callable[[str], None]


class SseDeltaParser:
    """Incremental SSE reader: complete lines only, so split events and split UTF-8 are safe."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, chunk: bytes) -> tuple[str, bool]:
        """Return (content text, saw_reasoning) from the lines completed by this chunk."""
        self._buffer.extend(chunk)
        text, thinking = [], False
        while (newline := self._buffer.find(b"\n")) >= 0:
            line = bytes(self._buffer[:newline]).rstrip(b"\r")
            del self._buffer[: newline + 1]
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if not data or data == b"[DONE]":
                continue
            try:
                delta = json.loads(data.decode("utf-8"))["choices"][0]["delta"]
            except (ValueError, KeyError, IndexError, TypeError):
                continue
            if not isinstance(delta, dict):
                continue
            content = delta.get("content")
            if isinstance(content, str) and content:
                text.append(content)
            if delta.get("reasoning_content"):
                thinking = True
        return "".join(text), thinking


class StepStream:
    """Coalesces deltas (150 ms / 1500 chars) and publishes them; any failure disables the tap."""

    def __init__(
        self,
        turn_id: UUID,
        step_index: int,
        publish: Publish,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.turn_id, self.step_index, self._publish, self._clock = (
            turn_id,
            step_index,
            publish,
            clock,
        )
        self._parser, self._pending, self._thinking = SseDeltaParser(), "", False
        self._last, self._seq, self.disabled = clock(), 0, False

    def __call__(self, chunk: bytes) -> None:
        if self.disabled:
            return
        try:
            text, thinking = self._parser.feed(chunk)
            self._pending += text
            self._thinking = self._thinking or thinking
            now = self._clock()
            if len(self._pending) >= FLUSH_CHARS or (
                now - self._last >= FLUSH_SECONDS and (self._pending or self._thinking)
            ):
                self.flush()
        except Exception:  # noqa: BLE001 -- the preview must never affect the exchange
            self.disabled = True

    def flush(self) -> None:
        if self.disabled:
            return
        try:
            if self._pending:
                pending, self._pending = self._pending, ""
                for start in range(0, len(pending), 1500):
                    self._send("text", pending[start : start + 1500])
                self._thinking = False
            elif self._thinking:
                self._thinking = False
                self._send("thinking", "")
            self._last = self._clock()
        except Exception:  # noqa: BLE001
            self.disabled = True

    def end(self) -> None:
        self.flush()
        if not self.disabled:
            try:
                self._send("step_end", "")
            except Exception:  # noqa: BLE001
                self.disabled = True

    def _send(self, kind: Kind, delta: str) -> None:
        self._seq += 1
        self._publish(event_payload(self.turn_id, self.step_index, self._seq, kind, delta))


def event_payload(turn_id: UUID, step_index: int, seq: int, kind: Kind, delta: str) -> str:
    """Compact JSON no larger than the NOTIFY limit; an oversize delta is cut at a character."""
    while True:
        payload = json.dumps(
            {"t": str(turn_id), "s": step_index, "q": seq, "k": kind, "d": delta},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if len(payload.encode("utf-8")) <= MAX_PAYLOAD_BYTES:
            return payload
        delta = delta[: len(delta) // 2]


class StreamPublisher:
    """One dedicated autocommit connection per worker thread; failures drop the event."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._local = __import__("threading").local()

    def __call__(self, payload: str) -> None:
        import psycopg

        connection = getattr(self._local, "connection", None)
        try:
            if connection is None or connection.closed:
                connection = psycopg.connect(self._dsn, autocommit=True)
                self._local.connection = connection
            connection.execute("SELECT pg_notify(%s, %s)", (PREVIEW_CHANNEL, payload))
        except Exception:  # noqa: BLE001
            self._local.connection = None

    def step_stream(self, step_index: int) -> StepStream | None:
        turn = CURRENT_TURN.get()
        return None if turn is None else StepStream(turn, step_index, self)

    def turn_end(self, turn_id: UUID) -> None:
        self(event_payload(turn_id, 0, 0, "turn_end", ""))
