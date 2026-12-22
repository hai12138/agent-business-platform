# ruff: noqa: E501
"""Encrypted persistence of the ClawBot channel (schema platform_channel_wechat).

Bot tokens, QR codes and context tokens are AES-256-GCM ciphertexts whose associated data binds
the purpose, the row id, the owner and the key id (same key file and scheme as the personal site
accounts: `.local/browser/site-credentials.key`, read through `browser.site_key`)."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

import psycopg
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from psycopg.rows import dict_row

from agent_platform_api.browser import site_key

from .client import Credentials
from .domain import Binding, ChannelError


def _aad(purpose: str, identity: UUID, owner: UUID, key_id: UUID) -> bytes:
    return json.dumps(
        {
            "format": "wechat-clawbot-aes256gcm/1",
            "purpose": purpose,
            "id": str(identity),
            "owner": str(owner),
            "key": str(key_id),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


class ClawbotStore:
    def __init__(self, dsn: str, key_path: Path) -> None:
        self._dsn, self._key_path = dsn, key_path

    # -- encryption -----------------------------------------------------------------------------
    def _key(self) -> site_key.SiteKey:
        try:
            return site_key.read(self._key_path)
        except site_key.SiteKeyError:
            raise ChannelError("clawbot_key_unavailable", 503) from None

    def seal(
        self, purpose: str, identity: UUID, owner: UUID, text: str
    ) -> tuple[bytes, bytes, UUID]:
        key = self._key()
        nonce = os.urandom(12)
        cipher = AESGCM(key.key).encrypt(
            nonce, text.encode(), _aad(purpose, identity, owner, key.id)
        )
        return cipher, nonce, key.id

    def unseal(
        self, purpose: str, identity: UUID, owner: UUID, cipher: bytes, nonce: bytes, key_id: UUID
    ) -> str:
        key = self._key()
        if key.id != key_id:
            raise ChannelError("clawbot_key_unavailable", 503)
        try:
            return (
                AESGCM(key.key)
                .decrypt(bytes(nonce), bytes(cipher), _aad(purpose, identity, owner, key_id))
                .decode()
            )
        except InvalidTag:
            raise ChannelError("clawbot_credential_unreadable", 503) from None

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._dsn, row_factory=dict_row)

    # -- login attempts -------------------------------------------------------------------------
    def create_attempt(
        self,
        user: UUID,
        qrcode: str,
        host: str,
        expires_at: datetime,
        enrollment_link_id: UUID | None = None,
    ) -> UUID:
        identity = uuid4()
        cipher, nonce, key_id = self.seal("login-qrcode", identity, user, qrcode)
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.login_attempts SET state = 'superseded' "
                "WHERE platform_user_id = %s AND state = 'open'",
                (user,),
            )
            c.execute(
                "INSERT INTO platform_channel_wechat.login_attempts (id, platform_user_id, qrcode_ciphertext, "
                "qrcode_nonce, qrcode_key_id, host, state, expires_at, enrollment_link_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,'open',%s,%s)",
                (identity, user, cipher, nonce, key_id, host, expires_at, enrollment_link_id),
            )
        return identity

    def attempt(self, attempt_id: UUID, user: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM platform_channel_wechat.login_attempts WHERE id = %s AND platform_user_id = %s",
                (attempt_id, user),
            ).fetchone()
        if row is None:
            return None
        row["qrcode"] = self.unseal(
            "login-qrcode",
            row["id"],
            user,
            row["qrcode_ciphertext"],
            row["qrcode_nonce"],
            row["qrcode_key_id"],
        )
        for name in ("qrcode_ciphertext", "qrcode_nonce", "qrcode_key_id"):
            del row[name]
        return row

    def update_attempt(self, attempt_id: UUID, user: UUID, **fields: Any) -> None:
        columns = {
            "host",
            "state",
            "refreshes",
            "needs_verify_code",
            "error_code",
            "binding_id",
            "expires_at",
        }
        assignments, values = [], []
        for name, value in fields.items():
            if name == "qrcode":
                cipher, nonce, key_id = self.seal("login-qrcode", attempt_id, user, value)
                assignments += ["qrcode_ciphertext = %s", "qrcode_nonce = %s", "qrcode_key_id = %s"]
                values += [cipher, nonce, key_id]
            elif name in columns:
                assignments.append(f"{name} = %s")
                values.append(value)
            else:
                raise ValueError(name)
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.login_attempts SET "
                + ", ".join(assignments)
                + " WHERE id = %s",
                (*values, attempt_id),
            )

    # -- bindings -------------------------------------------------------------------------------
    @staticmethod
    def _binding(row: dict[str, Any]) -> Binding:
        return Binding(
            row["id"], row["platform_user_id"], row["ilink_bot_id"], row["ilink_user_id"],
            row["base_url"], row["current_agent_id"], row["state"], row["created_at"],
        )  # fmt: skip

    def create_binding(
        self, user: UUID, bot_id: str, ilink_user_id: str, base_url: str, token: str
    ) -> tuple[Binding, list[tuple[Binding, Credentials]]]:
        """Insert the new active binding; any previous active binding of the user is unbound and
        returned with its credentials so the caller can notify the platform to stop it."""
        identity = uuid4()
        cipher, nonce, key_id = self.seal("bot-token", identity, user, token)
        replaced: list[tuple[Binding, Credentials]] = []
        with self._connect() as c:
            for old in c.execute(
                "SELECT * FROM platform_channel_wechat.bindings WHERE state = 'active' "
                "AND (platform_user_id = %s OR ilink_bot_id = %s) FOR UPDATE",
                (user, bot_id),
            ).fetchall():
                replaced.append((self._binding(old), self._credentials(old)))
                c.execute(
                    "UPDATE platform_channel_wechat.bindings SET state = 'unbound', unbound_at = now() WHERE id = %s",
                    (old["id"],),
                )
                c.execute(
                    "UPDATE platform_channel_wechat.poll_state SET context_ciphertext = NULL, context_nonce = NULL, "
                    "context_key_id = NULL, context_from_user_id = NULL, context_at = NULL WHERE binding_id = %s",
                    (old["id"],),
                )
            row = c.execute(
                "INSERT INTO platform_channel_wechat.bindings (id, platform_user_id, ilink_bot_id, ilink_user_id, "
                "base_url, token_ciphertext, token_nonce, token_key_id, state) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'active') RETURNING *",
                (identity, user, bot_id, ilink_user_id, base_url, cipher, nonce, key_id),
            ).fetchone()
            c.execute(
                "INSERT INTO platform_channel_wechat.poll_state (binding_id) VALUES (%s)",
                (identity,),
            )
        assert row is not None
        return self._binding(row), replaced

    def _credentials(self, row: dict[str, Any]) -> Credentials:
        token = self.unseal(
            "bot-token",
            row["id"],
            row["platform_user_id"],
            row["token_ciphertext"],
            row["token_nonce"],
            row["token_key_id"],
        )
        return Credentials(token, row["base_url"])

    def binding_of(self, user: UUID) -> Binding | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM platform_channel_wechat.bindings WHERE platform_user_id = %s AND state = 'active'",
                (user,),
            ).fetchone()
        return None if row is None else self._binding(row)

    def binding(self, binding_id: UUID) -> Binding | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM platform_channel_wechat.bindings WHERE id = %s", (binding_id,)
            ).fetchone()
        return None if row is None else self._binding(row)

    def credentials(self, binding_id: UUID) -> Credentials:
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM platform_channel_wechat.bindings WHERE id = %s", (binding_id,)
            ).fetchone()
        if row is None or row["state"] != "active":
            raise ChannelError("clawbot_binding_inactive", 409)
        return self._credentials(row)

    def active_ids(self) -> list[UUID]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT id FROM platform_channel_wechat.bindings WHERE state = 'active' ORDER BY created_at"
            ).fetchall()
        return [r["id"] for r in rows]

    def active_for_wechat_user(self, ilink_user_id: str, exclude_binding_id: UUID) -> list[UUID]:
        """Active bindings of the same WeChat user that belong to a different platform user."""
        with self._connect() as c:
            rows = c.execute(
                "SELECT b.id FROM platform_channel_wechat.bindings b WHERE b.state = 'active' "
                "AND b.ilink_user_id = %s AND b.id <> %s AND b.platform_user_id <> ("
                "SELECT platform_user_id FROM platform_channel_wechat.bindings WHERE id = %s) "
                "ORDER BY b.created_at",
                (ilink_user_id, exclude_binding_id, exclude_binding_id),
            ).fetchall()
        return [r["id"] for r in rows]

    def superseded_ids(self) -> list[UUID]:
        """Active bindings whose WeChat user has a newer active binding of another platform user."""
        with self._connect() as c:
            rows = c.execute(
                "SELECT o.id FROM platform_channel_wechat.bindings o WHERE o.state = 'active' "
                "AND EXISTS (SELECT 1 FROM platform_channel_wechat.bindings n WHERE n.state = 'active' "
                "AND n.ilink_user_id = o.ilink_user_id AND n.platform_user_id <> o.platform_user_id "
                "AND n.created_at > o.created_at) ORDER BY o.created_at"
            ).fetchall()
        return [r["id"] for r in rows]

    def rebound_notice(self, user: UUID) -> datetime | None:
        """When the user's most recent binding was retired by a rebinding, if they have no active one."""
        with self._connect() as c:
            row = c.execute(
                "SELECT state, unbound_reason, unbound_at FROM platform_channel_wechat.bindings "
                "WHERE platform_user_id = %s ORDER BY created_at DESC LIMIT 1",
                (user,),
            ).fetchone()
        if row is None or row["state"] != "unbound" or row["unbound_reason"] != "rebound":
            return None
        return row["unbound_at"]  # type: ignore[no-any-return]

    def unbind(self, binding_id: UUID, reason: Literal["user", "rebound"] = "user") -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.bindings SET state = 'unbound', unbound_at = now(), "
                "unbound_reason = %s WHERE id = %s AND state = 'active'",
                (reason, binding_id),
            )
            c.execute(
                "UPDATE platform_channel_wechat.poll_state SET context_ciphertext = NULL, context_nonce = NULL, "
                "context_key_id = NULL, context_from_user_id = NULL, context_at = NULL, updated_at = now() "
                "WHERE binding_id = %s",
                (binding_id,),
            )

    def set_agent(self, binding_id: UUID, agent_id: UUID | None) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.bindings SET current_agent_id = %s WHERE id = %s",
                (agent_id, binding_id),
            )

    # -- receive state --------------------------------------------------------------------------
    def state(self, binding_id: UUID) -> dict[str, Any]:
        with self._connect() as c:
            row = c.execute(
                "SELECT cursor, context_from_user_id, context_at, paused_until, last_error_code, "
                "(context_ciphertext IS NOT NULL) AS has_context FROM platform_channel_wechat.poll_state WHERE binding_id = %s",
                (binding_id,),
            ).fetchone()
        return row or {"cursor": "", "context_from_user_id": None, "context_at": None, "paused_until": None,
                       "last_error_code": None, "has_context": False}  # fmt: skip

    def context(self, binding_id: UUID, owner: UUID) -> tuple[str, str] | None:
        """(context token, the user it belongs to) or None."""
        with self._connect() as c:
            row = c.execute(
                "SELECT context_ciphertext, context_nonce, context_key_id, context_from_user_id "
                "FROM platform_channel_wechat.poll_state WHERE binding_id = %s",
                (binding_id,),
            ).fetchone()
        if row is None or row["context_ciphertext"] is None:
            return None
        token = self.unseal(
            "context-token",
            binding_id,
            owner,
            row["context_ciphertext"],
            row["context_nonce"],
            row["context_key_id"],
        )
        return token, str(row["context_from_user_id"])

    def save_poll(
        self,
        binding_id: UUID,
        owner: UUID,
        *,
        cursor: str | None = None,
        context: tuple[str, str] | None = None,
        paused_until: datetime | None = None,
        clear_pause: bool = False,
        error_code: str | None = None,
        clear_error: bool = False,
    ) -> None:
        sets: list[str] = ["updated_at = now()"]
        values: list[Any] = []
        if cursor is not None:
            sets.append("cursor = %s")
            values.append(cursor)
        if context is not None:
            cipher, nonce, key_id = self.seal("context-token", binding_id, owner, context[0])
            sets += ["context_ciphertext = %s", "context_nonce = %s", "context_key_id = %s",
                     "context_from_user_id = %s", "context_at = now()"]  # fmt: skip
            values += [cipher, nonce, key_id, context[1]]
        if paused_until is not None:
            sets.append("paused_until = %s")
            values.append(paused_until)
        if clear_pause:
            sets.append("paused_until = NULL")
        if error_code is not None:
            sets.append("last_error_code = %s")
            values.append(error_code)
        if clear_error:
            sets.append("last_error_code = NULL")
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.poll_state SET "
                + ", ".join(sets)
                + " WHERE binding_id = %s",
                (*values, binding_id),
            )

    # -- messages -------------------------------------------------------------------------------
    def add_inbound(
        self, binding_id: UUID, external_id: str, kind: str, text: str, status: str
    ) -> UUID | None:
        """The new message id, or None when this external id was already stored."""
        identity = uuid4()
        with self._connect() as c:
            row = c.execute(
                "INSERT INTO platform_channel_wechat.messages (id, binding_id, direction, external_message_id, "
                "kind, text, status) VALUES (%s,%s,'in',%s,%s,%s,%s) "
                "ON CONFLICT (binding_id, external_message_id) WHERE direction = 'in' DO NOTHING RETURNING id",
                (identity, binding_id, external_id, kind, text, status),
            ).fetchone()
        return None if row is None else identity

    def add_outbound(
        self,
        binding_id: UUID,
        client_id: str,
        kind: str,
        text: str,
        status: str,
        error_code: str | None,
        tokenless: bool,
        purpose: str | None = None,
    ) -> None:
        with self._connect() as c:
            c.execute(
                "INSERT INTO platform_channel_wechat.messages (id, binding_id, direction, client_id, kind, text, "
                "status, error_code, sent_tokenless, purpose) VALUES (%s,%s,'out',%s,%s,%s,%s,%s,%s,%s)",
                (
                    uuid4(),
                    binding_id,
                    client_id,
                    kind,
                    text,
                    status,
                    error_code,
                    tokenless,
                    purpose,
                ),
            )

    def outbound_tokenless(self, client_id: str) -> bool:
        with self._connect() as c:
            row = c.execute(
                "SELECT sent_tokenless FROM platform_channel_wechat.messages WHERE client_id = %s",
                (client_id,),
            ).fetchone()
        return bool(row and row["sent_tokenless"])

    def last_inbound_at(self, binding_id: UUID) -> datetime | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT max(created_at) AS at FROM platform_channel_wechat.messages "
                "WHERE binding_id = %s AND direction = 'in' AND status = 'received'",
                (binding_id,),
            ).fetchone()
        return None if row is None else row["at"]

    def messages(self, binding_id: UUID) -> list[dict[str, Any]]:
        with self._connect() as c:
            return c.execute(
                "SELECT direction, external_message_id, client_id, kind, text, status, error_code, sent_tokenless "
                "FROM platform_channel_wechat.messages WHERE binding_id = %s ORDER BY created_at, id",
                (binding_id,),
            ).fetchall()

    # -- conversation bridge --------------------------------------------------------------------
    def bridge(self, binding_id: UUID, agent_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                "SELECT conversation_id, key, pending_offer_id FROM platform_channel_wechat.conversations "
                "WHERE binding_id = %s AND agent_id = %s",
                (binding_id, agent_id),
            ).fetchone()

    def save_bridge(
        self, binding_id: UUID, agent_id: UUID, conversation_id: UUID, key: str
    ) -> None:
        with self._connect() as c:
            c.execute(
                "INSERT INTO platform_channel_wechat.conversations (binding_id, agent_id, conversation_id, key) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT (binding_id, agent_id) DO UPDATE SET "
                "conversation_id = EXCLUDED.conversation_id, key = EXCLUDED.key, pending_offer_id = NULL, updated_at = now()",
                (binding_id, agent_id, conversation_id, key),
            )

    def set_pending_offer(self, binding_id: UUID, agent_id: UUID, offer_id: UUID | None) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.conversations SET pending_offer_id = %s, updated_at = now() "
                "WHERE binding_id = %s AND agent_id = %s",
                (offer_id, binding_id, agent_id),
            )

    def pending_schedule(self, binding_id: UUID, agent_id: UUID) -> UUID | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT pending_schedule_id FROM platform_channel_wechat.conversations "
                "WHERE binding_id = %s AND agent_id = %s",
                (binding_id, agent_id),
            ).fetchone()
        return None if row is None else row["pending_schedule_id"]

    def set_pending_schedule(self, binding_id: UUID, agent_id: UUID, task_id: UUID | None) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.conversations SET pending_schedule_id = %s, updated_at = now() "
                "WHERE binding_id = %s AND agent_id = %s",
                (task_id, binding_id, agent_id),
            )

    def pending_data_proposal(self, binding_id: UUID, agent_id: UUID) -> UUID | None:
        with self._connect() as c:
            row = c.execute(
                "SELECT pending_data_proposal_id FROM platform_channel_wechat.conversations "
                "WHERE binding_id = %s AND agent_id = %s",
                (binding_id, agent_id),
            ).fetchone()
        return None if row is None else row["pending_data_proposal_id"]

    def set_pending_data_proposal(
        self, binding_id: UUID, agent_id: UUID, proposal_id: UUID | None
    ) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.conversations SET pending_data_proposal_id = %s,"
                " updated_at = now() WHERE binding_id = %s AND agent_id = %s",
                (proposal_id, binding_id, agent_id),
            )

    def link_message(self, message_id: UUID, conversation_id: UUID, turn_id: UUID | None) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.messages SET conversation_id = %s, turn_id = %s WHERE id = %s",
                (conversation_id, turn_id, message_id),
            )

    # -- reminder deliveries --------------------------------------------------------------------
    def due_deliveries(self, now: datetime, limit: int = 50) -> list[dict[str, Any]]:
        """Inbox rows to push: new ones (no record yet) of people with an active binding, created
        after the binding and within two days, and records waiting for a retry."""
        with self._connect() as c:
            return c.execute(
                "SELECT n.id AS notification_id, b.id AS binding_id, n.message, coalesce(d.attempts, 0) AS attempts "
                "FROM platform_runtime.node_notifications n "
                "JOIN platform_channel_wechat.bindings b ON b.platform_user_id = n.recipient_id AND b.state = 'active' "
                "LEFT JOIN platform_runtime.instances i ON i.id = n.instance_id "
                "LEFT JOIN platform_channel_wechat.reminder_deliveries d ON d.notification_id = n.id AND d.binding_id = b.id "
                "WHERE (i.source <> 'admin_test' OR (n.kind = 'scheduled_task' AND n.instance_id IS NULL)) "
                "AND ((d.notification_id IS NULL AND n.created_at >= b.created_at AND n.created_at > %s - interval '2 days') "
                "OR (d.status = 'retry' AND d.next_attempt_at <= %s)) "
                "ORDER BY n.created_at, n.id LIMIT %s",
                (now, now, limit),
            ).fetchall()

    def record_delivery(
        self,
        notification_id: UUID,
        binding_id: UUID,
        status: str,
        attempts: int,
        error_code: str | None = None,
        tokenless: bool = False,
        next_attempt_at: datetime | None = None,
    ) -> None:
        with self._connect() as c:
            c.execute(
                "INSERT INTO platform_channel_wechat.reminder_deliveries (notification_id, binding_id, status, attempts, "
                "last_error_code, sent_tokenless, next_attempt_at, sent_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s, CASE WHEN %s = 'sent' THEN now() END) "
                "ON CONFLICT (notification_id, binding_id) DO UPDATE SET status = EXCLUDED.status, "
                "attempts = EXCLUDED.attempts, last_error_code = EXCLUDED.last_error_code, "
                "sent_tokenless = EXCLUDED.sent_tokenless, next_attempt_at = EXCLUDED.next_attempt_at, "
                "sent_at = EXCLUDED.sent_at",
                (
                    notification_id,
                    binding_id,
                    status,
                    attempts,
                    error_code,
                    tokenless,
                    next_attempt_at,
                    status,
                ),
            )

    def pending_deliveries(self, binding_id: UUID) -> list[dict[str, Any]]:
        with self._connect() as c:
            return c.execute(
                "SELECT d.notification_id, n.message FROM platform_channel_wechat.reminder_deliveries d "
                "JOIN platform_runtime.node_notifications n ON n.id = d.notification_id "
                "WHERE d.binding_id = %s AND d.status = 'pending' ORDER BY n.created_at, n.id",
                (binding_id,),
            ).fetchall()

    def mark_summary_sent(self, binding_id: UUID, notification_ids: list[UUID]) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.reminder_deliveries SET status = 'sent', sent_at = now() "
                "WHERE binding_id = %s AND notification_id = ANY(%s) AND status = 'pending'",
                (binding_id, notification_ids),
            )

    def keepalive_candidates(self, now: datetime) -> list[dict[str, Any]]:
        """Bindings whose context token is 22-24 hours old, not yet kept alive for this context,
        that received at least one reminder in the last 7 days."""
        with self._connect() as c:
            return c.execute(
                "SELECT s.binding_id, s.context_at FROM platform_channel_wechat.poll_state s "
                "JOIN platform_channel_wechat.bindings b ON b.id = s.binding_id AND b.state = 'active' "
                "WHERE s.context_at IS NOT NULL AND s.context_at <= %s - interval '22 hours' "
                "AND s.context_at > %s - interval '24 hours' "
                "AND s.keepalive_context_at IS DISTINCT FROM s.context_at "
                "AND EXISTS (SELECT 1 FROM platform_channel_wechat.reminder_deliveries d "
                "WHERE d.binding_id = s.binding_id AND d.status = 'sent' AND d.sent_at > %s - interval '7 days')",
                (now, now, now),
            ).fetchall()

    def set_keepalive(self, binding_id: UUID, context_at: datetime) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.poll_state SET keepalive_context_at = %s WHERE binding_id = %s",
                (context_at, binding_id),
            )

    # -- enrollment links -----------------------------------------------------------------------
    def create_link(
        self,
        tenant_id: UUID | None,
        agent_id: UUID,
        created_by: UUID,
        code_hash: str,
        expires_at: datetime,
    ) -> dict[str, Any]:
        with self._connect() as c:
            row = c.execute(
                "INSERT INTO platform_channel_wechat.enrollment_links (id, tenant_id, agent_id, code_hash, created_by, expires_at) "
                "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id, agent_id, created_by, created_at, expires_at, revoked_at, uses",
                (uuid4(), tenant_id, agent_id, code_hash, created_by, expires_at),
            ).fetchone()
        assert row is not None
        return row

    def links_for_agent(self, agent_id: UUID) -> list[dict[str, Any]]:
        with self._connect() as c:
            return c.execute(
                "SELECT id, agent_id, created_by, created_at, expires_at, revoked_at, uses "
                "FROM platform_channel_wechat.enrollment_links WHERE agent_id = %s ORDER BY created_at DESC, id",
                (agent_id,),
            ).fetchall()

    def link(self, link_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                "SELECT id, agent_id, created_by, created_at, expires_at, revoked_at, uses "
                "FROM platform_channel_wechat.enrollment_links WHERE id = %s",
                (link_id,),
            ).fetchone()

    def link_by_hash(self, code_hash: str) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                "SELECT id, agent_id, expires_at, revoked_at FROM platform_channel_wechat.enrollment_links "
                "WHERE code_hash = %s",
                (code_hash,),
            ).fetchone()

    def revoke_link(self, link_id: UUID) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.enrollment_links SET revoked_at = coalesce(revoked_at, now()) WHERE id = %s",
                (link_id,),
            )

    def use_link(self, link_id: UUID) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE platform_channel_wechat.enrollment_links SET uses = uses + 1 WHERE id = %s",
                (link_id,),
            )
