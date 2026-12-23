"""The agent's `list_my_tasks` tool (CR-AGENT-MY-TASKS-20261223): the open tasks the asking
person is expected to handle now, within the businesses the agent assembled.

Every read is the person's own through the runtime queries; the two ids in the result are only
for the turn's other tools, which authorize again."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.connection import platform_shared_latch
from agent_platform_api.request_scope import request_read_memo
from agent_platform_api.runtime.domain import BusinessInstance, RuntimeConflict, RuntimeNotFound
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.query_models import TaskInteraction
from agent_platform_api.runtime.tasks import HumanTask, TimeLimitStatus, handler_ids
from agent_platform_api.runtime.time_limits import task_status, utcnow

from .agent_session import MAX_TOOL_RESULT_BYTES
from .context import LayeredContext
from .errors import AgentError
from .session_time import platform_zone

MAX_DETAILED = 10
NONE_NOTE = "当前没有需要你办理的待办"
ACTION_LABELS = {
    "claim": "认领",
    "release": "释放",
    "complete": "完成",
    "submit": "提交",
    "approve": "批准",
    "reject": "驳回",
    "return": "退回补录",
    "transfer": "转交",
    "delegate": "委派",
    "add_participant": "加签",
    "withdraw": "撤回",
    "cancel": "取消实例",
}
_OPEN = ("unclaimed", "assigned", "in_progress")

Scope = frozenset[tuple[UUID, UUID]]


@dataclass(frozen=True)
class QueryTarget:
    """A targeted Query tool of the turn: what it can be pointed at."""

    tool: str
    business_id: UUID
    version_id: UUID
    # None: it reads instances; else it reads tasks of these nodes
    nodes: frozenset[str] | None


@dataclass(frozen=True)
class OfferedTargets:
    queries: tuple[QueryTarget, ...] = ()
    # task id -> the actions the turn's offer tools can propose on it
    actions: Mapping[str, frozenset[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class MyTasks:
    result: dict[str, Any]
    ledger: dict[str, Any]
    # tool name -> ids that tool accepts in this turn
    found: Mapping[str, frozenset[str]]


def business_scope(context: LayeredContext) -> Scope:
    """(business, version) of the agent's assembled business capabilities in this turn."""
    return frozenset(
        (item.reference.business_id, item.reference.business_version_id)
        for item in context.layers[2].items
        if getattr(item, "enterprise_parameters", None) is None
    )


def offered_targets(tools: tuple[Any, ...], context: LayeredContext) -> OfferedTargets:
    queries: list[QueryTarget] = []
    actions: dict[str, set[str]] = {}
    for tool in tools:
        if not tool.targeted:
            continue
        reference = tool.capability.reference
        projections: list[Any] = [
            item.projection
            for item in context.layers[3].items
            if item.publication_id == reference.publication_id
        ]
        if tool.kind == "Query":
            nodes = frozenset(p.task.node_id for p in projections if hasattr(p, "task"))
            if nodes or any(hasattr(p, "summary") for p in projections):
                queries.append(
                    QueryTarget(
                        tool.name,
                        reference.business_id,
                        reference.business_version_id,
                        nodes or None,
                    )
                )
            continue
        offered = set(tool.parameters["properties"]["target_id"]["enum"])
        for projection in projections:
            if hasattr(projection, "task") and str(projection.task.id) in offered:
                actions.setdefault(str(projection.task.id), set()).update(
                    a.action for a in projection.actions if a.enabled
                )
    return OfferedTargets(tuple(queries), {k: frozenset(v) for k, v in actions.items()})


def _local(moment: datetime) -> str:
    return moment.astimezone(platform_zone()[0]).strftime("%Y-%m-%d %H:%M")


def _urgency(item: tuple[HumanTask, BusinessInstance, TimeLimitStatus | None]) -> tuple[Any, ...]:
    """Overdue first, then due soonest, then newest."""
    task, _instance, limit = item
    return (
        not (limit and limit.overdue),
        limit.due_at if limit else datetime.max.replace(tzinfo=UTC),
        -task.created_at.timestamp(),
    )


