"""Step 2b: a WeChat text becomes a message in the bound person's released conversation with their
current agent, and the agent's answer goes back. Every call runs as the bound human (explicit
`Subject`), through the same services the web uses; nothing here decides authority."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any, Protocol
from uuid import UUID

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.schedules.store import (
    ScheduledTasks,
    ScheduleError,
    schedule_first_run,
    schedule_text,
)
from agent_platform_api.schedules.tools import local_text

from .domain import Binding, InboundMessage
from .repository import ClawbotStore
from .texts import (
    CANCEL_WORDS,
    CONFIRM_WORDS,
    offer_message,
    offer_needs_web,
    plain_text,
)

logger = logging.getLogger(__name__)
CHANNEL = "wechat"
HELP = (
    "可用指令：帮助、当前智能体、智能体列表、切换 名称或序号。其他文字会交给当前对接的智能体；"
    "需要确认的操作回复「确认」执行或「取消」放弃。"
)
NO_AGENT = "还没有选择对接的智能体。回复「智能体列表」查看，回复「切换 名称」选择。"
DISABLED = "你的平台账号已停用，暂不能使用。"
NO_PERMISSION = "你已没有使用该智能体的权限，回复「智能体列表」重新选择。"
FAILED = "这次没有处理成功，请稍后再试。"
TIMEOUT = "处理时间较长，请稍后再试。"
TEXT_ONLY = "暂时只支持文字消息，请在网页端发送图片和文件。"
CANCELLED = "已放弃这次操作。"
NOT_SELECTABLE = "没有找到可对接的智能体，回复「智能体列表」查看。"
WEB_CONFIRM = "请在手机网页里确认并补充信息。"


class Ports(Protocol):
    """The platform services the bridge drives; production wiring and tests supply them."""

    def owner_enabled(self, user_id: UUID) -> bool: ...
    def agents(self, subject: Subject) -> list[tuple[UUID, str]]: ...
    def open_conversation(self, agent_id: UUID, key: str, subject: Subject) -> Any: ...
    def conversation(self, conversation_id: UUID, subject: Subject) -> Any: ...
    def send(
        self, conversation_id: UUID, text: str, revision: int, key: str, subject: Subject
    ) -> Any: ...
    def turn(self, conversation_id: UUID, turn_id: UUID, subject: Subject) -> Any: ...
    def session(self, conversation_id: UUID, turn_id: UUID, subject: Subject) -> dict[str, Any]: ...
    def offer(self, offer_id: UUID, subject: Subject) -> Any: ...
    def offer_display(
        self, offer_id: UUID, subject: Subject
    ) -> dict[str, dict[str, str | None]]: ...
    def offer_summary(self, offer_id: UUID, subject: Subject) -> list[tuple[str, str]]: ...
    def confirm(self, offer: Any, revision: int, key: str, subject: Subject) -> Any: ...
    def receipt(self, invocation_id: UUID, subject: Subject) -> Any: ...


class BridgeHandler:
    def __init__(
        self,
        store: ClawbotStore,
        ports: Ports,
        *,
        public_base_url: str | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        turn_timeout: float = 600.0,
        receipt_timeout: float = 120.0,
        interval: float = 1.5,
        schedules: ScheduledTasks | None = None,
        data_proposals: Any = None,
    ) -> None:
        self._store, self._ports = store, ports
        self._schedules = schedules
        self._data = data_proposals
        self._base = (public_base_url or "").rstrip("/") or None
        self._sleep, self._clock = sleep, clock
        self._turn_timeout, self._receipt_timeout, self._interval = (
            turn_timeout,
            receipt_timeout,
            interval,
        )

    # -- entry ----------------------------------------------------------------------------------
    def handle(self, binding: Binding, message: InboundMessage) -> str | None:
        try:
            return self._handle(binding, message)
        except AccessDeniedError:
            return NO_PERMISSION
        except Exception as error:  # noqa: BLE001 - the person gets a fixed text, the log a code
            logger.warning(
                "clawbot bridge failed: %s %s", type(error).__name__, getattr(error, "code", error)
            )
            return FAILED

    def _handle(self, binding: Binding, message: InboundMessage) -> str | None:
        if not self._ports.owner_enabled(binding.platform_user_id):
            return DISABLED
        if message.kind not in ("text", "voice"):
            return TEXT_ONLY
        text = message.text.strip()
        if not text:
            return None
        subject = Subject(binding.platform_user_id, SubjectKind.HUMAN)
        current = self._store.binding(binding.id) or binding
        command = self._command(current, text, subject)
        if command is not None:
            return command
        agent_id = current.current_agent_id
        if agent_id is None:
            return NO_AGENT
        conversation_id, row = self._conversation(current, agent_id, subject)
        scheduled = (
            self._store.pending_schedule(current.id, agent_id)
            if self._schedules is not None
            else None
        )
        if scheduled is not None:
            self._store.set_pending_schedule(current.id, agent_id, None)
            if text in CONFIRM_WORDS:
                return self._confirm_schedule(scheduled, subject)
            if text in CANCEL_WORDS:
                return self._decline_schedule(scheduled, subject)
        data_pending = (
            self._store.pending_data_proposal(current.id, agent_id)
            if self._data is not None
            else None
        )
        if data_pending is not None:
            self._store.set_pending_data_proposal(current.id, agent_id, None)
            if text in CONFIRM_WORDS:
                return self._decide_data(data_pending, subject, True)
            if text in CANCEL_WORDS:
                return self._decide_data(data_pending, subject, False)
        pending = row.get("pending_offer_id") if row else None
        if pending is not None:
            if text in CONFIRM_WORDS:
                return self._confirm(current, agent_id, pending, message, subject)
            self._store.set_pending_offer(current.id, agent_id, None)
            if text in CANCEL_WORDS:
                return CANCELLED
        return self._ask(current, agent_id, conversation_id, text, message, subject)

    # -- control commands -----------------------------------------------------------------------
    def agent_list(self, subject: Subject) -> list[tuple[UUID, str]]:
        return self._ports.agents(subject)

    def _command(self, binding: Binding, text: str, subject: Subject) -> str | None:
        if text == "帮助":
            return HELP
        if text == "当前智能体":
            if binding.current_agent_id is None:
                return NO_AGENT
            names = dict(self._ports.agents(subject))
            return names.get(binding.current_agent_id) or NO_AGENT
        if text == "智能体列表":
            agents = self._ports.agents(subject)
            if not agents:
                return NOT_SELECTABLE
            return "可对接的智能体：\n" + "\n".join(
                f"{i}. {name}" for i, (_, name) in enumerate(agents, 1)
            )
        if text.startswith("切换"):
            wanted = text.removeprefix("切换").strip()
            agents = self._ports.agents(subject)
            chosen = None
            if wanted.isdigit() and 1 <= int(wanted) <= len(agents):
                chosen = agents[int(wanted) - 1]
            elif wanted:
                chosen = next((a for a in agents if a[1] == wanted), None)
            if chosen is None:
                return NOT_SELECTABLE
            self._store.set_agent(binding.id, chosen[0])
            return f"已切换到：{chosen[1]}"
        return None

    # -- conversation ---------------------------------------------------------------------------
    def _conversation(
        self, binding: Binding, agent_id: UUID, subject: Subject
    ) -> tuple[UUID, dict[str, Any] | None]:
        row = self._store.bridge(binding.id, agent_id)
        number = 1
        if row is not None:
            number = int(str(row["key"]).rsplit(":", 1)[1])
            existing = self._ports.conversation(row["conversation_id"], subject)
            if existing.status == "active":
                return row["conversation_id"], row
            number += 1
        key = f"wechat:{binding.id}:{agent_id}:{number}"
        opened = self._ports.open_conversation(agent_id, key, subject)
        self._store.save_bridge(binding.id, agent_id, opened.id, key)
        return opened.id, self._store.bridge(binding.id, agent_id)

    def _ask(
        self,
        binding: Binding,
        agent_id: UUID,
        conversation_id: UUID,
        text: str,
        message: InboundMessage,
        subject: Subject,
    ) -> str:
        conversation = self._ports.conversation(conversation_id, subject)
        turn = self._ports.send(
            conversation_id,
            text[:16000],
            conversation.revision,
            f"wechat-in:{message.external_id}",
            subject,
        )
        self._store.link_message(message.id, conversation_id, turn.id)
        deadline = self._clock() + self._turn_timeout
        while turn.status not in ("completed", "failed", "cancelled"):
            if self._clock() >= deadline:
                return TIMEOUT
            self._sleep(self._interval)
            turn = self._ports.turn(conversation_id, turn.id, subject)
        if turn.status != "completed":
            return FAILED
        items = self._ports.session(conversation_id, turn.id, subject).get("items") or []
        parts = [
            plain_text(str(i["text"])) for i in items if i.get("kind") == "text" and i.get("text")
        ]
        offers = [
            i
            for i in items
            if i.get("kind") == "tool"
            and i.get("offer_state") == "pending_confirmation"
            and i.get("offer_id")
        ]
        if offers:
            parts.append(self._offer(binding, agent_id, offers[-1], subject))
        proposals = [
            i
            for i in items
            if i.get("tool_name") == "schedule_task_propose"
            and (i.get("result") or {}).get("state") == "proposed"
        ]
        if proposals and self._schedules is not None:
            parts.append(self._proposal(binding, agent_id, proposals[-1], subject))
        data_items = [
            i
            for i in items
            if str(i.get("tool_name", "")).startswith("data_table_propose_")
            and i.get("status") == "ok"
            and (i.get("result") or {}).get("proposal_id")
        ]
        if data_items and self._data is not None:
            parts.append(self._data_proposal(binding, agent_id, data_items[-1], subject))
        return "\n\n".join(p for p in parts if p) or "（智能体没有给出文字回复）"

    # -- offers ---------------------------------------------------------------------------------
    def _offer(
        self, binding: Binding, agent_id: UUID, item: dict[str, Any], subject: Subject
    ) -> str:
        offer_id = UUID(str(item["offer_id"]))
        offer = self._ports.offer(offer_id, subject)
        fields = dict(offer.request.fields)
        display = self._ports.offer_display(offer_id, subject)
        if offer_needs_web(fields, display):
            link = f"{self._base}/h5?agent={agent_id}" if self._base else ""
            return "\n".join(
                x
                for x in (f"待确认：{item.get('capability_name') or '操作'}", WEB_CONFIRM, link)
                if x
            )
        self._store.set_pending_offer(binding.id, agent_id, offer_id)
        try:
            summary = self._ports.offer_summary(offer_id, subject)
        except Exception:  # noqa: BLE001 - the confirmation is offered without the extra context
            logger.warning("offer summary unavailable for one offer", exc_info=True)
            summary = []
        name = str(item.get("capability_name") or "操作")
        return offer_message(name, fields, display, summary)

    def _confirm(
        self,
        binding: Binding,
        agent_id: UUID,
        offer_id: UUID,
        message: InboundMessage,
        subject: Subject,
    ) -> str:
        self._store.set_pending_offer(binding.id, agent_id, None)
        offer = self._ports.offer(offer_id, subject)
        conversation = self._ports.conversation(offer.conversation_id, subject)
        try:
            invocation = self._ports.confirm(
                offer, conversation.revision, f"wechat-confirm:{message.external_id}", subject
            )
        except AgentError as error:
            logger.warning("clawbot confirm refused: %s", error)
            return "这个操作已不能确认，请重新发起。"
        name = self._capability_name(offer, subject)
        deadline = self._clock() + self._receipt_timeout
        while True:
            try:
                state = self._ports.receipt(invocation.id, subject).result.state
            except AgentError:
                state = "pending"
            if state == "succeeded":
                return f"已执行：{name}"
            if state in ("failed", "outcome_unknown"):
                return (
                    "执行失败，请到网页端查看详情。"
                    if state == "failed"
                    else "执行结果待核实，请到网页端查看。"
                )
            if self._clock() >= deadline:
                return f"已提交：{name}，处理中，请稍后在网页端查看结果。"
            self._sleep(self._interval)

    # -- scheduled tasks ------------------------------------------------------------------------
    def _proposal(
        self, binding: Binding, agent_id: UUID, item: dict[str, Any], subject: Subject
    ) -> str:
        assert self._schedules is not None
        row = self._schedules.get(UUID(str(item["result"]["proposal_id"])), subject.id)
        if row is None or row["state"] != "proposed":
            return ""
        self._store.set_pending_schedule(binding.id, agent_id, row["id"])
        first = schedule_first_run(row)
        return "\n".join(
            (
                f"待确认的定时任务：{row['title']}",
                f"时间：{schedule_text(row)}",
                *((f"首次执行：{first}",) if first else ()),
                f"内容：{row['instruction'][:300]}",
                "回复「确认」创建，回复「取消」放弃。",
            )
        )

    def _confirm_schedule(self, task_id: UUID, subject: Subject) -> str:
        assert self._schedules is not None
        try:
            row = self._schedules.confirm(task_id, subject.id)
        except ScheduleError as error:
            logger.warning("clawbot schedule confirm refused: %s", error.code)
            return "这个定时任务已不能确认，请重新发起。"
        return (
            f"已创建定时任务「{row['title']}」：{schedule_text(row)}，"
            f"下次执行 {local_text(row['next_run_at'])}。结果会推送到这里和站内通知。"
        )

    def _decline_schedule(self, task_id: UUID, subject: Subject) -> str:
        assert self._schedules is not None
        try:
            self._schedules.decline(task_id, subject.id)
        except ScheduleError:
            pass
        return "已放弃这个定时任务。"

    # -- data-table proposals ---------------------------------------------------------------------
    def _data_proposal(
        self, binding: Binding, agent_id: UUID, item: dict[str, Any], subject: Subject
    ) -> str:
        try:
            view = self._data.proposal(UUID(str(item["result"]["proposal_id"])), subject.id)
        except Exception:  # noqa: BLE001 - an unreadable proposal is simply not offered here
            return ""
        if view["state"] != "proposed":
            return ""
        self._store.set_pending_data_proposal(binding.id, agent_id, UUID(view["id"]))
        return data_proposal_text(view)

    def _decide_data(self, proposal_id: UUID, subject: Subject, confirm: bool) -> str:
        try:
            view = (
                self._data.confirm(proposal_id, subject.id)
                if confirm
                else self._data.decline(proposal_id, subject.id)
            )
        except Exception as error:  # noqa: BLE001 - fixed text for the person, code in the log
            logger.warning("clawbot data proposal refused: %s", getattr(error, "code", error))
            return "这个提议已不能处理，请重新发起。"
        if not confirm:
            return "已放弃这个提议。"
        if view["state"] == "confirmed":
            return f"已保存到「{view.get('table_name') or '数据表'}」。"
        return "未能保存：" + str(view.get("error") or "请到网页端查看")

    def _capability_name(self, offer: Any, subject: Subject) -> str:
        try:
            items = (
                self._ports.session(offer.conversation_id, offer.turn_id, subject).get("items")
                or []
            )
            for item in items:
                if item.get("offer_id") == str(offer.id) and item.get("capability_name"):
                    return str(item["capability_name"])
        except Exception:  # noqa: BLE001
            pass
        return "操作"


OP_TEXT = {"insert": "新增", "update": "修改", "deactivate": "停用"}


def data_proposal_text(view: dict[str, Any]) -> str:
    """A data-table proposal as WeChat text (at most 10 changes listed)."""
    lines: list[str] = []
    if view["kind"] == "create_table":
        lines.append(f"待确认：在资料库「{view['space_name']}」新建数据表「{view['table_name']}」")
        lines.append("字段：" + "、".join(str(f.get("label")) for f in view.get("fields", [])))
    elif view["kind"] == "add_fields":
        lines.append(f"待确认：给数据表「{view['table_name']}」增加字段")
        lines.append("字段：" + "、".join(str(f.get("label")) for f in view.get("fields", [])))
    else:
        lines.append(f"待确认：修改数据表「{view['table_name']}」")
        for index, change in enumerate(view.get("changes", [])[:10], start=1):
            values = "，".join(f"{k}：{v}" for k, v in (change.get("values") or {}).items())
            before = change.get("before") or {}
            target = "，".join(f"{k}：{v}" for k, v in list(before.items())[:2])
            text = OP_TEXT.get(change["op"], change["op"])
            lines.append(
                f"{index}. {text}"
                + (f"（{target}）" if target else "")
                + (f" {values}" if values else "")
            )
        if len(view.get("changes", [])) > 10:
            lines.append(f"……共 {len(view['changes'])} 条")
    lines.append("回复「确认」保存，回复「取消」放弃。")
    return "\n".join(lines)
