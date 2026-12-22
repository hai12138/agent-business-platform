"""Binding, login state machine and sending for the ClawBot channel."""

from __future__ import annotations

import hashlib
import logging
import secrets
import time
import uuid
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from .client import ClawbotError, Credentials, ILinkClient
from .domain import MAX_REFRESHES, PUSH_WINDOW, Binding, ChannelError, mask_bot, split_text
from .repository import ClawbotStore

logger = logging.getLogger(__name__)
QR_LIFETIME = timedelta(minutes=8)
INVALID_LINK = "clawbot_enrollment_invalid"
LOOKUPS_PER_MINUTE = 20


class LookupLimiter:
    """Code lookups per person per minute (one process; the codes are 192-bit random anyway)."""

    def __init__(
        self, limit: int = LOOKUPS_PER_MINUTE, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limit, self._clock = limit, clock
        self._seen: dict[UUID, deque[float]] = {}

    def check(self, user: UUID) -> None:
        now = self._clock()
        window = self._seen.setdefault(user, deque())
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= self._limit:
            raise ChannelError("clawbot_rate_limited", 429)
        window.append(now)


def code_hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


ClientFactory = Callable[[], ILinkClient]
AgentCheck = Callable[[UUID, UUID], None]


class ClawbotService:
    def __init__(
        self,
        store: ClawbotStore,
        client: ClientFactory,
        agent_check: AgentCheck | None = None,
        agents: Callable[[UUID], list[tuple[UUID, str]]] | None = None,
        clock: Callable[[], datetime] | None = None,
        on_bound: Callable[[UUID], None] | None = None,
        on_unbound: Callable[[UUID], None] | None = None,
        link_admin: Callable[[UUID, UUID], UUID | None] | None = None,
        limiter: LookupLimiter | None = None,
    ) -> None:
        self._link_admin, self._limiter = link_admin, limiter or LookupLimiter()
        self.store, self._client = store, client
        self._agent_check, self._agents = agent_check, agents
        self._clock = clock or (lambda: datetime.now(UTC))
        self.on_bound, self.on_unbound = on_bound, on_unbound
        self._codes: dict[UUID, str] = {}

    # -- login ----------------------------------------------------------------------------------
    def start_login(self, user: UUID, enrollment_code: str | None = None) -> dict[str, Any]:
        link_id = None if enrollment_code is None else self._enrollment(user, enrollment_code)[0]
        client = self._client()
        try:
            body = client.get_bot_qrcode()
        except ClawbotError as error:
            raise ChannelError(error.code, 502) from None
        expires = self._clock() + QR_LIFETIME
        attempt = self.store.create_attempt(
            user, str(body["qrcode"]), client.host, expires, link_id
        )
        return {
            "attempt_id": str(attempt),
            "qr_content": body["qrcode_img_content"],
            "expires_at": expires.isoformat(),
        }

    def submit_verify_code(self, user: UUID, attempt_id: UUID, code: str) -> dict[str, Any]:
        if not (code.isdigit() and 4 <= len(code) <= 8):
            raise ChannelError("clawbot_verify_code_invalid")
        attempt = self._open(user, attempt_id)
        self._codes[attempt["id"]] = code
        return {"state": "wait"}

    def _open(self, user: UUID, attempt_id: UUID) -> dict[str, Any]:
        attempt = self.store.attempt(attempt_id, user)
        if attempt is None:
            raise ChannelError("clawbot_login_not_found", 404)
        return attempt

    def poll_login(self, user: UUID, attempt_id: UUID) -> dict[str, Any]:
        attempt = self._open(user, attempt_id)
        if attempt["state"] != "open":
            return self._terminal(attempt)
        client = self._client()
        code = self._codes.pop(attempt["id"], None)
        status = client.get_qrcode_status(attempt["host"], attempt["qrcode"], code)
        name = str(status.get("status") or "wait")
        if name == "wait":
            return {"state": "wait"}
        if name == "scaned":
            self.store.update_attempt(attempt_id, user, needs_verify_code=False)
            return {"state": "scanned"}
        if name == "scaned_but_redirect":
            try:
                host = client.checked(status.get("redirect_host"))
            except ClawbotError as error:
                return self._fail(user, attempt_id, error.code)
            self.store.update_attempt(attempt_id, user, host=host)
            return {"state": "scanned"}
        if "need_verifycode" in name:
            self.store.update_attempt(attempt_id, user, needs_verify_code=True)
            return {"state": "need_verify_code"}
        if name in ("expired", "verify_code_blocked"):
            return self._refresh(user, attempt, client)
        if name == "binded_redirect":
            self.store.update_attempt(
                attempt_id, user, state="binded_redirect", error_code="clawbot_already_bound"
            )
            return {"state": "binded_redirect", "code": "clawbot_already_bound"}
        if name == "confirmed":
            return self._confirm(user, attempt_id, status, client)
        return self._fail(user, attempt_id, "clawbot_login_status_unknown")

    def _terminal(self, attempt: dict[str, Any]) -> dict[str, Any]:
        state = {
            "confirmed": "confirmed",
            "binded_redirect": "binded_redirect",
            "expired": "expired",
        }.get(attempt["state"], "failed")
        view: dict[str, Any] = {"state": state}
        if attempt["error_code"]:
            view["code"] = attempt["error_code"]
        return view

    def _fail(self, user: UUID, attempt_id: UUID, code: str) -> dict[str, Any]:
        self.store.update_attempt(attempt_id, user, state="failed", error_code=code)
        return {"state": "failed", "code": code}

    def _refresh(self, user: UUID, attempt: dict[str, Any], client: ILinkClient) -> dict[str, Any]:
        if attempt["refreshes"] >= MAX_REFRESHES:
            self.store.update_attempt(
                attempt["id"], user, state="expired", error_code="clawbot_login_expired"
            )
            return {"state": "expired", "code": "clawbot_login_expired"}
        try:
            body = client.get_bot_qrcode()
        except ClawbotError as error:
            return self._fail(user, attempt["id"], error.code)
        expires = self._clock() + QR_LIFETIME
        self.store.update_attempt(
            attempt["id"],
            user,
            qrcode=str(body["qrcode"]),
            host=client.host,
            refreshes=attempt["refreshes"] + 1,
            needs_verify_code=False,
            expires_at=expires,
        )
        return {
            "state": "wait",
            "refreshed": True,
            "qr_content": body["qrcode_img_content"],
            "expires_at": expires.isoformat(),
        }

    def _confirm(
        self, user: UUID, attempt_id: UUID, status: dict[str, Any], client: ILinkClient
    ) -> dict[str, Any]:
        try:
            token, bot, ilink_user = (
                str(status[k]) for k in ("bot_token", "ilink_bot_id", "ilink_user_id")
            )
            base_url = client.checked(status.get("baseurl") or client.host)
        except (KeyError, ClawbotError) as error:
            return self._fail(user, attempt_id, getattr(error, "code", "clawbot_login_incomplete"))
        binding, replaced = self.store.create_binding(user, bot, ilink_user, base_url, token)
        for old, credentials in replaced:
            self._stop(client, credentials, old.id)
            if self.on_unbound:
                self.on_unbound(old.id)
        try:
            client.notifystart(Credentials(token, base_url))
        except ClawbotError as error:
            logger.warning("clawbot notifystart failed: %s", error.code)
        self.store.update_attempt(attempt_id, user, state="confirmed", binding_id=binding.id)
        self._apply_enrollment(user, attempt_id, binding.id)
        if self.on_bound:
            self.on_bound(binding.id)
        self.retire_other_accounts(binding.id)
        return {
            "state": "confirmed",
            "binding": self._view(self.store.binding(binding.id) or binding),
        }

    def retire_other_accounts(self, binding_id: UUID) -> None:
        """A WeChat bound to a new account leaves its other accounts (CR-CHANNEL-CLAWBOT 4.9)."""
        try:
            binding = self.store.binding(binding_id)
            if binding is None:
                return
            for old in self.store.active_for_wechat_user(binding.ilink_user_id, binding_id):
                self._retire(old)
        except Exception as error:  # noqa: BLE001 - never fails the new binding
            logger.warning("clawbot rebinding cleanup failed: %s", type(error).__name__)

    def retire_superseded(self) -> None:
        """Existing data: bindings that a newer binding of another account already replaced."""
        for old in self.store.superseded_ids():
            self._retire(old)

    def _retire(self, binding_id: UUID) -> None:
        try:
            credentials = self.store.credentials(binding_id)
            self._stop(self._client(), credentials, binding_id)
        except Exception as error:  # noqa: BLE001 - the old session is usually already dead
            logger.warning("clawbot rebound notifystop skipped: %s", type(error).__name__)
        self.store.unbind(binding_id, "rebound")
        if self.on_unbound:
            self.on_unbound(binding_id)
        logger.info("clawbot binding retired after rebinding: binding=%s", binding_id)

    @staticmethod
    def _stop(client: ILinkClient, credentials: Credentials, binding_id: UUID) -> None:
        try:
            client.notifystop(credentials)
        except ClawbotError as error:
            logger.warning("clawbot notifystop failed: %s", error.code)

    # -- enrollment links ------------------------------------------------------------------------
    def _enrollment(self, user: UUID, code: str) -> tuple[UUID, UUID, str]:
        """(link id, agent id, agent name) of a usable code; one generic refusal otherwise."""
        self._limiter.check(user)
        link = self.store.link_by_hash(code_hash(code))
        names = dict(self._agents(user)) if self._agents is not None else {}
        if (
            link is None
            or link["revoked_at"] is not None
            or link["expires_at"] <= self._clock()
            or link["agent_id"] not in names
        ):
            raise ChannelError(INVALID_LINK, 404)
        return link["id"], link["agent_id"], names[link["agent_id"]]

    def describe_enrollment(self, user: UUID, code: str) -> dict[str, Any]:
        try:
            _, agent, name = self._enrollment(user, code)
        except ChannelError as error:
            if error.code != INVALID_LINK:
                raise
            return {"valid": False, "reason": INVALID_LINK}
        return {"valid": True, "agent_id": str(agent), "agent_name": name}

    def _apply_enrollment(self, user: UUID, attempt_id: UUID, binding_id: UUID) -> None:
        attempt = self.store.attempt(attempt_id, user)
        link_id = None if attempt is None else attempt.get("enrollment_link_id")
        link = None if link_id is None else self.store.link(link_id)
        if link is None:
            return
        self.store.set_agent(binding_id, link["agent_id"])
        self.store.use_link(link["id"])

    def create_link(self, user: UUID, agent_id: UUID, days: int) -> dict[str, Any]:
        if self._link_admin is None:
            raise ChannelError("clawbot_unavailable", 503)
        if not 1 <= days <= 90:
            raise ChannelError("clawbot_enrollment_days_invalid")
        tenant = self._link_admin(user, agent_id)
        code = secrets.token_urlsafe(24)
        expires = self._clock() + timedelta(days=days)
        row = self.store.create_link(tenant, agent_id, user, code_hash(code), expires)
        return {
            "id": str(row["id"]),
            "code": code,
            "path": f"/wechat-bind?code={code}",
            "expires_at": expires.isoformat(),
        }

    def list_links(self, user: UUID, agent_id: UUID) -> list[dict[str, Any]]:
        if self._link_admin is None:
            raise ChannelError("clawbot_unavailable", 503)
        self._link_admin(user, agent_id)
        return [self._link_view(row) for row in self.store.links_for_agent(agent_id)]

    def revoke_link(self, user: UUID, link_id: UUID) -> dict[str, Any]:
        if self._link_admin is None:
            raise ChannelError("clawbot_unavailable", 503)
        link = self.store.link(link_id)
        if link is None:
            raise ChannelError("clawbot_enrollment_not_found", 404)
        self._link_admin(user, link["agent_id"])
        self.store.revoke_link(link_id)
        return self._link_view(self.store.link(link_id) or link)

    @staticmethod
    def _link_view(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "created_by": str(row["created_by"]),
            "created_at": row["created_at"].isoformat(),
            "expires_at": row["expires_at"].isoformat(),
            "revoked_at": None if row["revoked_at"] is None else row["revoked_at"].isoformat(),
            "uses": row["uses"],
        }

    # -- binding --------------------------------------------------------------------------------
    def _view(self, binding: Binding) -> dict[str, Any]:
        state = self.store.state(binding.id)
        now = self._clock()
        context_at = state["context_at"]
        return {
            "state": binding.state,
            "bot": mask_bot(binding.ilink_bot_id),
            "current_agent_id": None
            if binding.current_agent_id is None
            else str(binding.current_agent_id),
            "last_inbound_at": (lambda at: None if at is None else at.isoformat())(
                self.store.last_inbound_at(binding.id)
            ),
            "push_ready": bool(
                state["has_context"] and context_at is not None and now - context_at <= PUSH_WINDOW
            ),
            "paused_until": None
            if state["paused_until"] is None
            else state["paused_until"].isoformat(),
        }

    def binding_view(self, user: UUID) -> dict[str, Any] | None:
        binding = self.store.binding_of(user)
        return None if binding is None else self._view(binding)

    def binding_status(self, user: UUID) -> dict[str, Any]:
        view = self.binding_view(user)
        if view is not None:
            return view
        status: dict[str, Any] = {"state": "none"}
        at = self.store.rebound_notice(user)
        if at is not None:
            status["notice"] = {"kind": "rebound", "at": at.isoformat()}
        return status

    def set_current_agent(self, user: UUID, agent_id: UUID | None) -> dict[str, Any]:
        binding = self.store.binding_of(user)
        if binding is None:
            raise ChannelError("clawbot_not_bound", 404)
        if agent_id is not None and self._agent_check is not None:
            self._agent_check(user, agent_id)
        self.store.set_agent(binding.id, agent_id)
        return self._view(self.store.binding(binding.id) or binding)

    def selectable_agents(self, user: UUID) -> list[dict[str, str]]:
        """Agents this person can open a released conversation with on the wechat channel."""
        found = self._agents(user) if self._agents is not None else []
        return [{"id": str(agent), "name": name} for agent, name in found]

    def unbind(self, user: UUID) -> None:
        binding = self.store.binding_of(user)
        if binding is None:
            raise ChannelError("clawbot_not_bound", 404)
        credentials = self.store.credentials(binding.id)
        self._stop(self._client(), credentials, binding.id)
        self.store.unbind(binding.id)
        if self.on_unbound:
            self.on_unbound(binding.id)

    # -- sending --------------------------------------------------------------------------------
    def send_text(self, binding_id: UUID, text: str, purpose: str = "reply") -> list[str]:
        """Send `text` (split into pieces of at most 2000 characters) to the bound person; returns
        the client ids. A stale context token is retried once without a token."""
        binding = self.store.binding(binding_id)
        if binding is None or binding.state != "active":
            raise ChannelError("clawbot_binding_inactive", 409)
        credentials = self.store.credentials(binding_id)
        client = self._client()
        ids: list[str] = []
        for piece in split_text(text):
            identifier = str(uuid.uuid4())
            context = self.store.context(binding_id, binding.platform_user_id)
            to = binding.ilink_user_id if context is None else context[1]
            tokenless = context is None
            try:
                try:
                    client.sendmessage(
                        credentials, to, piece, None if context is None else context[0], identifier
                    )
                except ClawbotError as error:
                    if context is None or error.kind not in ("stale_session", "paused"):
                        raise
                    tokenless = True
                    client.sendmessage(credentials, to, piece, None, identifier)
                self.store.add_outbound(
                    binding_id, identifier, "text", piece, "sent", None, tokenless, purpose
                )
            except ClawbotError as error:
                self.store.add_outbound(
                    binding_id, identifier, "text", piece, "failed", error.code, tokenless, purpose
                )
                raise ChannelError(error.code, 502) from None
            ids.append(identifier)
        return ids
