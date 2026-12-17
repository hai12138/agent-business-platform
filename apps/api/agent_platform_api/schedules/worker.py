"""Runs due scheduled tasks as their owners and posts each finished run to the owner's inbox.

A run is a new conversation on the task's agent entry with the confirmed instruction as the first
message; the agent session worker answers it like any other turn. Entry availability, account
state and permissions are those at run time."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError

from .store import ScheduledTasks
from .tools import local_text

logger = logging.getLogger(__name__)
FINISHED = ("completed", "failed", "cancelled")
STALE_START = timedelta(minutes=10)
ANSWER_MAX = 3000


def run_message(task: dict[str, Any], due: datetime) -> str:
    return (
        f"【定时任务】{task['title']}（计划执行时间 {local_text(due)}）\n"
        f"{task['instruction']}\n"
        "这是按我之前设定自动发起的请求，请直接给出结果。"
    )


class ScheduleWorker:
    def __init__(self, store: ScheduledTasks, turns: ConversationTurns) -> None:
        self.store, self.turns = store, turns

    def run_once(self, now: datetime | None = None) -> int:
        moment = now or datetime.now(UTC)
        handled = 0
        for task, run_id, due in self.store.claim_due(moment):
            self._start(task, run_id, due)
            handled += 1
        for run in self.store.running():
            handled += self._complete(run, moment)
        return handled

    def _start(self, task: dict[str, Any], run_id: UUID, due: datetime) -> None:
        subject = Subject(task["owner_id"], SubjectKind.HUMAN)
        trace = uuid4()
        key = f"scheduled:{run_id}"
        stamp = (local_text(due) or "")[5:]
        request = ConversationRequest(
            configuration_id=task["configuration_id"],
            channel=task["channel"],
            title=f"定时任务：{task['title']} · {stamp}"[:200],
            idempotency_key=key,
        )
        try:
            conversations = self.turns.conversations
            create = (
                conversations.create_test
                if task["mode"] == "candidate_test"
                else conversations.create
            )
            conversation = create(request, subject=subject, trace_id=trace)
            turn = self.turns.send(
                conversation.id,
                MessageRequest(
                    expected_conversation_revision=conversation.revision,
                    idempotency_key=key,
                    text=run_message(task, due),
                ),
                subject=subject,
                trace_id=trace,
            )
            self.store.started(run_id, conversation.id, turn.id)
        except (AgentError, AccessDeniedError) as error:
            code = "access_denied" if isinstance(error, AccessDeniedError) else str(error)
            self._fail(task["title"], run_id, due, code or "schedule_start_failed")
        except Exception as error:  # noqa: BLE001 -- finite code; the run is recorded as failed
            logger.warning(
                "scheduled task %s could not start: %s", task["id"], type(error).__name__
            )
            self._fail(task["title"], run_id, due, "schedule_start_failed")

    def _fail(self, title: str, run_id: UUID, due: datetime, code: str) -> None:
        self.store.finish(
            run_id,
            "failed",
            code[:120],
            f"定时任务「{title}」（{local_text(due)}）未能执行：{code[:120]}。"
            "可能是智能体已停用或取消发布、账号不可用或没有权限。",
        )

    def _complete(self, run: dict[str, Any], now: datetime) -> int:
        task = self.store.get(run["task_id"])
        if task is None:
            return 0
        if run["turn_id"] is None:
            if now - run["started_at"] > STALE_START:
                self._fail(task["title"], run["id"], run["due_at"], "schedule_start_interrupted")
                return 1
            return 0
        status = run["turn_status"]
        if status not in FINISHED:
            return 0
        head = f"定时任务「{task['title']}」（{local_text(run['due_at'])}）"
        if status != "completed":
            self.store.finish(
                run["id"],
                "failed",
                "turn_" + status,
                head + "执行未完成，可打开对话查看原因。",
            )
            return 1
        answer = self.store.answer(run["turn_id"]).strip() or "（智能体没有给出文字回复）"
        if len(answer) > ANSWER_MAX:
            answer = answer[:ANSWER_MAX] + "……（内容较长，请打开对话查看全文）"
        if self.store.pending_offers(run["turn_id"]):
            answer += "\n\n有待确认的操作，请打开对话确认后才会执行。"
        self.store.finish(run["id"], "succeeded", None, head + "：\n" + answer)
        return 1
