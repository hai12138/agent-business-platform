# ruff: noqa: E501
"""ClawBot channel against a local fake iLink server and the disposable PostgreSQL."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database  # noqa: F401  (fixture)

from agent_platform_api.browser import site_key
from agent_platform_api.channels.wechat_clawbot.client import ClawbotError, ILinkClient
from agent_platform_api.channels.wechat_clawbot.domain import ChannelError
from agent_platform_api.channels.wechat_clawbot.poller import (
    NO_AGENT,
    NOT_YET,
    TEXT_ONLY,
    ClawbotPoller,
    DefaultInboundHandler,
)
from agent_platform_api.channels.wechat_clawbot.repository import ClawbotStore
from agent_platform_api.channels.wechat_clawbot.service import ClawbotService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP = (MIGRATION_ROOT / "0145_wechat_clawbot.up.sql").read_text(encoding="utf-8")
DOWN = (MIGRATION_ROOT / "0145_wechat_clawbot.down.sql").read_text(encoding="utf-8")
UP_0146 = (MIGRATION_ROOT / "0146_wechat_channel.up.sql").read_text(encoding="utf-8")
UP_0148 = (MIGRATION_ROOT / "0148_wechat_enrollment.up.sql").read_text(encoding="utf-8")
UP_0175 = (MIGRATION_ROOT / "0175_wechat_binding_unbound_reason.up.sql").read_text(encoding="utf-8")
DOWN_0146 = (MIGRATION_ROOT / "0146_wechat_channel.down.sql").read_text(encoding="utf-8")
BRIDGE_ONLY = UP_0146[UP_0146.index("CREATE TABLE platform_channel_wechat.conversations") :]
TOKEN, CONTEXT = "bot-token-SECRET-1", "context-token-SECRET-1"
WECHAT_USER = "wx-user@im.wechat"


class FakeILink:
    """Scripted iLink: queues of statuses/updates, a log of every request, send behaviour."""

    def __init__(self) -> None:
        self.statuses: list[dict[str, Any]] = []
        self.updates: list[dict[str, Any]] = []
        self.calls: list[tuple[str, str, dict[str, str], Any]] = []
        self.sends: list[dict[str, Any]] = []
        self.stale_with_token = False
        self.stale_always = False
        self.rate_limited = False
        self.qr_count = 0
        self.bot = "bot123456@im.bot"
        self.origin = ""
        self.lock = threading.Lock()

    def handler(self) -> type[BaseHTTPRequestHandler]:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_a: Any) -> None:
                pass

            def _reply(self, body: dict[str, Any]) -> None:
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _serve(self, method: str) -> None:
                size = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(size)) if size else None
                parts = urlsplit(self.path)
                with fake.lock:
                    fake.calls.append(
                        (
                            method,
                            parts.path + ("?" + parts.query if parts.query else ""),
                            dict(self.headers.items()),
                            body,
                        )
                    )
                    path = parts.path
                    if path.endswith("get_bot_qrcode"):
                        fake.qr_count += 1
                        return self._reply(
                            {
                                "qrcode": f"QR{fake.qr_count}",
                                "qrcode_img_content": f"https://weixin.qq.com/x/{fake.qr_count}",
                            }
                        )
                    if path.endswith("get_qrcode_status"):
                        return self._reply(
                            fake.statuses.pop(0) if fake.statuses else {"status": "wait"}
                        )
                    if path.endswith("getupdates"):
                        reply = fake.updates.pop(0) if fake.updates else None
                if path.endswith("getupdates"):
                    if reply is None:
                        time.sleep(0.05)
                        return self._reply(
                            {"msgs": [], "get_updates_buf": (body or {}).get("get_updates_buf", "")}
                        )
                    return self._reply(reply)
                if path.endswith("sendmessage"):
                    message = (body or {})["msg"]
                    with fake.lock:
                        fake.sends.append(message)
                    if fake.stale_with_token and message.get("context_token"):
                        return self._reply({"ret": -2, "errmsg": "prepare failed"})
                    if fake.stale_always:
                        return self._reply({"ret": -2, "errmsg": "prepare failed"})
                    if fake.rate_limited:
                        return self._reply({"ret": -1, "errmsg": "send freq limit"})
                return self._reply({})

            def do_GET(self) -> None:
                self._serve("GET")

            def do_POST(self) -> None:
                self._serve("POST")

        return Handler

    def paths(self, suffix: str) -> list[tuple[str, str, dict[str, str], Any]]:
        return [c for c in self.calls if c[1].split("?")[0].endswith(suffix)]


@pytest.fixture
def fake() -> Iterator[FakeILink]:
    ilink = FakeILink()
    server = ThreadingHTTPServer(("127.0.0.1", 0), ilink.handler())
    ilink.origin = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield ilink
    server.shutdown()
    server.server_close()


@pytest.fixture
def world(database: str, fake: FakeILink, tmp_path: Path) -> Iterator[dict[str, Any]]:  # noqa: F811
    with psycopg.connect(database, autocommit=True) as c:
        c.execute(UP)
        c.execute(BRIDGE_ONLY)
        c.execute("ALTER TABLE platform_channel_wechat.messages ADD COLUMN purpose text NULL")
        c.execute(UP_0148)
        c.execute(UP_0175)
    key_path = tmp_path / ".local" / "browser" / "site-credentials.key"
    site_key.create(key_path)
    store = ClawbotStore(database, key_path)
    identities = IdentityService(PostgresIdentityRepository(database))
    users = [identities.create_platform_user().id for _ in range(2)]
    events: list[tuple[str, UUID]] = []
    checked: list[tuple[UUID, UUID]] = []

    def client() -> ILinkClient:
        return ILinkClient(fake.origin, test_origin=fake.origin)

    def agent_check(user: UUID, agent: UUID) -> None:
        checked.append((user, agent))
        if agent.int == 0:
            raise ChannelError("clawbot_agent_not_available", 403)

    service = ClawbotService(
        store, client, agent_check,
        on_bound=lambda i: events.append(("bound", i)), on_unbound=lambda i: events.append(("unbound", i)),
    )  # fmt: skip
    names: dict[UUID, str] = {}
    poller = ClawbotPoller(
        store, service, client, DefaultInboundHandler(store, names.get), reconcile_seconds=0.1
    )
    try:
        yield {
            "dsn": database,
            "store": store,
            "service": service,
            "poller": poller,
            "users": users,
            "events": events,
            "checked": checked,
            "names": names,
            "fake": fake,
        }
    finally:
        poller.stop()
        with psycopg.connect(database, autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS platform_channel_wechat CASCADE")


def confirmed(token: str = TOKEN, bot: str | None = None, **extra: Any) -> dict[str, Any]:
    return {
        "status": "confirmed",
        "bot_token": token,
        "ilink_bot_id": bot or "bot123456@im.bot",
        "ilink_user_id": WECHAT_USER,
        **extra,
    }


def bind(world: dict[str, Any], user_index: int = 0, **extra: Any) -> UUID:
    fake: FakeILink = world["fake"]
    service: ClawbotService = world["service"]
    user = world["users"][user_index]
    fake.statuses.append(confirmed(baseurl=fake.origin, **extra))
    attempt = UUID(service.start_login(user)["attempt_id"])
    view = service.poll_login(user, attempt)
    assert view["state"] == "confirmed"
    binding = world["store"].binding_of(user)
    assert binding is not None
    return UUID(str(binding.id))


def inbound(
    message_id: int,
    text: str = "你好",
    sender: str = WECHAT_USER,
    context: str | None = CONTEXT,
    kind: int = 1,
) -> dict[str, Any]:
    item = {"type": 1, "text_item": {"text": text}} if kind == 1 else {"type": kind}
    message: dict[str, Any] = {
        "message_id": message_id,
        "message_type": 1,
        "from_user_id": sender,
        "item_list": [item],
    }
    if context:
        message["context_token"] = context
    return message


def test_login_state_machine_to_an_encrypted_binding(world: dict[str, Any]) -> None:
    fake: FakeILink = world["fake"]
    service: ClawbotService = world["service"]
    store: ClawbotStore = world["store"]
    user = world["users"][0]
    started = service.start_login(user)
    attempt = UUID(started["attempt_id"])
    assert started["qr_content"].startswith("https://weixin.qq.com/") and "qrcode" not in started
    fake.statuses += [{"status": "wait"}, {"status": "scaned"}, {"status": "need_verifycode"}]
    assert [service.poll_login(user, attempt)["state"] for _ in range(3)] == [
        "wait",
        "scanned",
        "need_verify_code",
    ]
    with pytest.raises(ChannelError):
        service.submit_verify_code(user, attempt, "12")
    service.submit_verify_code(user, attempt, "123456")
    fake.statuses += [{"status": "expired"}]
    refreshed = service.poll_login(user, attempt)
    assert (
        refreshed["state"] == "wait"
        and refreshed["refreshed"]
        and refreshed["qr_content"].endswith("/2")
    )
    assert "verify_code=123456" in fake.paths("get_qrcode_status")[3][1]
    fake.statuses += [{"status": "scaned_but_redirect", "redirect_host": "evil.example.com"}]
    assert (
        service.poll_login(user, attempt)["state"] == "failed"
    )  # a redirect to a foreign host is refused
    assert service.poll_login(user, attempt)["state"] == "failed"  # terminal

    again = UUID(service.start_login(user)["attempt_id"])
    fake.statuses += [confirmed(baseurl=fake.origin)]
    done = service.poll_login(user, again)
    assert (
        done["state"] == "confirmed"
        and done["binding"]["bot"] == "bot123…"
        and done["binding"]["push_ready"] is False
    )
    assert TOKEN not in json.dumps(done) and done["binding"]["current_agent_id"] is None
    binding = store.binding_of(user)
    assert binding is not None and world["events"][-1] == ("bound", binding.id)
    with psycopg.connect(world["dsn"]) as c:
        rows = [
            str(r)
            for table in ("bindings", "login_attempts", "poll_state", "messages")
            for r in c.execute(f"SELECT * FROM platform_channel_wechat.{table}").fetchall()
        ]  # noqa: S608
    assert TOKEN not in "".join(rows) and "QR" not in "".join(rows)
    assert store.credentials(binding.id).token == TOKEN and TOKEN not in repr(
        store.credentials(binding.id)
    )
    assert (
        len(fake.paths("notifystart")) == 1
        and fake.paths("notifystart")[0][2]["Authorization"] == "Bearer " + TOKEN
    )
    assert service.binding_view(world["users"][1]) is None


def test_refresh_cap_and_binded_redirect(world: dict[str, Any]) -> None:
    fake: FakeILink = world["fake"]
    service: ClawbotService = world["service"]
    user = world["users"][0]
    attempt = UUID(service.start_login(user)["attempt_id"])
    fake.statuses += [
        {"status": "expired"},
        {"status": "verify_code_blocked"},
        {"status": "expired"},
        {"status": "expired"},
    ]
    states = [service.poll_login(user, attempt) for _ in range(4)]
    assert [s["state"] for s in states] == [
        "wait",
        "wait",
        "wait",
        "expired",
    ] and fake.qr_count == 4
    other = UUID(service.start_login(user)["attempt_id"])
    fake.statuses += [{"status": "binded_redirect"}]
    assert service.poll_login(user, other) == {
        "state": "binded_redirect",
        "code": "clawbot_already_bound",
    }
    with pytest.raises(ChannelError):
        service.poll_login(world["users"][1], other)  # someone else's attempt


def test_a_second_binding_supersedes_the_first(world: dict[str, Any]) -> None:
    fake: FakeILink = world["fake"]
    first = bind(world, 0)
    second = bind(world, 0, ilink_bot_id="x")
    assert first != second
    assert ("unbound", first) in world["events"] and ("bound", second) in world["events"]
    old = world["store"].binding(first)
    assert old is not None and old.state == "unbound"
    assert world["store"].active_ids() == [second]
    assert len(fake.paths("notifystop")) == 1


def test_poller_stores_dedupes_ignores_foreign_senders_and_replies(world: dict[str, Any]) -> None:
    fake: FakeILink = world["fake"]
    store: ClawbotStore = world["store"]
    binding_id = bind(world)
    binding = store.binding(binding_id)
    assert binding is not None
    fake.updates += [
        {
            "get_updates_buf": "c1",
            "msgs": [
                inbound(1, "帮助"),
                inbound(1, "帮助"),
                inbound(2, "偷看", sender="someone-else@im.wechat"),
                {"message_id": 3, "message_type": 2, "from_user_id": WECHAT_USER},
            ],
        },
        {
            "get_updates_buf": "c2",
            "msgs": [inbound(4, kind=2, context=None), inbound(5, "当前智能体", context="ctx-2")],
        },
    ]
    poller: ClawbotPoller = world["poller"]
    assert poller.poll_once(binding_id) == 1 and poller.poll_once(binding_id) == 2
    rows = store.messages(binding_id)
    inbound_rows = [r for r in rows if r["direction"] == "in"]
    assert [(r["external_message_id"], r["status"]) for r in inbound_rows] == [
        ("1", "received"),
        ("2", "ignored"),
        ("4", "received"),
        ("5", "received"),
    ]
    assert next(r for r in inbound_rows if r["external_message_id"] == "2")["text"] == ""
    assert store.state(binding_id)["cursor"] == "c2"
    state = store.state(binding_id)
    assert state["has_context"] and state["context_from_user_id"] == WECHAT_USER
    context = store.context(binding_id, binding.platform_user_id)
    assert context == ("ctx-2", WECHAT_USER)
    with psycopg.connect(world["dsn"]) as c:
        blob = str(c.execute("SELECT * FROM platform_channel_wechat.poll_state").fetchall())
    assert CONTEXT not in blob and "ctx-2" not in blob
    texts = [m["item_list"][0]["text_item"]["text"] for m in fake.sends]
    assert (
        texts[1:] == [TEXT_ONLY, NO_AGENT] and "帮助" in texts[0] or texts[0].startswith("可用指令")
    )
    assert fake.sends[0]["context_token"] == CONTEXT and fake.sends[0]["to_user_id"] == WECHAT_USER
    assert store.last_inbound_at(binding_id) is not None
    view = world["service"].binding_view(binding.platform_user_id)
    assert view["push_ready"] is True and view["last_inbound_at"]
    # the next poll carries the cursor
    poller.poll_once(binding_id)
    assert fake.paths("getupdates")[-1][3]["get_updates_buf"] == "c2"


def test_default_handler_texts_and_current_agent(world: dict[str, Any]) -> None:
    fake: FakeILink = world["fake"]
    binding_id = bind(world)
    user = world["users"][0]
    agent = UUID(int=5)
    world["names"][agent] = "报修助手"
    world["service"].set_current_agent(user, agent)
    assert world["checked"] == [(user, agent)]
    with pytest.raises(ChannelError):
        world["service"].set_current_agent(user, UUID(int=0))
    fake.updates += [{"msgs": [inbound(1, "当前智能体"), inbound(2, "随便聊聊")]}]
    world["poller"].poll_once(binding_id)
    assert [m["item_list"][0]["text_item"]["text"] for m in fake.sends] == ["报修助手", NOT_YET]
    world["service"].set_current_agent(user, None)
    assert world["service"].binding_view(user)["current_agent_id"] is None


def test_stale_context_is_retried_once_tokenless_and_long_texts_split(
    world: dict[str, Any],
) -> None:
    fake: FakeILink = world["fake"]
    store: ClawbotStore = world["store"]
    service: ClawbotService = world["service"]
    binding_id = bind(world)
    # no context token yet: sent tokenless directly
    assert len(service.send_text(binding_id, "你好")) == 1 and "context_token" not in fake.sends[0]
    fake.updates += [{"msgs": [inbound(1, "帮助")]}]
    world["poller"].poll_once(binding_id)
    fake.sends.clear()
    fake.stale_with_token = True
    ids = service.send_text(binding_id, "a" * 2000 + "b" * 2000 + "c")
    assert len(ids) == 3
    sent = [m for m in fake.sends if "context_token" not in m]
    assert [m["item_list"][0]["text_item"]["text"][0] for m in sent] == ["a", "b", "c"] and len(
        fake.sends
    ) == 6
    out = [
        r for r in store.messages(binding_id) if r["direction"] == "out" and r["client_id"] in ids
    ]
    assert all(r["status"] == "sent" and r["sent_tokenless"] for r in out) and [
        r["text"][0] for r in out
    ] == ["a", "b", "c"]

    class Failing(ILinkClient):
        def sendmessage(self, *a: Any, **k: Any) -> str:  # noqa: ARG002
            from agent_platform_api.channels.wechat_clawbot.client import ClawbotError

            raise ClawbotError("clawbot_error_9")

    failing = ClawbotService(store, lambda: Failing(fake.origin, test_origin=fake.origin))
    with pytest.raises(ChannelError):
        failing.send_text(binding_id, "x")
    last = [r for r in store.messages(binding_id) if r["direction"] == "out"][-1]
    assert last["status"] == "failed" and last["error_code"] == "clawbot_error_9"


def test_pause_backoff_state_and_thread_lifecycle(world: dict[str, Any]) -> None:
    fake: FakeILink = world["fake"]
    store: ClawbotStore = world["store"]
    poller: ClawbotPoller = world["poller"]
    binding_id = bind(world)
    fake.updates += [{"ret": -14}]
    assert poller.poll_once(binding_id) is None
    state = store.state(binding_id)
    assert state["paused_until"] is not None and state["last_error_code"] == "clawbot_paused"
    before = len(fake.paths("getupdates"))
    assert (
        poller.poll_once(binding_id) is None and len(fake.paths("getupdates")) == before
    )  # paused: no call
    with psycopg.connect(world["dsn"]) as c:
        c.execute("UPDATE platform_channel_wechat.poll_state SET paused_until = NULL")
    fake.updates += [{"ret": 5, "errmsg": "boom"}]
    from agent_platform_api.channels.wechat_clawbot.client import ClawbotError

    with pytest.raises(ClawbotError):
        poller.poll_once(binding_id)
    assert store.state(binding_id)["last_error_code"] == "clawbot_error_5"
    # a started binding keeps polling until it is unbound
    poller.start_binding(binding_id)
    for _ in range(100):
        if poller.running() == {binding_id} and len(fake.paths("getupdates")) > before + 2:
            break
        time.sleep(0.05)
    assert poller.running() == {binding_id}
    world["service"].on_unbound = poller.stop_binding
    world["service"].unbind(world["users"][0])
    for _ in range(100):
        if not poller.running():
            break
        time.sleep(0.05)
    assert not poller.running() and len(fake.paths("notifystop")) == 1
    assert store.binding(binding_id).state == "unbound"  # type: ignore[union-attr]
    assert store.state(binding_id)["has_context"] is False
    with pytest.raises(ChannelError):
        world["service"].unbind(world["users"][0])
    assert poller.poll_once(binding_id) is None


def test_reconcile_starts_active_bindings_and_stops_removed_ones(world: dict[str, Any]) -> None:
    poller: ClawbotPoller = world["poller"]
    first = bind(world, 0)
    second = bind(world, 1, ilink_bot_id="other-bot@im.bot", ilink_user_id="another-wechat-user")
    poller.reconcile()
    assert poller.running() == {first, second}
    world["store"].unbind(second)
    poller.reconcile()
    time.sleep(0.2)
    assert poller.running() == {first}
    poller.stop()
    assert not poller.running()


def test_down_migration_refuses_while_rows_exist(world: dict[str, Any]) -> None:
    bind(world)
    with (
        psycopg.connect(world["dsn"]) as c,
        pytest.raises(psycopg.Error, match="wechat clawbot rows exist"),
    ):
        c.execute(DOWN)
    with psycopg.connect(world["dsn"], autocommit=True) as c:
        c.execute(
            "TRUNCATE platform_channel_wechat.messages, platform_channel_wechat.poll_state, platform_channel_wechat.login_attempts, platform_channel_wechat.bindings CASCADE"
        )
        c.execute("DROP TABLE platform_channel_wechat.conversations")
        c.execute(
            "ALTER TABLE platform_channel_wechat.login_attempts DROP COLUMN enrollment_link_id; DROP TABLE platform_channel_wechat.enrollment_links"
        )
        c.execute(DOWN)
        assert c.execute("SELECT to_regclass('platform_channel_wechat.bindings')").fetchone() == (
            None,
        )
        c.execute(UP)


def test_bridge_rows_and_message_links(world: dict[str, Any]) -> None:
    store: ClawbotStore = world["store"]
    binding_id = bind(world)
    agent, conversation, offer = UUID(int=7), uuid4(), uuid4()
    assert store.bridge(binding_id, agent) is None
    store.save_bridge(binding_id, agent, conversation, f"wechat:{binding_id}:{agent}:1")
    store.set_pending_offer(binding_id, agent, offer)
    assert store.bridge(binding_id, agent) == {
        "conversation_id": conversation,
        "key": f"wechat:{binding_id}:{agent}:1",
        "pending_offer_id": offer,
    }
    renewed = uuid4()
    store.save_bridge(
        binding_id, agent, renewed, f"wechat:{binding_id}:{agent}:2"
    )  # a new conversation clears the pending offer
    assert store.bridge(binding_id, agent) == {
        "conversation_id": renewed,
        "key": f"wechat:{binding_id}:{agent}:2",
        "pending_offer_id": None,
    }
    message = store.add_inbound(binding_id, "m1", "text", "你好", "received")
    assert message is not None
    turn = uuid4()
    store.link_message(message, renewed, turn)
    with psycopg.connect(world["dsn"]) as c:
        assert c.execute(
            "SELECT conversation_id, turn_id FROM platform_channel_wechat.messages WHERE id = %s",
            (message,),
        ).fetchone() == (renewed, turn)


def test_the_bridge_answers_through_the_fake_ilink_and_audits_the_link(
    world: dict[str, Any],
) -> None:
    from test_wechat_clawbot_bridge import AGENT, FakePorts

    from agent_platform_api.channels.wechat_clawbot import bridge as b

    fake: FakeILink = world["fake"]
    store: ClawbotStore = world["store"]
    binding_id = bind(world)
    store.set_agent(binding_id, AGENT)
    ports = FakePorts()
    ports.items = [{"kind": "text", "text": "**好的**，已记录。"}]
    handler = b.BridgeHandler(store, ports, sleep=lambda _s: None, interval=0)
    poller = ClawbotPoller(
        store, world["service"], lambda: ILinkClient(fake.origin, test_origin=fake.origin), handler
    )
    fake.updates += [
        {
            "get_updates_buf": "c1",
            "msgs": [inbound(11, "帮我报修"), inbound(12, "智能体列表", context="ctx-2")],
        }
    ]
    assert poller.poll_once(binding_id) == 2
    texts = [m["item_list"][0]["text_item"]["text"] for m in fake.sends]
    assert texts == ["好的，已记录。", "可对接的智能体：\n1. 报修助手\n2. 问数助手"]
    assert fake.sends[0]["context_token"] == CONTEXT and fake.sends[1]["context_token"] == "ctx-2"
    row = store.bridge(binding_id, AGENT)
    assert row is not None and row["key"] == f"wechat:{binding_id}:{AGENT}:1"
    with psycopg.connect(world["dsn"]) as c:
        linked = c.execute(
            "SELECT external_message_id, conversation_id IS NOT NULL, turn_id IS NOT NULL FROM platform_channel_wechat.messages WHERE direction = 'in' ORDER BY external_message_id"
        ).fetchall()
    assert linked == [
        ("11", True, True),
        ("12", False, False),
    ]  # only the bridged message is linked
    # the owner is disabled: refused with the fixed text, nothing reaches the agent
    ports.enabled = False
    sent_before = len(ports.sent)
    fake.updates += [{"msgs": [inbound(13, "你好")]}]
    poller.poll_once(binding_id)
    assert (
        fake.sends[-1]["item_list"][0]["text_item"]["text"] == b.DISABLED
        and len(ports.sent) == sent_before
    )


def test_migration_0146_relaxes_the_channel_checks_and_refuses_to_go_down_with_rows(
    world: dict[str, Any],
) -> None:
    dsn = world["dsn"]
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute(
            "DROP TABLE platform_channel_wechat.conversations; ALTER TABLE platform_channel_wechat.messages DROP COLUMN conversation_id, DROP COLUMN turn_id"
        )
        c.execute(
            "CREATE SCHEMA platform_conversation; CREATE SCHEMA platform_release;"
            "CREATE TABLE platform_conversation.heads (id uuid PRIMARY KEY, channel text NOT NULL CONSTRAINT heads_channel_check CHECK (channel IN ('web','h5')));"
            "CREATE TABLE platform_release.channel (id uuid PRIMARY KEY, kind text NOT NULL CONSTRAINT channel_kind_check CHECK (kind IN ('web','h5','wecom','feishu','api')))"
        )
        try:
            with pytest.raises(psycopg.errors.CheckViolation):
                c.execute(
                    "INSERT INTO platform_conversation.heads VALUES (gen_random_uuid(), 'wechat')"
                )
            c.execute(UP_0146)
            c.execute(
                "INSERT INTO platform_conversation.heads VALUES (gen_random_uuid(), 'wechat')"
            )
            c.execute("INSERT INTO platform_release.channel VALUES (gen_random_uuid(), 'wechat')")
            with pytest.raises(psycopg.errors.CheckViolation):
                c.execute("INSERT INTO platform_release.channel VALUES (gen_random_uuid(), 'sms')")
            with pytest.raises(psycopg.Error, match="wechat channel rows exist"):
                c.execute(DOWN_0146)
            c.execute(
                "DELETE FROM platform_conversation.heads; DELETE FROM platform_release.channel"
            )
            c.execute(DOWN_0146)
            with pytest.raises(psycopg.errors.CheckViolation):
                c.execute(
                    "INSERT INTO platform_conversation.heads VALUES (gen_random_uuid(), 'wechat')"
                )
            assert c.execute(
                "SELECT to_regclass('platform_channel_wechat.conversations')"
            ).fetchone() == (None,)
            c.execute(BRIDGE_ONLY)
        finally:
            c.execute(
                "DROP SCHEMA IF EXISTS platform_conversation CASCADE; DROP SCHEMA IF EXISTS platform_release CASCADE"
            )


def reason_of(world: dict[str, Any], binding: UUID) -> tuple[str, str | None]:
    with psycopg.connect(world["dsn"]) as c:
        row = c.execute(
            "SELECT state, unbound_reason FROM platform_channel_wechat.bindings WHERE id = %s",
            (binding,),
        ).fetchone()
    assert row is not None
    return row[0], row[1]


def test_binding_a_wechat_to_another_account_retires_the_old_account_binding(
    world: dict[str, Any],
) -> None:
    fake: FakeILink = world["fake"]
    first = bind(world, 0)
    second = bind(world, 1, ilink_bot_id="bot-second@im.bot")
    assert reason_of(world, first) == ("unbound", "rebound")
    assert reason_of(world, second) == ("active", None)
    assert world["store"].active_ids() == [second]
    assert ("unbound", first) in world["events"] and ("bound", second) in world["events"]
    assert len(fake.paths("notifystop")) == 1  # the old session was told to stop (best effort)
    assert world["store"].credentials(second) is not None


def test_a_failing_notifystop_still_retires_the_old_binding_and_keeps_the_new_one(
    world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    first = bind(world, 0)

    class Dead(ILinkClient):
        def notifystop(self, credentials: Any) -> None:
            raise ClawbotError("clawbot_session_paused", "paused")

    fake: FakeILink = world["fake"]
    service: ClawbotService = world["service"]
    monkeypatch.setattr(service, "_client", lambda: Dead(fake.origin, test_origin=fake.origin))
    second = bind(world, 1, ilink_bot_id="bot-second@im.bot")
    assert reason_of(world, first) == ("unbound", "rebound")
    assert reason_of(world, second)[0] == "active"
    # even a credential lookup that fails does not stop the retirement
    third_first = bind(world, 0, ilink_bot_id="bot-third@im.bot")
    monkeypatch.setattr(
        world["store"], "credentials", lambda _i: (_ for _ in ()).throw(ChannelError("x", 409))
    )
    world["service"].retire_other_accounts(third_first)
    assert reason_of(world, second) == ("unbound", "rebound")


def test_the_same_person_or_another_wechat_retires_nothing_extra(world: dict[str, Any]) -> None:
    first = bind(world, 0)
    other_wechat = bind(world, 1, ilink_bot_id="bot-b@im.bot", ilink_user_id="another-wechat-user")
    assert reason_of(world, first) == ("active", None)
    assert reason_of(world, other_wechat) == ("active", None)
    again = bind(world, 0, ilink_bot_id="bot-c@im.bot")  # the same person rebinding: existing rule
    assert reason_of(world, first)[0] == "unbound" and reason_of(world, first)[1] is None
    assert reason_of(world, again)[0] == "active"


def test_reconcile_retires_the_older_binding_that_a_newer_account_replaced(
    world: dict[str, Any],
) -> None:
    first = bind(world, 0)
    second = bind(world, 1, ilink_bot_id="bot-second@im.bot")
    with psycopg.connect(world["dsn"], autocommit=True) as c:  # the state before this rule existed
        c.execute(
            "UPDATE platform_channel_wechat.bindings SET state = 'active', unbound_at = NULL, "
            "unbound_reason = NULL WHERE id = %s",
            (first,),
        )
    assert sorted(world["store"].active_ids()) == sorted([first, second])
    world["poller"].reconcile()
    assert reason_of(world, first) == ("unbound", "rebound")
    assert reason_of(world, second) == ("active", None)
    before = list(world["events"])
    world["poller"].reconcile()
    world["service"].retire_superseded()
    assert world["events"] == before
    assert world["store"].superseded_ids() == []


def test_the_old_account_sees_a_rebound_notice_until_it_binds_again(world: dict[str, Any]) -> None:
    first_user, second_user = world["users"]
    service: ClawbotService = world["service"]
    bind(world, 0)
    assert "notice" not in service.binding_status(first_user)
    bind(world, 1, ilink_bot_id="bot-second@im.bot")
    status = service.binding_status(first_user)
    assert status["state"] == "none" and status["notice"]["kind"] == "rebound"
    assert datetime.fromisoformat(status["notice"]["at"]).tzinfo is not None
    assert "notice" not in service.binding_status(
        second_user
    )  # the new owner sees a normal binding
    assert service.binding_status(second_user)["state"] == "active"
    bind(world, 0, ilink_bot_id="bot-third@im.bot")  # takes it back
    assert service.binding_status(first_user)["state"] == "active"
    assert service.binding_status(second_user)["notice"]["kind"] == "rebound"


def test_a_user_unbind_shows_no_notice_and_records_the_reason(world: dict[str, Any]) -> None:
    user = world["users"][0]
    binding = bind(world, 0)
    world["service"].unbind(user)
    assert reason_of(world, binding) == ("unbound", "user")
    assert world["service"].binding_status(user) == {"state": "none"}
