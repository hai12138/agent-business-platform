"""ClawBot protocol: headers, versions, host validation, error classes, message parsing."""

from __future__ import annotations

import base64
import json
from collections.abc import Mapping
from typing import Any

import pytest

from agent_platform_api.channels.wechat_clawbot import client as c
from agent_platform_api.channels.wechat_clawbot.domain import parse_message, split_text


class Recorder:
    def __init__(self, *replies: tuple[int, dict[str, Any]]) -> None:
        self.calls: list[tuple[str, str, Mapping[str, str], dict[str, Any] | None, float]] = []
        self.replies = list(replies)

    def request(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, timeout: float
    ) -> tuple[int, dict[str, Any]]:
        self.calls.append(
            (method, url, dict(headers), None if body is None else json.loads(body), timeout)
        )
        return self.replies.pop(0) if self.replies else (200, {})


CRED = c.Credentials("secret-token", "https://sz.weixin.qq.com")


def test_constants() -> None:
    assert c.CLIENT_VERSION == "196608" and c.CHANNEL_VERSION.startswith(
        "3.0.0-beta-1/agent-business-platform-"
    )
    assert (
        c.BOT_AGENT.startswith("AgentBusinessPlatform/")
        and c.ILINK_HOST == "https://ilinkai.weixin.qq.com"
    )


def test_uin_is_base64_of_a_uint32_decimal() -> None:
    for _ in range(20):
        raw = base64.b64decode(c.wechat_uin()).decode()
        assert raw.isdigit() and 0 <= int(raw) < 2**32


def test_header_rules_per_request_type() -> None:
    transport = Recorder(
        (200, {"qrcode": "Q", "qrcode_img_content": "I"}),
        (200, {"status": "wait"}),
        (200, {}),
        (200, {}),
        (200, {"msgs": []}),
    )
    client = c.ILinkClient(transport=transport)
    client.get_bot_qrcode()
    client.get_qrcode_status(c.ILINK_HOST, "Q", "1234")
    client.notifystart(CRED)
    client.sendmessage(CRED, "to", "hi", "ctx", "cid")
    client.getupdates(CRED, "cur")
    qr, status, start, send, updates = transport.calls
    assert (
        qr[0] == "POST"
        and qr[1].endswith("/ilink/bot/get_bot_qrcode?bot_type=3")
        and qr[3] == {"local_token_list": []}
    )
    assert set(qr[2]) == {
        "iLink-App-Id",
        "iLink-App-ClientVersion",
        "Content-Type",
        "AuthorizationType",
        "X-WECHAT-UIN",
    }
    assert (
        status[0] == "GET"
        and set(status[2]) == {"iLink-App-Id", "iLink-App-ClientVersion"}
        and status[3] is None
    )
    assert "qrcode=Q" in status[1] and "verify_code=1234" in status[1]
    for call in (start, send, updates):
        assert (
            call[2]["Authorization"] == "Bearer secret-token"
            and call[2]["AuthorizationType"] == "ilink_bot_token"
        )
        assert call[2]["iLink-App-Id"] == "bot" and call[2]["iLink-App-ClientVersion"] == "196608"
        assert call[3] is not None and call[3]["base_info"] == c.BASE_INFO
    assert start[1] == "https://sz.weixin.qq.com/ilink/bot/msg/notifystart"
    message = send[3]["msg"] if send[3] else {}
    assert (
        message["to_user_id"] == "to"
        and message["client_id"] == "cid"
        and message["context_token"] == "ctx"
    )
    assert (
        message["item_list"] == [{"type": 1, "text_item": {"text": "hi"}}]
        and message["message_type"] == 2
    )
    assert updates[3] and updates[3]["get_updates_buf"] == "cur" and updates[4] >= 40
    assert status[4] >= 30


