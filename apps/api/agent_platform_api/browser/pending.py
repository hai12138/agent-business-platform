# ruff: noqa: E501
"""Pending browser actions (platform_browser.pending_action): confirm / cancel / secure input.

The API only records the user's decision; the worker that owns the browser context verifies the
page fingerprint and performs the action. Typed input is held AES-256-GCM encrypted (the site
credential key) until the worker has typed it, then erased; it never reaches a model or a log."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from psycopg.types.json import Jsonb

from . import site_key

OPEN_STATES = ("pending", "confirmed", "answered")
MAX_INPUT = 500


class PendingError(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code, self.status = code, status


def fingerprint_digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def _aad(identity: UUID, owner: UUID, key_id: UUID) -> bytes:
    return json.dumps(
        {
            "format": "browser-input-aes256gcm/1",
            "id": str(identity),
            "owner": str(owner),
            "key": str(key_id),
        },
        sort_keys=True,
    ).encode()


_VIEW = "id, conversation_id, turn_id, run_id, owner_id, kind, action, target, prompt, page_url, form_fields, fingerprint, spec, screenshot_id, outcome_screenshot_id, state, reason, input_length, created_at, decided_at, finished_at, grant_id"
_KEYS = tuple(c.strip() for c in _VIEW.split(","))


class PendingActions:
    def __init__(self, dsn: str, key_path: Path | None = None) -> None:
        self._dsn, self._key_path = dsn, key_path

    # -- creation (worker, inside the turn) -----------------------------------------------------
    def create(
        self,
        *,
        conversation_id: UUID,
        turn_id: UUID,
        run_id: UUID,
        owner_id: UUID,
        kind: str,
        action: str,
        target: str,
        prompt: str | None,
        page_url: str | None,
        form_fields: list[dict[str, Any]],
        fingerprint: dict[str, Any],
        spec: dict[str, Any],
        screenshot: bytes | None,
    ) -> UUID:
        identity, shot = uuid4(), None
        with psycopg.connect(self._dsn) as c:
            if screenshot:
                shot = uuid4()
                c.execute(
                    "INSERT INTO platform_browser.screenshot (id, conversation_id, owner_id, png, byte_length, sha256) VALUES (%s,%s,%s,%s,%s,%s)",
                    (
                        shot,
                        conversation_id,
                        owner_id,
                        screenshot,
                        len(screenshot),
                        hashlib.sha256(screenshot).hexdigest(),
                    ),
                )
            c.execute(
                "INSERT INTO platform_browser.pending_action (id, conversation_id, turn_id, run_id, owner_id, kind, action, target, prompt, page_url, form_fields, fingerprint, spec, screenshot_id, state)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'pending')",
                (
                    identity,
                    conversation_id,
                    turn_id,
                    run_id,
                    owner_id,
                    kind,
                    action[:500],
                    target[:500],
                    prompt and prompt[:500],
                    page_url and page_url[:4000],
                    Jsonb(form_fields),
                    Jsonb(fingerprint),
                    Jsonb(spec),
                    shot,
                ),
            )
        return identity

    def record_authorized(
        self,
        *,
        conversation_id: UUID,
        turn_id: UUID,
        run_id: UUID,
        owner_id: UUID,
        grant_id: UUID,
        action: str,
        target: str,
        page_url: str | None,
        form_fields: list[dict[str, Any]],
        fingerprint: dict[str, Any],
        spec: dict[str, Any],
        screenshot: bytes | None,
        state: str,
        reason: str | None = None,
        outcome: bytes | None = None,
    ) -> UUID:
        """An action that ran (or failed) inside a confirmed task plan, with its before/after pictures."""
        identity = uuid4()
        with psycopg.connect(self._dsn) as c:
            shots: list[UUID | None] = []
            for png in (screenshot, outcome):
                if not png:
                    shots.append(None)
                    continue
                shot = uuid4()
                c.execute(
                    "INSERT INTO platform_browser.screenshot (id, conversation_id, owner_id, png, byte_length, sha256) VALUES (%s,%s,%s,%s,%s,%s)",
                    (
                        shot,
                        conversation_id,
                        owner_id,
                        png,
                        len(png),
                        hashlib.sha256(png).hexdigest(),
                    ),
                )
                shots.append(shot)
            c.execute(
                "INSERT INTO platform_browser.pending_action (id, conversation_id, turn_id, run_id, owner_id, kind, action, target, page_url, form_fields, fingerprint, spec, screenshot_id, outcome_screenshot_id, state, reason, grant_id, decided_at, finished_at)"
                " VALUES (%s,%s,%s,%s,%s,'act',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now(),now())",
                (
                    identity,
                    conversation_id,
                    turn_id,
                    run_id,
                    owner_id,
                    action[:500],
                    target[:500],
                    page_url and page_url[:4000],
                    Jsonb(form_fields),
                    Jsonb(fingerprint),
                    Jsonb(spec),
                    shots[0],
                    shots[1],
                    state,
                    reason and reason[:120],
                    grant_id,
                ),
            )
        return identity

    # -- reads -----------------------------------------------------------------------------------
    def get(self, identity: UUID, owner: UUID | None = None) -> dict[str, Any] | None:
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                f"SELECT {_VIEW} FROM platform_browser.pending_action WHERE id=%s"
                + (" AND owner_id=%s" if owner else ""),
                (identity, owner) if owner else (identity,),
            ).fetchone()
        return None if row is None else dict(zip(_KEYS, row, strict=True))

    def for_run(self, run_id: UUID) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                f"SELECT {_VIEW} FROM platform_browser.pending_action WHERE run_id=%s ORDER BY created_at, id",
                (run_id,),
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def recent_finished(self, conversation_id: UUID, minutes: int = 30) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                f"SELECT {_VIEW} FROM platform_browser.pending_action WHERE conversation_id=%s AND finished_at > now() - make_interval(mins => %s) ORDER BY finished_at",
                (conversation_id, minutes),
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def screenshot(self, identity: UUID, owner: UUID, outcome: bool = False) -> bytes | None:
        column = "outcome_screenshot_id" if outcome else "screenshot_id"
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                f"SELECT s.png FROM platform_browser.pending_action p JOIN platform_browser.screenshot s ON s.id = p.{column} WHERE p.id=%s AND p.owner_id=%s",
                (identity, owner),
            ).fetchone()
        return None if row is None else bytes(row[0])

    # -- the user's decision (API) ---------------------------------------------------------------
    def _decide(
        self,
        identity: UUID,
        owner: UUID,
        kind: str,
        state: str,
        extra: str = "",
        params: tuple[Any, ...] = (),
    ) -> None:
        with psycopg.connect(self._dsn) as c:
            done = c.execute(
                f"UPDATE platform_browser.pending_action SET state=%s, decided_at=now(){extra} WHERE id=%s AND owner_id=%s AND kind=%s AND state='pending'",
                (state, *params, identity, owner, kind),
            ).rowcount
        if not done:
            current = self.get(identity, owner)
            if current is None:
                raise PendingError("pending_action_not_found", 404)
            raise PendingError("pending_action_not_open")

    def confirm(self, identity: UUID, owner: UUID) -> None:
        self._decide(identity, owner, "act", "confirmed")

    def cancel(self, identity: UUID, owner: UUID) -> None:
        with psycopg.connect(self._dsn) as c:
            done = c.execute(
                "UPDATE platform_browser.pending_action SET state='cancelled', decided_at=now(), finished_at=now() WHERE id=%s AND owner_id=%s AND state='pending'",
                (identity, owner),
            ).rowcount
        if not done:
            if self.get(identity, owner) is None:
                raise PendingError("pending_action_not_found", 404)
            raise PendingError("pending_action_not_open")

    def answer(self, identity: UUID, owner: UUID, text: str) -> None:
        if not 1 <= len(text) <= MAX_INPUT:
            raise PendingError("input_invalid", 422)
        if self._key_path is None:
            raise PendingError("site_credential_key_unavailable", 503)
        try:
            key = site_key.read(self._key_path)
        except site_key.SiteKeyError:
            raise PendingError("site_credential_key_unavailable", 503) from None
        nonce = os.urandom(12)
        sealed = AESGCM(key.key).encrypt(nonce, text.encode(), _aad(identity, owner, key.id))
        self._decide(
            identity,
            owner,
            "ask_user",
            "answered",
            ", key_id=%s, input_nonce=%s, input_ciphertext=%s, input_length=%s",
            (key.id, nonce, sealed, len(text)),
        )

    # -- the worker -------------------------------------------------------------------------------
    def ready(self, limit: int = 5) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                f"SELECT {_VIEW} FROM platform_browser.pending_action WHERE state IN ('confirmed','answered') ORDER BY decided_at LIMIT %s",
                (limit,),
            ).fetchall()
        return [dict(zip(_KEYS, r, strict=True)) for r in rows]

    def take_input(self, identity: UUID, owner: UUID) -> str | None:
        """Decrypt the held input once and erase it from the row (the worker types it next)."""
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                "SELECT key_id, input_nonce, input_ciphertext FROM platform_browser.pending_action WHERE id=%s AND owner_id=%s AND state='answered' AND input_ciphertext IS NOT NULL FOR UPDATE",
                (identity, owner),
            ).fetchone()
            if row is None:
                return None
            c.execute(
                "UPDATE platform_browser.pending_action SET input_nonce=NULL, input_ciphertext=NULL WHERE id=%s",
                (identity,),
            )
        try:
            key = site_key.read(self._key_path) if self._key_path else None
            if key is None or key.id != row[0]:
                return None
            return (
                AESGCM(key.key)
                .decrypt(bytes(row[1]), bytes(row[2]), _aad(identity, owner, key.id))
                .decode()
            )
        except Exception:
            return None

    def finish(
        self,
        identity: UUID,
        state: str,
        reason: str | None = None,
        outcome: bytes | None = None,
        conversation_id: UUID | None = None,
        owner_id: UUID | None = None,
    ) -> None:
        shot = None
        with psycopg.connect(self._dsn) as c:
            if outcome and conversation_id and owner_id:
                shot = uuid4()
                c.execute(
                    "INSERT INTO platform_browser.screenshot (id, conversation_id, owner_id, png, byte_length, sha256) VALUES (%s,%s,%s,%s,%s,%s)",
                    (
                        shot,
                        conversation_id,
                        owner_id,
                        outcome,
                        len(outcome),
                        hashlib.sha256(outcome).hexdigest(),
                    ),
                )
            c.execute(
                "UPDATE platform_browser.pending_action SET state=%s, reason=%s, outcome_screenshot_id=%s, finished_at=now(), input_nonce=NULL, input_ciphertext=NULL WHERE id=%s",
                (state, reason and reason[:120], shot, identity),
            )

    def invalidate_conversation(
        self, conversation_id: UUID, reason: str = "context_reclaimed"
    ) -> int:
        """The browser context is gone: nothing open may run against a page that no longer exists."""
        with psycopg.connect(self._dsn) as c:
            return c.execute(
                "UPDATE platform_browser.pending_action SET state='invalidated', reason=%s, finished_at=now(), input_nonce=NULL, input_ciphertext=NULL WHERE conversation_id=%s AND state IN ('pending','confirmed','answered')",
                (reason, conversation_id),
            ).rowcount