class MyTaskList:
    def __init__(self, queries: RuntimeQueries, *, clock: Callable[[], datetime] = utcnow) -> None:
        self.queries, self.clock = queries, clock

    def read(self, subject: Subject, scope: Scope, offered: OfferedTargets) -> MyTasks:
        try:
            with platform_shared_latch(), request_read_memo():
                return self._read(subject, scope, offered)
        except AccessDeniedError as error:
            raise AgentError("my_tasks_access_denied") from error

    def _read(self, subject: Subject, scope: Scope, offered: OfferedTargets) -> MyTasks:
        mine = sorted(self._mine(subject, scope), key=_urgency)
        total = len(mine)
        rows: list[dict[str, Any]] = []
        listed: list[str] = []
        found: dict[str, set[str]] = {}
        for task, instance, _limit in mine:
            if len(rows) == MAX_DETAILED:
                break
            try:
                view = self.queries.interaction(task.id, subject)
            except (AccessDeniedError, RuntimeConflict, RuntimeNotFound):
                total -= 1  # it disappeared between the reads
                continue
            if view.task.state not in _OPEN:
                total -= 1
                continue
            rows.append(self._row(view, instance, offered, found))
            listed.append(str(task.id))
        return self._bounded(total, rows, listed, found)

    def _mine(
        self, subject: Subject, scope: Scope
    ) -> list[tuple[HumanTask, BusinessInstance, TimeLimitStatus | None]]:
        """Open tasks in scope whose reminder would go to this person."""
        tasks: list[HumanTask] = []
        after: UUID | None = None
        while True:
            page = self.queries.my_work(subject, after_id=after, open_only=True)
            tasks.extend(page.items)
            if page.next_cursor is None:
                break
            after = page.next_cursor
        human = self.queries.human
        instances: dict[UUID, BusinessInstance] = {}
        result = []
        now = self.clock()
        for task in tasks:
            if task.state not in _OPEN or subject.id not in handler_ids(
                task.state,
                task.candidate_ids,
                ((p.user_id, p.state, p.delegate_id) for p in task.participants),
            ):
                continue
            with human.tasks.transaction():
                if task.instance_id not in instances:
                    instances[task.instance_id] = human.runtime.instance(task.instance_id)
                instance = instances[task.instance_id]
                if (instance.business_id, instance.version_id) not in scope:
                    continue
                blueprint = human.versions.version(
                    instance.business_id, instance.version_id
                ).blueprint
            result.append((task, instance, task_status(task, blueprint, now)))
        return result

    @staticmethod
    def _row(
        view: TaskInteraction,
        instance: BusinessInstance,
        offered: OfferedTargets,
        found: dict[str, set[str]],
    ) -> dict[str, Any]:
        task, summary = view.task, view.summary
        row: dict[str, Any] = {"业务": summary.business_name, "环节": view.node_name}
        if summary.applicant_name:
            row["申请人"] = summary.applicant_name
        if summary.created_at:
            row["发起时间"] = _local(summary.created_at)
        row["状态"] = (
            "被退回，待办理"
            if view.returned
            else "待认领"
            if task.state == "unclaimed"
            else "待办理"
        )
        row["摘要"] = [{"名称": i.label, "值": i.value} for i in summary.summary_items or ()]
        if task.time_limit:
            row["时限"] = {
                "到期时间": _local(task.time_limit.due_at),
                "是否超时": task.time_limit.overdue,
            }
        if view.returned:
            last = view.returned.items[-1]
            row["退回"] = {
                "环节": view.returned.node_name,
                "处理人": last.handler_name or "处理人",
                "原因": last.comment,
            }
        task_id = str(task.id)
        offered_actions = offered.actions.get(task_id, frozenset())
        actions = [
            ACTION_LABELS[a.action]
            for a in view.actions
            if a.enabled and a.action in offered_actions
        ]
        instance_id: str | None = None
        task_tool = False
        for target in offered.queries:
            if (target.business_id, target.version_id) != (
                instance.business_id,
                instance.version_id,
            ):
                continue
            if target.nodes is None:
                instance_id = str(instance.id)
                found.setdefault(target.tool, set()).add(instance_id)
            elif task.node_id in target.nodes:
                task_tool = True
                found.setdefault(target.tool, set()).add(task_id)
        if actions:
            row["可办理"] = actions
        if instance_id or task_tool:
            row["查询目标"] = instance_id or task_id
        if actions:
            row["办理目标"] = task_id
        return row

    @staticmethod
    def _bounded(
        total: int, rows: list[dict[str, Any]], listed: list[str], found: dict[str, set[str]]
    ) -> MyTasks:
        def result() -> dict[str, Any]:
            value: dict[str, Any] = {"待办总数": total, "待办": rows}
            if not total:
                value["说明"] = NONE_NOTE
            elif total > len(rows):
                value["说明"] = f"共 {total} 条，仅列出最紧急的 {len(rows)} 条"
            return value

        while (
            rows and len(json.dumps(result(), ensure_ascii=False).encode()) > MAX_TOOL_RESULT_BYTES
        ):
            rows.pop()
            listed.pop()
        return MyTasks(
            result(),
            {"待办总数": total, "task_ids": listed},
            {tool: frozenset(ids) for tool, ids in found.items()},
        )