def test_tokenless_send_omits_the_context_token() -> None:
    transport = Recorder((200, {}))
    c.ILinkClient(transport=transport).sendmessage(CRED, "to", "hi", None)
    body = transport.calls[0][3]
    assert body is not None and "context_token" not in body["msg"]


@pytest.mark.parametrize(
    "value",
    [
        "https://ilinkai.weixin.qq.com",
        "https://a.b.weixin.qq.com",
        "sz.weixin.qq.com",
        "https://weixin.qq.com/",
        "https://sz.weixin.qq.com:443",
    ],
)
def test_hosts_that_are_accepted(value: str) -> None:
    assert c.validate_host(value).startswith("https://") and c.validate_host(value).endswith(
        "weixin.qq.com"
    )


@pytest.mark.parametrize(
    "value",
    [
        "http://ilinkai.weixin.qq.com",
        "https://evil.com",
        "https://weixin.qq.com.evil.com",
        "https://notweixin.qq.com",
        "https://u:p@sz.weixin.qq.com",
        "https://sz.weixin.qq.com:8443",
        "https://sz.weixin.qq.com/x",
        "https://sz.weixin.qq.com?a=1",
        "",
        None,
        "https://127.0.0.1",
    ],
)
def test_hosts_that_are_refused(value: object) -> None:
    with pytest.raises(c.ClawbotError) as caught:
        c.validate_host(value)
    assert caught.value.code == "clawbot_host_refused"


def test_the_test_origin_is_an_explicit_constructor_exception_only() -> None:
    with pytest.raises(c.ClawbotError):
        c.ILinkClient("http://127.0.0.1:9", transport=Recorder())
    client = c.ILinkClient(
        "http://127.0.0.1:9", transport=Recorder(), test_origin="http://127.0.0.1:9"
    )
    assert client.host == "http://127.0.0.1:9"
    with pytest.raises(c.ClawbotError):
        client.checked("http://127.0.0.1:10")


@pytest.mark.parametrize(
    ("status", "body", "kind", "code"),
    [
        (200, {}, None, None),
        (200, {"ret": 0}, None, None),
        (200, {"errcode": 0}, None, None),
        (200, {"ret": -14}, "paused", "clawbot_paused"),
        (200, {"errcode": -14}, "paused", "clawbot_paused"),
        (200, {"ret": -2, "errmsg": "unknown error"}, "stale_session", "clawbot_stale_session"),
        (200, {"ret": -2, "errmsg": "Prepare Failed"}, "stale_session", "clawbot_stale_session"),
        (200, {"errcode": -2, "errmsg": ""}, "stale_session", "clawbot_stale_session"),
        (200, {"ret": -2}, "stale_session", "clawbot_stale_session"),
        (200, {"ret": -2, "errmsg": "something else"}, "failed", "clawbot_error_-2"),
        (
            200,
            {"ret": -1, "errmsg": "send freq limit exceeded"},
            "rate_limited",
            "clawbot_rate_limited",
        ),
        (200, {"ret": 7}, "failed", "clawbot_error_7"),
        (500, {}, "failed", "clawbot_http_500"),
        (0, {}, "failed", "clawbot_timeout"),
    ],
)
def test_error_classification(
    status: int, body: dict[str, Any], kind: str | None, code: str | None
) -> None:
    if kind is None:
        c.classify(status, body)
        return
    with pytest.raises(c.ClawbotError) as caught:
        c.classify(status, body)
    assert (caught.value.kind, caught.value.code) == (kind, code)


def test_credentials_never_show_the_token() -> None:
    assert "secret-token" not in repr(CRED) and "secret-token" not in str(c.ClawbotError("x"))
    transport = Recorder((200, {"ret": -2, "errmsg": "boom secret-token"}))
    with pytest.raises(c.ClawbotError) as caught:
        c.ILinkClient(transport=transport).notifystart(CRED)
    assert "secret-token" not in str(caught.value) and "secret-token" not in repr(caught.value)


