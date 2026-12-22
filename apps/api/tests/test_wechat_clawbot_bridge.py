# ruff: noqa: E501
"""The WeChat bridge: control commands, conversation reuse, replies, offers, confirmation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.channels.wechat_clawbot import bridge as b
from agent_platform_api.channels.wechat_clawbot.domain import Binding, InboundMessage
from agent_platform_api.channels.wechat_clawbot.texts import (
    MAX_OFFER_FIELDS,
    offer_message,
    offer_needs_web,
    plain_text,
)

USER, AGENT, OTHER_AGENT = uuid4(), uuid4(), uuid4()


def test_markdown_becomes_plain_text() -> None:
    source = "# 标题\n\n这是**加粗**和__另一种__，`代码`。\n[官网](https://a.example/x) 与 ![图](https://a.example/i.png)\n\n| 区域 | 数量 |\n| --- | ---: |\n| 华东 | 3 |\n| 华北 | 5 |\n\n```\nraw\n```\n后续"
    text = plain_text(source)
    assert "#" not in text and "**" not in text and "__" not in text and "`" not in text
    assert "标题" in text and "加粗" in text and "代码" in text
    assert "官网（https://a.example/x）" in text and "图（https://a.example/i.png）" in text
    assert "区域：华东；数量：3" in text.split("\n") and "区域：华北；数量：5" in text.split("\n")
    assert "|" not in text and "---" not in text and "后续" in text


def test_offer_message_and_the_web_rule() -> None:
    fields = {"a": "报修", "b": None, "c": "x" * 500}
    display = {
        "a": {"label": "事项", "file_name": None},
        "b": {"label": "备注", "file_name": None},
        "c": {"label": "说明", "file_name": None},
    }
    lines = offer_message("发起报修", fields, display).split("\n")
    assert (
        lines[0] == "待确认：发起报修" and lines[1] == "事项：报修" and lines[2] == "备注：（未填）"
    )
    assert (
        len(lines[3]) == len("说明：") + 200 and lines[-1] == "回复「确认」执行，回复「取消」放弃。"
    )
    assert not offer_needs_web(fields, display)
    many = {str(i): "v" for i in range(MAX_OFFER_FIELDS + 1)}
    assert offer_needs_web(many, {})
    assert not offer_needs_web({str(i): "v" for i in range(MAX_OFFER_FIELDS)}, {})
    assert offer_needs_web({"f": "id"}, {"f": {"label": "附件", "file_name": "合同.pdf"}})
    assert "合同.pdf" in offer_message(
        "x", {"f": "id"}, {"f": {"label": "附件", "file_name": "合同.pdf"}}
    )


@dataclass
class FakeStore:
    binding_row: Binding
    bridges: dict[tuple[UUID, UUID], dict[str, Any]] = field(default_factory=dict)
    linked: list[tuple[UUID, UUID, UUID | None]] = field(default_factory=list)

    def binding(self, binding_id: UUID) -> Binding | None:
        return self.binding_row

    def set_agent(self, binding_id: UUID, agent_id: UUID | None) -> None:
        self.binding_row = Binding(**{**self.binding_row.__dict__, "current_agent_id": agent_id})

    def bridge(self, binding_id: UUID, agent_id: UUID) -> dict[str, Any] | None:
        return self.bridges.get((binding_id, agent_id))

    def save_bridge(
        self, binding_id: UUID, agent_id: UUID, conversation_id: UUID, key: str
    ) -> None:
        self.bridges[(binding_id, agent_id)] = {
            "conversation_id": conversation_id,
            "key": key,
            "pending_offer_id": None,
        }

    def set_pending_offer(self, binding_id: UUID, agent_id: UUID, offer_id: UUID | None) -> None:
        self.bridges[(binding_id, agent_id)]["pending_offer_id"] = offer_id

    def link_message(self, message_id: UUID, conversation_id: UUID, turn_id: UUID | None) -> None:
        self.linked.append((message_id, conversation_id, turn_id))


class FakePorts:
    """Shaped like PlatformPorts; records every call."""

    def __init__(self) -> None:
        self.enabled = True
        self.summary: list[tuple[str, str]] = []
        self.selectable = [(AGENT, "报修助手"), (OTHER_AGENT, "问数助手")]
        self.denied = False
        self.conversations: dict[UUID, SimpleNamespace] = {}
        self.opened: list[str] = []
        self.sent: list[tuple[UUID, str, int, str]] = []
        self.turn_script = ["completed"]
        self.items: list[dict[str, Any]] = [{"kind": "text", "text": "**好的**，已记录。"}]
        self.offers: dict[UUID, SimpleNamespace] = {}
        self.display: dict[str, dict[str, str | None]] = {}
        self.confirms: list[tuple[str, int, str]] = []
        self.receipt_states = ["pending", "succeeded"]
        self.confirm_error: Exception | None = None

    def owner_enabled(self, user_id: UUID) -> bool:
        return self.enabled

    def agents(self, subject: Subject) -> list[tuple[UUID, str]]:
        return list(self.selectable)

    def open_conversation(self, agent_id: UUID, key: str, subject: Subject) -> Any:
        if self.denied or agent_id not in {a for a, _ in self.selectable}:
            raise AccessDeniedError()
        self.opened.append(key)
        conversation = SimpleNamespace(id=uuid4(), status="active", revision=3)
        self.conversations[conversation.id] = conversation
        return conversation

    def conversation(self, conversation_id: UUID, subject: Subject) -> Any:
        if self.denied:
            raise AccessDeniedError()
        return self.conversations[conversation_id]

    def send(
        self, conversation_id: UUID, text: str, revision: int, key: str, subject: Subject
    ) -> Any:
        self.sent.append((conversation_id, text, revision, key))
        return SimpleNamespace(id=uuid4(), status="accepted")

    def turn(self, conversation_id: UUID, turn_id: UUID, subject: Subject) -> Any:
        return SimpleNamespace(
            id=turn_id, status=self.turn_script.pop(0) if self.turn_script else "completed"
        )

    def session(self, conversation_id: UUID, turn_id: UUID, subject: Subject) -> dict[str, Any]:
        return {"is_session": True, "items": self.items}

    def offer(self, offer_id: UUID, subject: Subject) -> Any:
        return self.offers[offer_id]

    def offer_display(self, offer_id: UUID, subject: Subject) -> dict[str, dict[str, str | None]]:
        return self.display

    def offer_summary(self, offer_id: UUID, subject: Subject) -> list[tuple[str, str]]:
        return list(self.summary)

    def confirm(self, offer: Any, revision: int, key: str, subject: Subject) -> Any:
        if self.confirm_error is not None:
            raise self.confirm_error
        self.confirms.append((offer.integrity_hash, revision, key))
        return SimpleNamespace(id=uuid4())

    def receipt(self, invocation_id: UUID, subject: Subject) -> Any:
        state = (
            self.receipt_states.pop(0) if len(self.receipt_states) > 1 else self.receipt_states[0]
        )
        if state == "missing":
            raise AgentError("action_execution_not_found")
        return SimpleNamespace(result=SimpleNamespace(state=state))


class World:
    def __init__(self, agent: UUID | None = AGENT, base: str | None = "https://p.example") -> None:
        now = datetime.now(UTC)
        self.binding = Binding(
            uuid4(), USER, "bot", "wx", "https://x.weixin.qq.com", agent, "active", now
        )
        self.store = FakeStore(self.binding)
        self.ports = FakePorts()
        self.clock_value = 0.0
        self.handler = b.BridgeHandler(
            self.store,  # type: ignore[arg-type]
            self.ports,
            public_base_url=base,
            sleep=self._sleep,
            clock=lambda: self.clock_value,
            turn_timeout=10,
            receipt_timeout=10,
            interval=1,
        )
        self.counter = 0

    def _sleep(self, seconds: float) -> None:
        self.clock_value += seconds

    def say(self, text: str, kind: str = "text") -> str | None:
        self.counter += 1
        message = InboundMessage(uuid4(), f"m{self.counter}", kind, text, datetime.now(UTC))
        return self.handler.handle(self.store.binding_row, message)


def test_control_commands_never_reach_the_agent() -> None:
    w = World(agent=None)
    assert w.say("帮助") == b.HELP
    assert w.say("当前智能体") == b.NO_AGENT
    assert w.say("智能体列表") == "可对接的智能体：\n1. 报修助手\n2. 问数助手"
    assert (
        w.say("切换 2") == "已切换到：问数助手"
        and w.store.binding_row.current_agent_id == OTHER_AGENT
    )
    assert w.say("切换 报修助手") == "已切换到：报修助手" and w.say("当前智能体") == "报修助手"
    assert (
        w.say("切换 不存在") == b.NOT_SELECTABLE
        and w.say("切换 9") == b.NOT_SELECTABLE
        and w.say("切换") == b.NOT_SELECTABLE
    )
    assert w.ports.sent == [] and w.ports.opened == []
    assert World(agent=None).say("你好") == b.NO_AGENT


def test_disabled_owner_and_non_text_are_refused_first() -> None:
    w = World()
    w.ports.enabled = False
    assert w.say("帮助") == b.DISABLED and w.ports.sent == []
    w.ports.enabled = True
    assert w.say("", kind="image") == b.TEXT_ONLY and w.say("   ") is None
    assert w.say("转写的话", kind="voice") == "好的，已记录。"


def test_a_message_reaches_the_agent_through_one_reused_conversation() -> None:
    w = World()
    w.ports.turn_script = ["routing", "routing", "completed"]
    assert w.say("你好") == "好的，已记录。"
    assert len(w.ports.opened) == 1 and w.ports.opened[0] == f"wechat:{w.binding.id}:{AGENT}:1"
    conversation_id, text, revision, key = w.ports.sent[0]
    assert (text, revision, key) == ("你好", 3, "wechat-in:m1") and w.store.linked[0][
        1
    ] == conversation_id
    w.say("再问一次")
    assert len(w.ports.opened) == 1 and len(w.ports.sent) == 2  # same conversation
    w.ports.conversations[conversation_id].status = "archived"
    w.say("第三次")
    assert (
        w.ports.opened[-1] == f"wechat:{w.binding.id}:{AGENT}:2"
        and w.ports.sent[-1][0] != conversation_id
    )


def test_failed_cancelled_and_slow_turns_get_fixed_texts() -> None:
    w = World()
    w.ports.turn_script = ["failed"]
    assert w.say("a") == b.FAILED
    w.ports.turn_script = ["cancelled"]
    assert w.say("b") == b.FAILED
    w.ports.turn_script = ["routing"] * 100
    assert w.say("c") == b.TIMEOUT
    w.ports.turn_script = ["completed"]
    w.ports.items = []
    assert w.say("d") == "（智能体没有给出文字回复）"


def test_lost_authority_gets_the_permission_text() -> None:
    w = World()
    w.ports.denied = True
    assert w.say("你好") == b.NO_PERMISSION
    w.ports.denied = False
    w.ports.selectable = [(OTHER_AGENT, "问数助手")]
    assert w.say("你好") == b.NO_PERMISSION  # the current agent is no longer openable
    assert w.say("切换 报修助手") == b.NOT_SELECTABLE  # a foreign agent cannot be selected


def offer_world(
    fields: dict[str, Any] | None = None, display: dict[str, dict[str, str | None]] | None = None
) -> tuple[World, UUID]:
    w = World()
    offer_id = uuid4()
    w.ports.offers[offer_id] = SimpleNamespace(
        id=offer_id, integrity_hash="a" * 64, conversation_id=uuid4(), turn_id=uuid4(),
        request=SimpleNamespace(fields=fields if fields is not None else {"f1": "报修", "f2": "3号楼"}),
    )  # fmt: skip
    w.ports.display = (
        display
        if display is not None
        else {
            "f1": {"label": "事项", "file_name": None},
            "f2": {"label": "地点", "file_name": None},
        }
    )
    w.ports.items = [
        {"kind": "text", "text": "我准备好了。"},
        {
            "kind": "tool",
            "offer_id": str(offer_id),
            "offer_state": "pending_confirmation",
            "capability_name": "发起报修",
        },
    ]
    return w, offer_id


def test_a_pending_offer_is_shown_and_confirmed_by_the_exact_word() -> None:
    w, offer_id = offer_world()
    reply = w.say("帮我报修") or ""
    assert (
        reply.startswith("我准备好了。")
        and "待确认：发起报修\n事项：报修\n地点：3号楼\n回复「确认」执行，回复「取消」放弃。"
        in reply
    )
    assert w.store.bridges[(w.binding.id, AGENT)]["pending_offer_id"] == offer_id
    offer = w.ports.offers[offer_id]
    w.ports.conversations[next(iter(w.ports.conversations))].revision = 7
    offer.conversation_id = next(iter(w.ports.conversations))
    w.ports.items = [{"kind": "tool", "offer_id": str(offer_id), "capability_name": "发起报修"}]
    assert w.say("确认") == "已执行：发起报修"
    assert w.ports.confirms == [("a" * 64, 7, "wechat-confirm:m2")]
    assert w.store.bridges[(w.binding.id, AGENT)]["pending_offer_id"] is None
    assert len(w.ports.sent) == 1  # the confirmation never reached the agent as a message


@pytest.mark.parametrize("word", ["确定", "是", "同意"])
def test_every_confirm_word_works(word: str) -> None:
    w, offer_id = offer_world()
    w.say("帮我报修")
    w.ports.offers[offer_id].conversation_id = next(iter(w.ports.conversations))
    assert (w.say(word) or "").startswith("已执行")


def test_cancel_and_other_text_clear_the_pending_offer() -> None:
    w, _ = offer_world()
    w.say("帮我报修")
    assert (
        w.say("取消") == b.CANCELLED
        and w.store.bridges[(w.binding.id, AGENT)]["pending_offer_id"] is None
        and w.ports.confirms == []
    )
    w.say("帮我报修")
    w.ports.items = [{"kind": "text", "text": "好"}]
    assert (
        w.say("改成明天") == "好"
        and w.store.bridges[(w.binding.id, AGENT)]["pending_offer_id"] is None
        and len(w.ports.sent) == 3
    )
    assert w.say("确认") == "好"  # nothing pending: an ordinary message


def test_execution_outcomes_and_a_refused_confirmation() -> None:
    for states, expected in [
        (["failed"], "执行失败，请到网页端查看详情。"),
        (["outcome_unknown"], "执行结果待核实，请到网页端查看。"),
        (["pending"], "已提交：发起报修，处理中，请稍后在网页端查看结果。"),
    ]:
        w, offer_id = offer_world()
        w.say("帮我报修")
        w.ports.offers[offer_id].conversation_id = next(iter(w.ports.conversations))
        w.ports.items = [{"kind": "tool", "offer_id": str(offer_id), "capability_name": "发起报修"}]
        w.ports.receipt_states = states
        assert w.say("确认") == expected
    w, offer_id = offer_world()
    w.say("帮我报修")
    w.ports.offers[offer_id].conversation_id = next(iter(w.ports.conversations))
    w.ports.confirm_error = AgentError("action_confirmation_revision_conflict")
    assert w.say("确认") == "这个操作已不能确认，请重新发起。"


def test_big_or_file_offers_go_to_the_web_link_without_a_pending_offer() -> None:
    many = {str(i): "v" for i in range(MAX_OFFER_FIELDS + 1)}
    w, _ = offer_world(many, {})
    reply = w.say("帮我报修") or ""
    assert f"https://p.example/h5?agent={AGENT}" in reply and b.WEB_CONFIRM in reply
    assert w.store.bridges[(w.binding.id, AGENT)]["pending_offer_id"] is None
    w, _ = offer_world({"f": "id"}, {"f": {"label": "附件", "file_name": "合同.pdf"}})
    assert f"/h5?agent={AGENT}" in (w.say("提交") or "")
    w = World(base=None)
    offer_id = uuid4()
    w.ports.offers[offer_id] = SimpleNamespace(
        id=offer_id,
        integrity_hash="a" * 64,
        conversation_id=uuid4(),
        turn_id=uuid4(),
        request=SimpleNamespace(fields=many),
    )
    w.ports.items = [
        {
            "kind": "tool",
            "offer_id": str(offer_id),
            "offer_state": "pending_confirmation",
            "capability_name": "x",
        }
    ]
    assert "h5" not in (w.say("提交") or "") and b.WEB_CONFIRM in (w.say("提交") or "")


def test_unexpected_errors_never_escape() -> None:
    w = World()

    def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("secret detail")

    w.ports.send = boom  # type: ignore[method-assign]
    assert w.say("你好") == b.FAILED


class FakeSchedules:
    """Shaped like ScheduledTasks for the proposal / confirmation path."""

    def __init__(self) -> None:
        self.rows: dict[UUID, dict[str, Any]] = {}
        self.decided: list[tuple[str, UUID]] = []

    def add(self) -> UUID:
        identity = uuid4()
        self.rows[identity] = {
            "id": identity, "state": "proposed", "title": "每日采购情况", "instruction": "汇总采购业务",
            "recurrence": {"kind": "daily", "time": "08:00"}, "end_date": None, "anchor_at": None, "next_run_at": None,
        }  # fmt: skip
        return identity

    def get(self, identity: UUID, owner: UUID | None = None) -> dict[str, Any] | None:
        return self.rows.get(identity)

    def confirm(self, identity: UUID, owner: UUID) -> dict[str, Any]:
        from agent_platform_api.schedules.store import ScheduleError

        row = self.rows[identity]
        if row["state"] != "proposed":
            raise ScheduleError("schedule_not_open")
        self.decided.append(("confirm", identity))
        row |= {"state": "active", "next_run_at": datetime(2026, 12, 18, 0, 0, tzinfo=UTC)}
        return row

    def decline(self, identity: UUID, owner: UUID) -> dict[str, Any]:
        self.decided.append(("decline", identity))
        self.rows[identity]["state"] = "declined"
        return self.rows[identity]


def schedule_world() -> tuple[World, FakeSchedules]:
    w, schedules = World(), FakeSchedules()
    pending: dict[tuple[UUID, UUID], UUID | None] = {}
    w.store.pending_schedule = lambda binding, agent: pending.get((binding, agent))  # type: ignore[attr-defined]
    w.store.set_pending_schedule = lambda binding, agent, task: pending.__setitem__(
        (binding, agent), task
    )  # type: ignore[attr-defined]
    w.handler._schedules = schedules  # type: ignore[assignment]  # noqa: SLF001
    return w, schedules


def test_a_scheduled_task_proposal_is_confirmed_by_replying_confirm() -> None:
    w, schedules = schedule_world()
    task = schedules.add()
    w.ports.items = [
        {"kind": "text", "text": "已为你生成定时任务提议。"},
        {
            "kind": "tool",
            "tool_name": "schedule_task_propose",
            "result": {"proposal_id": str(task), "state": "proposed"},
        },
    ]
    reply = w.say("每天早上8点推送采购情况")
    assert (
        reply is not None
        and "待确认的定时任务：每日采购情况" in reply
        and "时间：每天 08:00" in reply
    )
    assert "回复「确认」创建" in reply
    sent = len(w.ports.sent)
    confirmed = w.say("确认")
    assert confirmed is not None and confirmed.startswith(
        "已创建定时任务「每日采购情况」：每天 08:00"
    )
    assert (
        schedules.decided == [("confirm", task)] and len(w.ports.sent) == sent
    )  # never reached the agent
    w.ports.items = [{"kind": "text", "text": "好的"}]
    assert w.say("确认") == "好的"  # nothing pending any more: an ordinary message


def test_a_scheduled_task_proposal_is_declined_by_replying_cancel() -> None:
    w, schedules = schedule_world()
    task = schedules.add()
    w.ports.items = [
        {
            "kind": "tool",
            "tool_name": "schedule_task_propose",
            "result": {"proposal_id": str(task), "state": "proposed"},
        }
    ]
    w.say("每天8点提醒我")
    assert w.say("取消") == "已放弃这个定时任务。" and schedules.decided == [("decline", task)]


class FakeDataProposals:
    """Shaped like DataSpaceService for the data-table proposal / confirmation path."""

    def __init__(self) -> None:
        self.decided: list[tuple[str, UUID]] = []
        self.view = {
            "id": str(uuid4()), "state": "proposed", "kind": "rows", "space_name": "采购资料",
            "table_name": "供应目录", "error": None, "result": None,
            "changes": [
                {"op": "insert", "values": {"供应商": "鼎盛办公", "单价": 120}},
                {"op": "update", "before": {"供应商": "联创网络", "单价": 8800}, "values": {"单价": 8500}},
            ],
        }  # fmt: skip

    def proposal(self, identity: UUID, owner: UUID) -> dict[str, Any]:
        return self.view

    def confirm(self, identity: UUID, owner: UUID) -> dict[str, Any]:
        self.decided.append(("confirm", identity))
        return self.view | {"state": "confirmed"}

    def decline(self, identity: UUID, owner: UUID) -> dict[str, Any]:
        self.decided.append(("decline", identity))
        return self.view | {"state": "declined"}


def data_world() -> tuple[World, FakeDataProposals]:
    w, data = World(), FakeDataProposals()
    pending: dict[tuple[UUID, UUID], UUID | None] = {}
    w.store.pending_data_proposal = lambda binding, agent: pending.get((binding, agent))  # type: ignore[attr-defined]
    w.store.set_pending_data_proposal = lambda binding, agent, proposal: pending.__setitem__(  # type: ignore[attr-defined]
        (binding, agent), proposal
    )
    w.handler._data = data  # noqa: SLF001
    w.ports.items = [
        {"kind": "text", "text": "已生成提议。"},
        {"kind": "tool", "tool_name": "data_table_propose_rows", "status": "ok",
         "result": {"proposal_id": data.view["id"]}},
    ]  # fmt: skip
    return w, data


def test_a_data_table_proposal_is_listed_and_confirmed_by_replying_confirm() -> None:
    w, data = data_world()
    reply = w.say("新增鼎盛办公，联创网络降价到8500")
    assert reply is not None and "待确认：修改数据表「供应目录」" in reply
    assert "1. 新增 供应商：鼎盛办公，单价：120" in reply
    assert "2. 修改（供应商：联创网络，单价：8800） 单价：8500" in reply
    sent = len(w.ports.sent)
    assert w.say("确认") == "已保存到「供应目录」。"
    assert data.decided == [("confirm", UUID(data.view["id"]))] and len(w.ports.sent) == sent
    w.ports.items = [{"kind": "text", "text": "好的"}]
    assert w.say("确认") == "好的"


def test_a_data_table_proposal_is_declined_or_dropped_by_other_text() -> None:
    w, data = data_world()
    w.say("新增一家供应商")
    assert w.say("取消") == "已放弃这个提议。" and data.decided[0][0] == "decline"
    w2, data2 = data_world()
    w2.say("新增一家供应商")
    w2.ports.items = [{"kind": "text", "text": "继续"}]
    assert w2.say("再查一下") == "继续" and data2.decided == []


def test_a_pending_offer_names_the_applicant_and_summary_before_what_it_submits() -> None:
    w, _ = offer_world()
    w.ports.summary = [("申请人", "张三"), ("事项", "采购笔记本")]
    reply = w.say("帮我报修") or ""
    assert (
        "待确认：发起报修\n申请人：张三\n事项：采购笔记本\n本次提交：\n事项：报修\n地点：3号楼\n"
        in reply
    )


def test_an_unreadable_offer_summary_does_not_block_the_confirmation() -> None:
    w, offer_id = offer_world()

    def broken(*_args: Any) -> Any:
        raise RuntimeError("context unavailable")

    w.ports.offer_summary = broken  # type: ignore[method-assign,assignment]
    reply = w.say("帮我报修") or ""
    assert "待确认：发起报修\n事项：报修" in reply
    assert w.store.bridges[(w.binding.id, AGENT)]["pending_offer_id"] == offer_id
