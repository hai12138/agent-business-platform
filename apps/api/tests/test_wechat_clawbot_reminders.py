# ruff: noqa: E501, F811
"""Pushing inbox reminders to WeChat: delivery, pending summary, retries and keepalive."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from test_reminders_postgres import STUBS, UP_0104, UP_0147
from test_wechat_clawbot_postgres import (  # noqa: F401  (fixtures)
    CONTEXT,
    FakeILink,
    bind,
    database,
    fake,
    inbound,
    world,
)

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.channels.wechat_clawbot.client import ILinkClient
from agent_platform_api.channels.wechat_clawbot.delivery import (
    KEEPALIVE_TEXT,
    ReminderDelivery,
    summary_text,
)
from agent_platform_api.channels.wechat_clawbot.poller import ClawbotPoller, DefaultInboundHandler

BASE = "https://p.example"


class Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def rworld(world: dict[str, Any]) -> Iterator[dict[str, Any]]:  # noqa: F811
    dsn = world["dsn"]
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute(STUBS)
        c.execute(UP_0104)
        c.execute(
            UP_0147.replace(
                "ALTER TABLE platform_channel_wechat.messages ADD COLUMN purpose text NULL;", ""
            )
        )
    clock = Clock()
    delivery = ReminderDelivery(world["store"], world["service"], BASE, clock=clock)
    world.update(delivery=delivery, clock=clock)
    try:
        yield world
    finally:
        world["poller"].stop()
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute(
                "DROP SCHEMA IF EXISTS platform_channel_wechat CASCADE; DROP SCHEMA IF EXISTS platform_runtime CASCADE; DROP SCHEMA IF EXISTS platform_business CASCADE"
            )


def notify(
    w: dict[str, Any],
    user: UUID,
    message: str = "【新待办】报修·审批，请及时处理",
    kind: str = "task_assigned",
    created: datetime | None = None,
) -> UUID:
    identifier, task, instance, version = uuid4(), uuid4(), uuid4(), uuid4()
    with psycopg.connect(w["dsn"], autocommit=True) as c:
        c.execute("INSERT INTO platform_business.versions VALUES (%s, '{}')", (version,))
        c.execute(
            "INSERT INTO platform_runtime.instances VALUES (%s, NULL, %s)", (instance, version)
        )
        c.execute(
            "INSERT INTO platform_runtime.human_tasks (id, instance_id, node_id, state, created_at, updated_at) VALUES (%s,%s,'n','assigned',now(),now())",
            (task, instance),
        )
        c.execute(
            "INSERT INTO platform_runtime.node_notifications (id, task_id, terminal_revision, recipient_id, instance_id, business_name, node_name, message, created_at, kind) VALUES (%s,%s,1,%s,%s,'b','n',%s,%s,%s)",
            (identifier, task, user, instance, message, created or datetime.now(UTC), kind),
        )
    return identifier


def delivery_row(w: dict[str, Any], notification: UUID) -> dict[str, Any] | None:
    with psycopg.connect(w["dsn"]) as c:
        row = c.execute(
            "SELECT status, attempts, last_error_code, sent_tokenless FROM platform_channel_wechat.reminder_deliveries WHERE notification_id = %s",
            (notification,),
        ).fetchone()
    return (
        None
        if row is None
        else {"status": row[0], "attempts": row[1], "code": row[2], "tokenless": row[3]}
    )


def texts(fake: FakeILink) -> list[str]:
    return [m["item_list"][0]["text_item"]["text"] for m in fake.sends]


def test_a_new_reminder_is_pushed_once_with_the_link_and_only_for_bound_people(
    rworld: dict[str, Any],
) -> None:
    fake: FakeILink = rworld["fake"]
    delivery: ReminderDelivery = rworld["delivery"]
    before = notify(
        rworld, rworld["users"][0], created=datetime.now(UTC) - timedelta(hours=1)
    )  # before the binding
    binding_id = bind(rworld)
    stranger = notify(rworld, rworld["users"][1])  # no binding: nothing is recorded
    first = notify(rworld, rworld["users"][0])
    assert delivery.deliver_cycle() == 1
    assert texts(fake) == [f"【新待办】报修·审批，请及时处理\n查看：{BASE}/h5"]
    assert delivery_row(rworld, first) == {
        "status": "sent",
        "attempts": 1,
        "code": None,
        "tokenless": True,
    }  # no context token yet
    assert delivery_row(rworld, stranger) is None and delivery_row(rworld, before) is None
    assert delivery.deliver_cycle() == 0 and len(fake.sends) == 1  # never twice
    out = [m for m in rworld["store"].messages(binding_id) if m["direction"] == "out"]
    assert len(out) == 1


def test_stale_even_without_a_token_is_pending_and_the_next_message_flushes_one_summary(
    rworld: dict[str, Any],
) -> None:
    fake: FakeILink = rworld["fake"]
    delivery: ReminderDelivery = rworld["delivery"]
    binding_id = bind(rworld)
    fake.updates += [{"msgs": [inbound(1, "你好", context="ctx-1")]}]
    rworld["poller"].poll_once(binding_id)
    fake.sends.clear()
    fake.stale_always = True
    ids = [notify(rworld, rworld["users"][0], f"提醒{i}") for i in range(2)]
    assert delivery.deliver_cycle() == 0
    assert [delivery_row(rworld, i)["status"] for i in ids] == ["pending", "pending"]  # type: ignore[index]
    assert len(fake.sends) == 4  # each tried with the token, then once without
    fake.sends.clear()
    assert delivery.deliver_cycle() == 0 and fake.sends == []  # pending is not retried
    fake.stale_always = False
    poller = ClawbotPoller(
        rworld["store"],
        rworld["service"],
        lambda: ILinkClient(fake.origin, test_origin=fake.origin),
        DefaultInboundHandler(rworld["store"], rworld["names"].get),
        delivery=delivery,
    )
    fake.updates += [
        {"msgs": [inbound(2, "帮助", context="ctx-2")]},
        {"msgs": [inbound(3, "帮助", context="ctx-3")]},
    ]
    poller.poll_once(binding_id)
    sent = texts(fake)
    assert sent[0] == "你有 2 条未送达的提醒：\n1. 提醒0\n2. 提醒1" and sent[1].startswith(
        "可用指令"
    )  # summary first, then the bridge reply
    assert [delivery_row(rworld, i)["status"] for i in ids] == ["sent", "sent"]  # type: ignore[index]
    poller.poll_once(binding_id)
    assert len(texts(fake)) == 3  # no second summary


def test_rate_limits_retry_with_backoff_and_stop_after_three_attempts(
    rworld: dict[str, Any],
) -> None:
    fake: FakeILink = rworld["fake"]
    delivery: ReminderDelivery = rworld["delivery"]
    clock: Clock = rworld["clock"]
    bind(rworld)
    fake.rate_limited = True
    notification = notify(rworld, rworld["users"][0])
    delivery.deliver_cycle()
    assert delivery_row(rworld, notification) == {
        "status": "retry",
        "attempts": 1,
        "code": "clawbot_rate_limited",
        "tokenless": False,
    }
    assert delivery.deliver_cycle() == 0 and len(fake.sends) == 1  # backoff: not yet due
    clock.now += timedelta(seconds=61)
    delivery.deliver_cycle()
    assert delivery_row(rworld, notification)["attempts"] == 2  # type: ignore[index]
    clock.now += timedelta(seconds=121)
    delivery.deliver_cycle()
    assert delivery_row(rworld, notification) == {
        "status": "failed",
        "attempts": 3,
        "code": "clawbot_rate_limited",
        "tokenless": False,
    }
    clock.now += timedelta(days=1)
    delivery.deliver_cycle()
    assert len(fake.sends) == 3  # capped


def test_keepalive_once_per_context_window_for_people_who_get_reminders(
    rworld: dict[str, Any],
) -> None:
    fake: FakeILink = rworld["fake"]
    delivery: ReminderDelivery = rworld["delivery"]
    store = rworld["store"]
    binding_id = bind(rworld)
    fake.updates += [{"msgs": [inbound(1, "你好")]}]
    rworld["poller"].poll_once(binding_id)

    def age(hours: float) -> None:
        with psycopg.connect(rworld["dsn"], autocommit=True) as c:
            c.execute(
                "UPDATE platform_channel_wechat.poll_state SET context_at = now() - make_interval(secs => %s)",
                (hours * 3600,),
            )

    age(23)
    assert delivery.keepalive_cycle() == 0  # no reminder received lately
    notify(rworld, rworld["users"][0])
    delivery.deliver_cycle()
    fake.sends.clear()
    age(21)
    assert delivery.keepalive_cycle() == 0  # still fresh
    age(25)
    assert delivery.keepalive_cycle() == 0  # the window has passed
    age(23)
    assert delivery.keepalive_cycle() == 1 and texts(fake) == [KEEPALIVE_TEXT]
    assert delivery.keepalive_cycle() == 0  # once per window
    out = [m for m in store.messages(binding_id) if m["text"] == KEEPALIVE_TEXT]
    assert len(out) == 1 and out[0]["direction"] == "out" and out[0]["status"] == "sent"
    with psycopg.connect(rworld["dsn"]) as c:
        assert c.execute(
            "SELECT purpose FROM platform_channel_wechat.messages WHERE text = %s",
            (KEEPALIVE_TEXT,),
        ).fetchone() == ("keepalive",)
    fake.updates += [{"msgs": [inbound(2, "我在")]}]
    rworld["poller"].poll_once(binding_id)  # a new context window
    age(22.5)
    assert delivery.keepalive_cycle() == 1


def test_the_summary_lists_ten_and_counts_the_rest() -> None:
    text = summary_text([f"m{i}" for i in range(13)])
    assert (
        text.startswith("你有 13 条未送达的提醒：\n1. m0\n")
        and "10. m9" in text
        and "11. m10" not in text
        and text.endswith("…等 13 条")
    )
    assert summary_text(["a"]) == "你有 1 条未送达的提醒：\n1. a"


def test_the_inbox_shows_the_kind_and_the_wechat_state_of_the_viewers_own_rows(
    rworld: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent_platform_api.runtime import node_notifications_api as api

    fake: FakeILink = rworld["fake"]
    bind(rworld)
    sent, other = (
        notify(rworld, rworld["users"][0], kind="task_overdue", message="【已超时】x"),
        notify(rworld, rworld["users"][1]),
    )
    rworld["delivery"].deliver_cycle()
    monkeypatch.setenv("PLATFORM_DATABASE_URL", rworld["dsn"])
    mine = json.loads(
        bytes(api.list_node_notifications(Subject(rworld["users"][0], SubjectKind.HUMAN)).body)
    )["items"]
    assert [(i["kind"], i["wechat"]) for i in mine] == [("task_overdue", "sent")]
    theirs = json.loads(
        bytes(api.list_node_notifications(Subject(rworld["users"][1], SubjectKind.HUMAN)).body)
    )["items"]
    assert [(i["id"], i["kind"], i["wechat"]) for i in theirs] == [
        (str(other), "task_assigned", None)
    ] and sent != other
    assert len(fake.sends) == 1


def test_inbox_rows_of_admin_test_instances_are_never_pushed(rworld: dict[str, Any]) -> None:
    fake: FakeILink = rworld["fake"]
    bind(rworld)
    test_row, normal = (
        notify(rworld, rworld["users"][0], "测试数据"),
        notify(rworld, rworld["users"][0], "真实提醒"),
    )
    with psycopg.connect(rworld["dsn"], autocommit=True) as c:
        c.execute(
            "UPDATE platform_runtime.instances SET source = 'admin_test' WHERE id = (SELECT instance_id FROM platform_runtime.node_notifications WHERE id = %s)",
            (test_row,),
        )
    rworld["delivery"].deliver_cycle()
    assert [t.split("\n")[0] for t in texts(fake)] == ["真实提醒"]
    assert delivery_row(rworld, test_row) is None and delivery_row(rworld, normal) is not None