def test_status_timeouts_and_errors_are_wait() -> None:
    client = c.ILinkClient(transport=Recorder((0, {}), (500, {}), (200, {})))
    assert [client.get_qrcode_status(c.ILINK_HOST, "Q")["status"] for _ in range(3)] == ["wait"] * 3
    with pytest.raises(c.ClawbotError):
        client.get_qrcode_status("https://evil.example", "Q")


def test_getupdates_timeout_is_an_empty_poll_with_the_cursor_kept() -> None:
    assert c.ILinkClient(transport=Recorder((0, {}))).getupdates(CRED, "cur") == {
        "msgs": [],
        "get_updates_buf": "cur",
    }
    with pytest.raises(c.ClawbotError) as caught:
        c.ILinkClient(transport=Recorder((200, {"ret": -14}))).getupdates(CRED, "cur")
    assert caught.value.kind == "paused"


def test_a_missing_qrcode_is_refused() -> None:
    with pytest.raises(c.ClawbotError):
        c.ILinkClient(transport=Recorder((200, {"ret": 0}))).get_bot_qrcode()


def test_messages_are_parsed_by_kind() -> None:
    def msg(**extra: Any) -> dict[str, Any]:
        return {"message_id": 7, "message_type": 1, **extra}

    assert parse_message({"message_type": 2, "item_list": []}) is None
    assert parse_message(msg(item_list=[{"type": 1, "text_item": {"text": "你好"}}])) == (
        "7",
        "text",
        "你好",
    )
    assert parse_message(msg(item_list=[{"type": 3, "voice_item": {"text": "转写"}}])) == (
        "7",
        "voice",
        "转写",
    )
    assert parse_message(msg(item_list=[{"type": 2, "image_item": {}}])) == ("7", "image", "")
    assert (parse_message(msg(item_list=[{"type": 4}])) or ("", "", ""))[1] == "file"
    assert (parse_message(msg(item_list=[{"type": 9}])) or ("", "", ""))[1] == "other"
    long = parse_message(msg(item_list=[{"type": 1, "text_item": {"text": "x" * 20000}}]))
    assert long is not None and long[2] == "x" * 16000


def test_long_texts_split_in_order() -> None:
    assert split_text("") == [""] and split_text("a" * 2000) == ["a" * 2000]
    parts = split_text("a" * 2000 + "b" * 2000 + "c")
    assert (
        parts == ["a" * 2000, "b" * 2000, "c"] and "".join(parts) == "a" * 2000 + "b" * 2000 + "c"
    )


def test_routes_resolve_without_admin_authority() -> None:
    from uuid import uuid4

    from agent_platform_api.authorization.http import _route

    attempt = str(uuid4())
    for method, path in [
        ("POST", "/v1/wechat-clawbot/login"),
        ("GET", f"/v1/wechat-clawbot/login/{attempt}"),
        ("POST", f"/v1/wechat-clawbot/login/{attempt}/verify-code"),
        ("GET", "/v1/wechat-clawbot/binding"),
        ("DELETE", "/v1/wechat-clawbot/binding"),
        ("PUT", "/v1/wechat-clawbot/binding/current-agent"),
        ("GET", "/v1/wechat-clawbot/binding/agents"),
        ("GET", "/v1/wechat-clawbot/enrollment"),
        ("GET", "/v1/wechat-clawbot/enrollment-links"),
        ("POST", "/v1/wechat-clawbot/enrollment-links"),
        ("POST", f"/v1/wechat-clawbot/enrollment-links/{attempt}/revoke"),
    ]:
        assert _route(method, path, b"{}").operation is None
    for method, path in [
        ("GET", "/v1/wechat-clawbot/login"),
        ("POST", "/v1/wechat-clawbot/binding"),
    ]:
        try:
            denied = _route(method, path, b"{}").operation is not None
        except Exception:  # noqa: BLE001
            denied = True
        assert denied  # unmapped methods and paths are not user-scoped routes
