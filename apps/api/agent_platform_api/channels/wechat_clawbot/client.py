"""The WeChat ClawBot (iLink) protocol, in one module: headers, version constants, host validation,
error classification and the text-only calls. Tokens never appear in exceptions, reprs or logs."""

from __future__ import annotations

import base64
import json
import random
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

PLATFORM_VERSION = "0.1.0"
CHANNEL_VERSION = f"3.0.0-beta-1/agent-business-platform-{PLATFORM_VERSION}"
BOT_AGENT = f"AgentBusinessPlatform/{PLATFORM_VERSION}"
CLIENT_VERSION = str((3 << 16) | (0 << 8) | 0)
APP_ID = "bot"
ILINK_HOST = "https://ilinkai.weixin.qq.com"
BASE_INFO = {"channel_version": CHANNEL_VERSION, "bot_agent": BOT_AGENT}
STALE_MESSAGES = frozenset({"unknown error", "prepare failed", ""})
STATUS_TIMEOUT = 40.0
POLL_TIMEOUT = 45.0
CALL_TIMEOUT = 15.0


class ClawbotError(Exception):
    """`kind`: paused | stale_session | rate_limited | failed. Carries codes only."""

    def __init__(self, code: str, kind: str = "failed") -> None:
        super().__init__(code)
        self.code, self.kind = code, kind


class Transport(Protocol):
    def request(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, timeout: float
    ) -> tuple[int, dict[str, Any]]:
        """(HTTP status, JSON object); status 0 means the request timed out."""
        ...


class UrllibTransport:
    def request(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, timeout: float
    ) -> tuple[int, dict[str, Any]]:
        request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
                parsed = json.loads(response.read() or b"{}")
                return response.status, parsed if isinstance(parsed, dict) else {}
        except urllib.error.HTTPError as error:
            return error.code, {}
        except TimeoutError:
            return 0, {}
        except (urllib.error.URLError, ValueError, OSError):
            raise ClawbotError("clawbot_network") from None


def validate_host(value: object, *, test_origin: str | None = None) -> str:
    """`https://<host>` of an iLink host: https, weixin.qq.com or a subdomain, default port, no
    userinfo. `test_origin` is an explicit test-only exception (a local fake server)."""
    if isinstance(value, str) and test_origin is not None and value.rstrip("/") == test_origin:
        return test_origin
    try:
        text = str(value)
        if "://" not in text:
            text = "https://" + text
        parts = urllib.parse.urlsplit(text)
        host = parts.hostname or ""
        if (
            parts.scheme != "https"
            or parts.username is not None
            or parts.password is not None
            or parts.port not in (None, 443)
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
            or not (host == "weixin.qq.com" or host.endswith(".weixin.qq.com"))
        ):
            raise ValueError
        return "https://" + host
    except ValueError:
        raise ClawbotError("clawbot_host_refused") from None


def classify(status: int, body: Mapping[str, Any]) -> None:
    """Raise unless HTTP 200 with `ret`/`errcode` absent or 0."""
    if status != 200:
        raise ClawbotError(f"clawbot_http_{status}" if status else "clawbot_timeout")
    code = body.get("ret", body.get("errcode"))
    if code in (None, 0):
        return
    message = str(body.get("errmsg") or "")
    if code == -14:
        raise ClawbotError("clawbot_paused", "paused")
    if code == -2 and message.lower() in STALE_MESSAGES:
        raise ClawbotError("clawbot_stale_session", "stale_session")
    if "freq limit" in message.lower():
        raise ClawbotError("clawbot_rate_limited", "rate_limited")
    raise ClawbotError(f"clawbot_error_{code}" if isinstance(code, int) else "clawbot_error")


def wechat_uin() -> str:
    return base64.b64encode(str(random.getrandbits(32)).encode()).decode()


@dataclass(frozen=True, repr=False)
class Credentials:
    token: str
    base_url: str

    def __repr__(self) -> str:
        return "Credentials(token=REDACTED)"


