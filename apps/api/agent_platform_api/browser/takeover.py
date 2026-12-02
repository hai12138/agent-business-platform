# ruff: noqa: E501
"""Human takeover of an agent browser: sessions, live frame and the ordered input queue.

The browser context lives in the worker, so the owner's input travels through the database. Every
input is validated against the fixed viewport and a key allowlist; typed text is encrypted with the
site credential key until the worker has typed it, then erased. Only kinds and lengths are kept."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from psycopg.types.json import Jsonb

from . import site_key

VIEWPORT_WIDTH, VIEWPORT_HEIGHT = 1280, 800
KEYS = frozenset(
    {"Enter", "Tab", "Backspace", "Escape", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"}
)
KINDS = ("click", "drag", "wheel", "text", "key")
MAX_TEXT = 500
MAX_DRAG_POINTS = 300
MAX_DRAG_MS = 10000
MAX_WHEEL = 2000
MAX_QUEUE = 200


class TakeoverError(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code, self.status = code, status


def _number(value: Any, low: float, high: float) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not low <= float(value) <= high
    ):
        raise TakeoverError("takeover_input_invalid", 422)
    return float(value)


def _point(value: Any) -> dict[str, float]:
    if not isinstance(value, dict) or set(value) - {"x", "y"} or set(value) != {"x", "y"}:
        raise TakeoverError("takeover_input_invalid", 422)
    return {
        "x": _number(value["x"], 0, VIEWPORT_WIDTH),
        "y": _number(value["y"], 0, VIEWPORT_HEIGHT),
    }


def validate_input(
    kind: str, payload: Any = None, text: str | None = None
) -> dict[str, Any] | None:
    """The canonical payload of one input, or TakeoverError(422). Text returns None (kept apart)."""
    if kind not in KINDS:
        raise TakeoverError("takeover_input_invalid", 422)
    if kind == "text":
        if payload is not None or not isinstance(text, str) or not 1 <= len(text) <= MAX_TEXT:
            raise TakeoverError("takeover_input_invalid", 422)
        return None
    if text is not None or not isinstance(payload, dict):
        raise TakeoverError("takeover_input_invalid", 422)
    if kind == "click":
        if set(payload) != {"x", "y"}:
            raise TakeoverError("takeover_input_invalid", 422)
        return _point(payload)
    if kind == "key":
        if set(payload) != {"key"} or payload["key"] not in KEYS:
            raise TakeoverError("takeover_input_invalid", 422)
        return {"key": payload["key"]}
    if kind == "wheel":
        if set(payload) != {"x", "y", "dx", "dy"}:
            raise TakeoverError("takeover_input_invalid", 422)
        return {
            **_point({"x": payload["x"], "y": payload["y"]}),
            "dx": _number(payload["dx"], -MAX_WHEEL, MAX_WHEEL),
            "dy": _number(payload["dy"], -MAX_WHEEL, MAX_WHEEL),
        }
    points = payload.get("points") if set(payload) == {"points"} else None
    if not isinstance(points, list) or not 2 <= len(points) <= MAX_DRAG_POINTS:
        raise TakeoverError("takeover_input_invalid", 422)
    checked, previous = [], 0.0
    for item in points:
        if not isinstance(item, dict) or set(item) != {"x", "y", "t"}:
            raise TakeoverError("takeover_input_invalid", 422)
        stamp = _number(item["t"], 0, MAX_DRAG_MS)
        if stamp < previous:
            raise TakeoverError("takeover_input_invalid", 422)
        previous = stamp
        checked.append({**_point({"x": item["x"], "y": item["y"]}), "t": stamp})
    return {"points": checked}


_COLUMNS = "id, conversation_id, turn_id, run_id, owner_id, reason, state, end_reason, input_counts, created_at, ended_at, reported_at"
_KEYS = tuple(c.strip() for c in _COLUMNS.split(","))


class Takeovers:
    def __init__(self, dsn: str, key_path: Path | None = None) -> None:
        self._dsn, self._key_path = dsn, key_path

    def create(
        self, *, conversation_id: UUID, turn_id: UUID, run_id: UUID, owner_id: UUID, reason: str
    ) -> UUID:
        """One open takeover per conversation: asking again returns the one already open."""
        text = reason.strip()[:300]
        if not text:
            raise TakeoverError("takeover_reason_required", 422)
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                "SELECT id FROM platform_browser.takeover WHERE conversation_id=%s AND state='open'",
                (conversation_id,),
            ).fetchone()
            if row is not None:
                return row[0]  # type: ignore[no-any-return]
            identity = uuid4()
            c.execute(
                "INSERT INTO platform_browser.takeover (id, conversation_id, turn_id, run_id, owner_id, reason, state) VALUES (%s,%s,%s,%s,%s,%s,'open')",
                (identity, conversation_id, turn_id, run_id, owner_id, text),
            )
        return identity

    def get(self, identity: UUID, owner: UUID | None = None) -> dict[str, Any] | None:
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.takeover WHERE id=%s"
                + (" AND owner_id=%s" if owner else ""),
                (identity, owner) if owner else (identity,),
            ).fetchone()
        return None if row is None else dict(zip(_KEYS, row, strict=True))

    def for_run(self, run_id: UUID) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.takeover WHERE run_id=%s ORDER BY created_at, id",
                (run_id,),
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def recent_ended(self, conversation_id: UUID, minutes: int = 30) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.takeover WHERE conversation_id=%s AND state='ended' AND ended_at > now() - make_interval(mins => %s) ORDER BY ended_at",
                (conversation_id, minutes),
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def open_ones(self) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.takeover WHERE state='open' ORDER BY created_at"
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def unreported(self) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                f"SELECT {_COLUMNS} FROM platform_browser.takeover WHERE state='ended' AND reported_at IS NULL ORDER BY ended_at LIMIT 10"
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def mark_reported(self, identity: UUID) -> None:
        with psycopg.connect(self._dsn) as c:
            c.execute(
                "UPDATE platform_browser.takeover SET reported_at=now() WHERE id=%s", (identity,)
            )

    # -- frame --------------------------------------------------------------------------------------
    def put_frame(
        self,
        identity: UUID,
        image: bytes,
        media_type: str = "image/jpeg",
        width: int = VIEWPORT_WIDTH,
        height: int = VIEWPORT_HEIGHT,
    ) -> None:
        with psycopg.connect(self._dsn) as c:
            c.execute(
                "INSERT INTO platform_browser.takeover_frame (takeover_id, seq, media_type, image, width, height) VALUES (%s,1,%s,%s,%s,%s)"
                " ON CONFLICT (takeover_id) DO UPDATE SET seq = platform_browser.takeover_frame.seq + 1, media_type=EXCLUDED.media_type, image=EXCLUDED.image, width=EXCLUDED.width, height=EXCLUDED.height, captured_at=now()",
                (identity, media_type, image, width, height),
            )

    def frame(self, identity: UUID, owner: UUID) -> dict[str, Any] | None:
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                "SELECT f.seq, f.media_type, f.image, f.width, f.height, f.captured_at FROM platform_browser.takeover_frame f"
                " JOIN platform_browser.takeover t ON t.id = f.takeover_id WHERE f.takeover_id=%s AND t.owner_id=%s",
                (identity, owner),
            ).fetchone()
        if row is None:
            return None
        return {
            "seq": row[0],
            "media_type": row[1],
            "image": bytes(row[2]),
            "width": row[3],
            "height": row[4],
            "captured_at": row[5],
        }

    # -- the owner's input (API) ---------------------------------------------------------------------
    def submit(
        self, identity: UUID, owner: UUID, kind: str, payload: Any = None, text: str | None = None
    ) -> int:
        checked = validate_input(kind, payload, text)
        key = None
        if kind == "text":
            if self._key_path is None:
                raise TakeoverError("site_credential_key_unavailable", 503)
            try:
                key = site_key.read(self._key_path)
            except site_key.SiteKeyError:
                raise TakeoverError("site_credential_key_unavailable", 503) from None
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                "SELECT state FROM platform_browser.takeover WHERE id=%s AND owner_id=%s FOR UPDATE",
                (identity, owner),
            ).fetchone()
            if row is None:
                raise TakeoverError("takeover_not_found", 404)
            if row[0] != "open":
                raise TakeoverError("takeover_ended")
            waiting = c.execute(
                "SELECT count(*) FROM platform_browser.takeover_input WHERE takeover_id=%s AND consumed_at IS NULL",
                (identity,),
            ).fetchone()
            if waiting and waiting[0] >= MAX_QUEUE:
                raise TakeoverError("takeover_queue_full", 429)
            if kind == "text" and key is not None and text is not None:
                nonce = os.urandom(12)
                # the row id is not known before the insert: bind the takeover id instead
                sealed = AESGCM(key.key).encrypt(
                    nonce, text.encode(), _aad_for(identity, owner, key.id)
                )
                new = c.execute(
                    "INSERT INTO platform_browser.takeover_input (takeover_id, kind, key_id, text_nonce, text_ciphertext, text_length) VALUES (%s,'text',%s,%s,%s,%s) RETURNING id",
                    (identity, key.id, nonce, sealed, len(text)),
                ).fetchone()
            else:
                new = c.execute(
                    "INSERT INTO platform_browser.takeover_input (takeover_id, kind, payload) VALUES (%s,%s,%s) RETURNING id",
                    (identity, kind, Jsonb(checked)),
                ).fetchone()
        assert new is not None
        return int(new[0])

    def end(self, identity: UUID, owner: UUID | None, reason: str = "user") -> bool:
        with psycopg.connect(self._dsn) as c:
            done = c.execute(
                "UPDATE platform_browser.takeover SET state='ended', end_reason=%s, ended_at=now() WHERE id=%s AND state='open'"
                + (" AND owner_id=%s" if owner else ""),
                (reason, identity, owner) if owner else (reason, identity),
            ).rowcount
            c.execute(
                "UPDATE platform_browser.takeover_input SET consumed_at=now(), text_nonce=NULL, text_ciphertext=NULL WHERE takeover_id=%s AND consumed_at IS NULL",
                (identity,),
            )
        return bool(done)

    def end_conversation(self, conversation_id: UUID, reason: str = "context_reclaimed") -> int:
        """The browser context is gone: an open takeover has nothing left to control."""
        with psycopg.connect(self._dsn) as c:
            ids = [
                r[0]
                for r in c.execute(
                    "SELECT id FROM platform_browser.takeover WHERE conversation_id=%s AND state='open'",
                    (conversation_id,),
                ).fetchall()
            ]
        return sum(1 for identity in ids if self.end(identity, None, reason))

    # -- the worker ----------------------------------------------------------------------------------
    def take_inputs(self, identity: UUID, owner: UUID, limit: int = 20) -> list[tuple[str, Any]]:
        """Oldest unconsumed inputs in order; text is decrypted once and erased from its row."""
        taken: list[tuple[str, Any]] = []
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                "SELECT id, kind, payload, key_id, text_nonce, text_ciphertext FROM platform_browser.takeover_input WHERE takeover_id=%s AND consumed_at IS NULL ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED",
                (identity, limit),
            ).fetchall()
            counts: dict[str, int] = {}
            for row_id, kind, payload, key_id, nonce, sealed in rows:
                value: Any = payload
                if kind == "text":
                    value = None
                    try:
                        key = site_key.read(self._key_path) if self._key_path else None
                        if key is not None and key.id == key_id and nonce is not None:
                            value = (
                                AESGCM(key.key)
                                .decrypt(
                                    bytes(nonce), bytes(sealed), _aad_for(identity, owner, key.id)
                                )
                                .decode()
                            )
                    except Exception:  # noqa: BLE001 - unreadable text is dropped, never guessed
                        value = None
                c.execute(
                    "UPDATE platform_browser.takeover_input SET consumed_at=now(), text_nonce=NULL, text_ciphertext=NULL WHERE id=%s",
                    (row_id,),
                )
                counts[kind] = counts.get(kind, 0) + (
                    len(value) if kind == "text" and isinstance(value, str) else 1
                )
                if value is not None:
                    taken.append((kind, value))
            if counts:
                current = c.execute(
                    "SELECT input_counts FROM platform_browser.takeover WHERE id=%s FOR UPDATE",
                    (identity,),
                ).fetchone()
                merged = dict(current[0]) if current else {}
                for kind, amount in counts.items():
                    merged[kind] = int(merged.get(kind, 0)) + amount
                c.execute(
                    "UPDATE platform_browser.takeover SET input_counts=%s WHERE id=%s",
                    (Jsonb(merged), identity),
                )
        return taken


def _aad_for(identity: UUID, owner: UUID, key_id: UUID) -> bytes:
    return json.dumps(
        {
            "format": "takeover-text-aes256gcm/1",
            "takeover": str(identity),
            "owner": str(owner),
            "key": str(key_id),
        },
        sort_keys=True,
    ).encode()
