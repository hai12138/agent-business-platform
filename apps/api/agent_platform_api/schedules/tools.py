# ruff: noqa: E501
"""The agent's scheduled-task tools (base capability `scheduled_tasks`).

Creating or changing a task only makes a proposal; the owner confirms it on the card (or replies
“确认” in WeChat). Listing, pausing, resuming and deleting act on the owner's tasks of this agent."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.session_time import platform_zone

from .recurrence import KINDS, RecurrenceError, end_date_of, normalize
from .store import ScheduledTasks, ScheduleError, compute_next, schedule_text

PROPOSE = "schedule_task_propose"
LIST = "schedule_task_list"
PAUSE = "schedule_task_pause"
RESUME = "schedule_task_resume"
DELETE = "schedule_task_delete"
SCHEDULE_TOOL_NAMES = (PROPOSE, LIST, PAUSE, RESUME, DELETE)
TITLE_MAX, INSTRUCTION_MAX = 60, 2000
EVALUATION_MESSAGE = "自动测试中不创建或修改定时任务。"
PROPOSAL_NOTE = (
    "提议已展示给用户，需用户点击“确认创建”（微信里回复“确认”）后才生效；"
    "回复时请说明已生成提议、等待确认，不要说已创建。"
)

SCHEDULE_LINE = (
    "用户要求定时或周期性地做某件事（如每天 8 点推送某业务情况、每隔 2 小时提醒）时，调用 schedule_task_propose 生成提议："
    "instruction 写成到点时交给你完成的完整请求（用用户的口吻，写清要查什么、怎么汇总）；提议需用户确认后才生效。"
    "查看、暂停、恢复、删除定时任务分别用 schedule_task_list、schedule_task_pause、schedule_task_resume、schedule_task_delete；"
    "修改某个任务时调用 schedule_task_propose 并填写 replaces_task_id。"
)

_TASK_ID = {"task_id": {"type": "string", "description": "定时任务ID（来自 schedule_task_list）"}}
SCHEDULE_TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": PROPOSE,
        "description": "生成一个定时任务提议，用户确认后按时自动执行 instruction 并把结果推送给用户。",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "任务名称，1 到 60 个字符"},
                "instruction": {
                    "type": "string",
                    "description": "每次到点时交给智能体完成的完整请求，1 到 2000 个字符",
                },
                "kind": {
                    "type": "string",
                    "enum": list(KINDS),
                    "description": "once 一次；daily 每天；workdays 工作日（周一至周五）；weekly 每周几；monthly 每月几号；interval 每隔若干分钟",
                },
                "time": {
                    "type": "string",
                    "description": "执行时间 HH:MM（once/daily/workdays/weekly/monthly）",
                },
                "date": {"type": "string", "description": "执行日期 YYYY-MM-DD（once）"},
                "weekdays": {
                    "type": "array",
                    "items": {"type": "integer", "minimum": 1, "maximum": 7},
                    "description": "星期几，1 为周一、7 为周日（weekly）",
                },
                "day_of_month": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 31,
                    "description": "每月几号（monthly）",
                },
                "every_minutes": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "间隔分钟数（interval）",
                },
                "window_start": {
                    "type": "string",
                    "description": "每天开始时间 HH:MM（interval，可选）",
                },
                "window_end": {
                    "type": "string",
                    "description": "每天结束时间 HH:MM（interval，可选）",
                },
                "end_date": {"type": "string", "description": "截止日期 YYYY-MM-DD（可选）"},
                "replaces_task_id": {
                    "type": "string",
                    "description": "修改已有任务时填写它的ID（可选）",
                },
            },
            "required": ["title", "instruction", "kind"],
            "additionalProperties": False,
        },
    },
    {
        "name": LIST,
        "description": "列出用户在本智能体的定时任务（运行中与已暂停）。",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    *(
        {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": _TASK_ID,
                "required": ["task_id"],
                "additionalProperties": False,
            },
        }
        for name, description in (
            (PAUSE, "暂停一个定时任务。"),
            (RESUME, "恢复一个已暂停的定时任务。"),
            (DELETE, "删除一个定时任务，删除后不再执行。"),
        )
    ),
)

_STATE_TEXT = {"active": "运行中", "paused": "已暂停", "proposed": "等待确认", "deleted": "已删除"}
_RECURRENCE_KEYS = (
    "kind", "time", "date", "weekdays", "day_of_month", "every_minutes", "window_start", "window_end",
)  # fmt: skip


def local_text(moment: datetime | None) -> str | None:
    if moment is None:
        return None
    zone, _label = platform_zone()
    return moment.astimezone(zone).strftime("%Y-%m-%d %H:%M")


def _uuid(value: Any) -> UUID:
    try:
        return UUID(str(value))
    except ValueError:
        raise AgentError("schedule_not_found") from None


class ScheduleTools:
    def __init__(self, store: ScheduledTasks) -> None:
        self.store = store

    def run(
        self,
        name: str,
        args: dict[str, Any],
        *,
        conversation_id: UUID,
        turn_id: UUID,
        run_id: UUID,
        owner_id: UUID,
        evaluation: bool = False,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if evaluation:
            return {"message": EVALUATION_MESSAGE}
        moment = now or datetime.now(UTC)
        head = self.store.conversation(conversation_id)
        if head is None or head["owner_id"] != owner_id:
            raise AgentError("schedule_conversation_unavailable")
        try:
            if name == PROPOSE:
                return self._propose(args, conversation_id, turn_id, run_id, owner_id, moment)
            if name == LIST:
                if args:
                    raise AgentError("session_tool_input_invalid")
                return {
                    "tasks": [
                        self._view(row) for row in self.store.owned(owner_id, head["agent_id"])
                    ]
                }
            if set(args) != {"task_id"}:
                raise AgentError("session_tool_input_invalid")
            identity, agent = _uuid(args["task_id"]), head["agent_id"]
            if name == PAUSE:
                row = self.store.pause(identity, owner_id, agent)
            elif name == RESUME:
                row = self.store.resume(identity, owner_id, agent, moment)
            elif name == DELETE:
                row = self.store.delete(identity, owner_id, agent)
            else:
                raise AgentError("session_tool_input_invalid")
            return {"task": self._view(row)}
        except (ScheduleError, RecurrenceError) as error:
            raise AgentError(getattr(error, "code", str(error))) from None

    def _propose(
        self,
        args: dict[str, Any],
        conversation_id: UUID,
        turn_id: UUID,
        run_id: UUID,
        owner_id: UUID,
        moment: datetime,
    ) -> dict[str, Any]:
        allowed = {"title", "instruction", "end_date", "replaces_task_id", *_RECURRENCE_KEYS}
        if set(args) - allowed:
            raise AgentError("session_tool_input_invalid")
        if self.store.is_run_conversation(conversation_id):
            raise AgentError("schedule_not_allowed_in_run")
        title, instruction = args.get("title"), args.get("instruction")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= TITLE_MAX:
            raise AgentError("schedule_title_invalid")
        if not isinstance(instruction, str) or not 1 <= len(instruction.strip()) <= INSTRUCTION_MAX:
            raise AgentError("schedule_instruction_invalid")
        rule = normalize({key: args[key] for key in _RECURRENCE_KEYS if key in args})
        end_date = end_date_of(args.get("end_date"))
        replaces = args.get("replaces_task_id")
        draft = {"recurrence": rule, "end_date": end_date, "anchor_at": moment}
        first = compute_next(draft, moment)
        if first is None:
            raise AgentError("schedule_no_future_run")
        row = self.store.propose(
            conversation_id=conversation_id,
            turn_id=turn_id,
            run_id=run_id,
            owner_id=owner_id,
            title=title.strip(),
            instruction=instruction.strip(),
            recurrence=rule,
            end_date=end_date,
            replaces_id=None if replaces in (None, "") else _uuid(replaces),
        )
        return {
            "proposal_id": str(row["id"]),
            "title": row["title"],
            "schedule": schedule_text(row),
            "first_run": local_text(first),
            "state": "proposed",
            "note": PROPOSAL_NOTE,
        }

    def _view(self, row: dict[str, Any]) -> dict[str, Any]:
        last = self.store.last_run(row["id"])
        return {
            "id": str(row["id"]),
            "title": row["title"],
            "instruction": row["instruction"],
            "schedule": schedule_text(row),
            "state": _STATE_TEXT.get(row["state"], row["state"]),
            "next_run": local_text(row["next_run_at"]),
            "last_run": None
            if last is None
            else {
                "time": local_text(last["due_at"]),
                "status": last["status"],
                "error": last["error_code"],
            },
        }