class ILinkClient:
    def __init__(
        self,
        host: str = ILINK_HOST,
        transport: Transport | None = None,
        *,
        test_origin: str | None = None,
    ) -> None:
        self._test_origin = test_origin
        self.host = validate_host(host, test_origin=test_origin)
        self._transport = transport or UrllibTransport()

    def checked(self, value: object) -> str:
        return validate_host(value, test_origin=self._test_origin)

    @staticmethod
    def _headers(*, auth_type: bool, token: str | None, body: bool) -> dict[str, str]:
        headers = {"iLink-App-Id": APP_ID, "iLink-App-ClientVersion": CLIENT_VERSION}
        if body:
            headers["Content-Type"] = "application/json"
        if auth_type:
            headers["AuthorizationType"] = "ilink_bot_token"
            headers["X-WECHAT-UIN"] = wechat_uin()
        if token:
            headers["Authorization"] = "Bearer " + token
        return headers

    def _call(
        self,
        method: str,
        base: str,
        path: str,
        body: dict[str, Any] | None,
        *,
        token: str | None,
        auth_type: bool,
        timeout: float,
    ) -> tuple[int, dict[str, Any]]:
        data = None if body is None else json.dumps(body).encode()
        headers = self._headers(auth_type=auth_type, token=token, body=body is not None)
        return self._transport.request(method, base + path, headers, data, timeout)

    # -- login ----------------------------------------------------------------------------------
    def get_bot_qrcode(self) -> dict[str, Any]:
        status, body = self._call(
            "POST", self.host, "/ilink/bot/get_bot_qrcode?bot_type=3", {"local_token_list": []},
            token=None, auth_type=True, timeout=CALL_TIMEOUT,
        )  # fmt: skip
        classify(status, body)
        if not isinstance(body.get("qrcode"), str) or not isinstance(
            body.get("qrcode_img_content"), str
        ):
            raise ClawbotError("clawbot_qrcode_missing")
        return body

    def get_qrcode_status(
        self, host: str, qrcode: str, verify_code: str | None = None
    ) -> dict[str, Any]:
        """One status poll. A timeout or a network error is the status `wait`."""
        base = self.checked(host)
        query = "qrcode=" + urllib.parse.quote(qrcode, safe="")
        if verify_code:
            query += "&verify_code=" + urllib.parse.quote(verify_code, safe="")
        try:
            status, body = self._call(
                "GET", base, "/ilink/bot/get_qrcode_status?" + query, None,
                token=None, auth_type=False, timeout=STATUS_TIMEOUT,
            )  # fmt: skip
        except ClawbotError:
            return {"status": "wait"}
        if status != 200:
            return {"status": "wait"}
        if str(body.get("status") or "") == "":
            body = {**body, "status": "wait"}
        return body

    # -- logged in ------------------------------------------------------------------------------
    def _post(
        self, credentials: Credentials, path: str, body: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        base = self.checked(credentials.base_url)
        status, parsed = self._call(
            "POST", base, path, {**body, "base_info": BASE_INFO},
            token=credentials.token, auth_type=True, timeout=timeout,
        )  # fmt: skip
        classify(status, parsed)
        return parsed

    def notifystart(self, credentials: Credentials) -> None:
        self._post(credentials, "/ilink/bot/msg/notifystart", {}, CALL_TIMEOUT)

    def notifystop(self, credentials: Credentials) -> None:
        self._post(credentials, "/ilink/bot/msg/notifystop", {}, CALL_TIMEOUT)

    def getupdates(self, credentials: Credentials, cursor: str) -> dict[str, Any]:
        """A long poll; a timeout is an empty result with the cursor unchanged."""
        base = self.checked(credentials.base_url)
        status, body = self._call(
            "POST", base, "/ilink/bot/getupdates",
            {"get_updates_buf": cursor, "base_info": BASE_INFO},
            token=credentials.token, auth_type=True, timeout=POLL_TIMEOUT,
        )  # fmt: skip
        if status == 0:
            return {"msgs": [], "get_updates_buf": cursor}
        classify(status, body)
        return body

    def sendmessage(
        self,
        credentials: Credentials,
        to: str,
        text: str,
        context_token: str | None,
        client_id: str | None = None,
    ) -> str:
        identifier = client_id or str(uuid.uuid4())
        message: dict[str, Any] = {
            "from_user_id": "",
            "to_user_id": to,
            "client_id": identifier,
            "message_type": 2,
            "message_state": 2,
            "item_list": [{"type": 1, "text_item": {"text": text}}],
        }
        if context_token:
            message["context_token"] = context_token
        self._post(credentials, "/ilink/bot/sendmessage", {"msg": message}, CALL_TIMEOUT)
        return identifier
