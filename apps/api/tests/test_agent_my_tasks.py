"""CR-AGENT-MY-TASKS-20261223: the `list_my_tasks` session tool."""

import json
import re
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from test_agent_session import (
    ScriptedHost,
    _real_query_capability,
    capability,
    context,
    make_worker,
    reply,
    stamped,
)

from agent_platform_api.agent.agent_session import (
    LIST_MY_TASKS,
    build_tools,
    fixed_tools,
    offered_fixed_tool_names,
    resolve_tool,
    tools_hash,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.my_tasks import (
    ACTION_LABELS,
    MyTaskList,
    OfferedTargets,
    QueryTarget,
    business_scope,
    offered_targets,
)
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import TaskActionName, TimeLimit
from agent_platform_api.runtime.reminders import ReminderWorker
from agent_platform_api.runtime.tasks import HumanTask, TaskParticipant, handler_ids
from agent_platform_api.runtime.time_limits import task_status

NOW = datetime(2026, 12, 23, 4, 0, tzinfo=UTC)
BUSINESS, VERSION = uuid4(), uuid4()
ME, OTHER = uuid4(), uuid4()
SCOPE = frozenset({(BUSINESS, VERSION)})
BLUEPRINT: Any = SimpleNamespace(
    runtime_definition=SimpleNamespace(
        human_tasks=(
            SimpleNamespace(node_id="approve", time_limit=TimeLimit(amount=1, unit="day")),
            SimpleNamespace(node_id="rework", time_limit=None),
        )
    )
)
UUID_TEXT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def task(
    state: str = "assigned",
    *,
    node: str = "approve",
    who: UUID | None = ME,
    participant: str = "active",
    delegate: UUID | None = None,
    candidates: tuple[UUID, ...] = (),
    age_hours: float = 1,
    instance: UUID | None = None,
) -> HumanTask:
    return HumanTask(
        id=uuid4(),
        instance_id=instance or uuid4(),
        engine_task_id=str(uuid4()),
        node_id=node,
        state=state,  # type: ignore[arg-type]
        participants=()
        if who is None
        else (TaskParticipant(id=uuid4(), user_id=who, state=participant, delegate_id=delegate),),  # type: ignore[arg-type]
        candidate_ids=candidates,
        revision=1,
        created_at=NOW - timedelta(hours=age_hours),
        updated_at=NOW - timedelta(hours=age_hours),
    )


class Queries:
    """The person's own reads: every task given here is readable by them."""

    def __init__(
        self,
        tasks: list[HumanTask],
        *,
        versions: dict[UUID, UUID] | None = None,
        returned: dict[UUID, str] | None = None,
        actions: tuple[str, ...] = ("approve", "reject"),
        gone: frozenset[UUID] = frozenset(),
        page: int = 100,
    ) -> None:
        self.tasks, self.versions_of = tasks, versions or {}
        self.returned, self.actions_on, self.gone, self.page = returned or {}, actions, gone, page
        self.human = SimpleNamespace(
            tasks=SimpleNamespace(transaction=nullcontext),
            runtime=SimpleNamespace(instance=self.instance),
            versions=SimpleNamespace(version=lambda *_a: SimpleNamespace(blueprint=BLUEPRINT)),
        )

    def instance(self, instance_id: UUID) -> Any:
        return SimpleNamespace(
            id=instance_id,
            business_id=BUSINESS,
            version_id=self.versions_of.get(instance_id, VERSION),
        )

    def my_work(self, _subject: Subject, *, after_id: UUID | None, open_only: bool) -> Any:
        assert open_only
        start = 0 if after_id is None else [t.id for t in self.tasks].index(after_id) + 1
        rows = self.tasks[start : start + self.page]
        more = start + self.page < len(self.tasks)
        return SimpleNamespace(items=tuple(rows), next_cursor=rows[-1].id if more else None)

    def interaction(self, task_id: UUID, _subject: Subject) -> Any:
        if task_id in self.gone:
            raise AccessDeniedError()
        row = next(t for t in self.tasks if t.id == task_id)
        returned = self.returned.get(task_id)
        return SimpleNamespace(
            task=row.model_copy(update={"time_limit": task_status(row, BLUEPRINT, NOW)}),
            node_name={"approve": "方案部审批", "rework": "业务员返工"}[row.node_id],
            summary=SimpleNamespace(
                business_name="采购业务",
                applicant_name="陈少如",
                created_at=NOW - timedelta(days=2),
                summary_items=(SimpleNamespace(label="事项", value="采购笔记本"),),
            ),
            actions=tuple(SimpleNamespace(action=a, enabled=True) for a in self.actions_on),
            returned=None
            if returned is None
            else SimpleNamespace(
                node_name="方案部审批",
                items=(SimpleNamespace(handler_name="王经理", comment=returned),),
            ),
        )


NOTHING_OFFERED = OfferedTargets()


def read(queries: Queries, offered: OfferedTargets = NOTHING_OFFERED, user: UUID = ME) -> Any:
    return MyTaskList(queries, clock=lambda: NOW).read(  # type: ignore[arg-type]
        Subject(user, SubjectKind.HUMAN), SCOPE, offered
    )


@pytest.mark.parametrize(
    ("state", "who", "participant", "delegate", "expected"),
    [
        ("unclaimed", None, "active", None, {OTHER}),
        ("assigned", ME, "active", None, {ME}),
        ("in_progress", OTHER, "delegated", ME, {ME}),
        ("in_progress", OTHER, "waiting", None, set()),
        ("assigned", ME, "completed", None, set()),
    ],
)
def test_the_reminder_and_the_list_agree_on_whose_task_it_is(
    state: str, who: UUID | None, participant: str, delegate: UUID | None, expected: set[UUID]
) -> None:
    candidates = [OTHER] if state == "unclaimed" else []
    rows = [] if who is None else [(who, participant, delegate)]
    assert handler_ids(state, candidates, rows) == expected

    class Connection:
        def execute(self, sql: str, params: tuple[Any, ...]) -> Any:
            if "platform_users" in sql:
                return iter([(person,) for person in params[0]])
            # the reminder's own query already keeps active and delegated participants only
            return iter([r for r in rows if r[1] in ("active", "delegated")])

    reminded = ReminderWorker._handlers(Connection(), uuid4(), state, candidates)
    assert set(reminded) == expected


def test_only_the_tasks_this_person_must_act_on_within_the_agents_scope() -> None:
    mine = task()
    claimable = task("unclaimed", who=None, candidates=(ME,), age_hours=2)
    delegated_to_me = task("in_progress", who=OTHER, participant="delegated", delegate=ME)
    other_version = task()
    queries = Queries(
        [
            mine,
            claimable,
            delegated_to_me,
            task(who=OTHER),  # claimed by someone else (an administrator or applicant reads it)
            task("unclaimed", who=None, candidates=(OTHER,)),
            task("in_progress", who=ME, participant="delegated", delegate=OTHER),
            task("completed", participant="completed"),
            task("intervention_required"),
            other_version,
        ],
        versions={other_version.instance_id: uuid4()},
        page=2,
    )
    listed = read(queries)
    assert set(listed.ledger["task_ids"]) == {str(t.id) for t in (mine, claimable, delegated_to_me)}
    assert listed.result["待办总数"] == 3
    assert {row["状态"] for row in listed.result["待办"]} == {"待办理", "待认领"}


def test_overdue_first_then_due_soonest_then_newest_and_at_most_ten_in_detail() -> None:
    overdue = task(age_hours=30)
    due_soon, due_later = task(age_hours=20), task(age_hours=2)
    newest, older = task(node="rework", age_hours=1), task(node="rework", age_hours=9)
    rest = [task(node="rework", age_hours=100 + i) for i in range(8)]
    listed = read(Queries([older, due_later, *rest, newest, overdue, due_soon]))
    assert listed.ledger["task_ids"][:5] == [
        str(t.id) for t in (overdue, due_soon, due_later, newest, older)
    ]
    assert listed.result["待办总数"] == 13 and len(listed.result["待办"]) == 10
    assert listed.result["说明"] == "共 13 条，仅列出最紧急的 10 条"
    assert listed.result["待办"][0]["时限"]["是否超时"] is True
    assert "时限" not in listed.result["待办"][3]


def test_none_and_a_task_that_disappears_between_the_reads() -> None:
    nothing = read(Queries([task(who=OTHER)]))
    assert nothing.result == {"待办总数": 0, "待办": [], "说明": "当前没有需要你办理的待办"}
    lost, kept = task(), task(age_hours=3)
    listed = read(Queries([lost, kept], gone=frozenset({lost.id})))
    assert listed.result["待办总数"] == 1 and listed.ledger["task_ids"] == [str(kept.id)]
    assert "说明" not in listed.result


def test_a_row_reads_in_business_language_with_the_return_reason_and_offered_ids() -> None:
    row = task(node="rework")
    offered = OfferedTargets(
        queries=(QueryTarget("query_1", BUSINESS, VERSION, None),),
        actions={str(row.id): frozenset({"approve", "claim"})},
    )
    listed = read(Queries([row], returned={row.id: "利率太少"}), offered)
    (item,) = listed.result["待办"]
    assert item == {
        "业务": "采购业务",
        "环节": "业务员返工",
        "申请人": "陈少如",
        "发起时间": "2026-12-21 12:00",
        "状态": "被退回，待办理",
        "摘要": [{"名称": "事项", "值": "采购笔记本"}],
        "退回": {"环节": "方案部审批", "处理人": "王经理", "原因": "利率太少"},
        "可办理": ["批准"],  # reject is not offered by this agent
        "查询目标": str(row.instance_id),
        "办理目标": str(row.id),
    }
    assert listed.found == {"query_1": frozenset({str(row.instance_id)})}
    text = json.dumps({k: v for k, v in item.items() if not k.endswith("目标")}, ensure_ascii=False)
    assert not UUID_TEXT.search(text) and "assigned" not in text and "rework" not in text
    assert listed.ledger == {"待办总数": 1, "task_ids": [str(row.id)]}
    assert "利率太少" not in json.dumps(listed.ledger, ensure_ascii=False)


def test_ids_no_tool_accepts_are_left_out() -> None:
    row = task()
    (item,) = read(Queries([row])).result["待办"]
    assert not {"查询目标", "办理目标", "可办理"} & set(item)
    # a task query only: its target is the task, and only for its own node
    by_node = OfferedTargets((QueryTarget("query_2", BUSINESS, VERSION, frozenset({"approve"})),))
    listed = read(Queries([row]), by_node)
    assert listed.result["待办"][0]["查询目标"] == str(row.id)
    assert listed.found == {"query_2": frozenset({str(row.id)})}
    elsewhere = OfferedTargets((QueryTarget("query_2", BUSINESS, VERSION, frozenset({"x"})),))
    assert "查询目标" not in read(Queries([row]), elsewhere).result["待办"][0]


def test_every_task_action_has_a_chinese_label() -> None:
    assert set(ACTION_LABELS) == set(TaskActionName.__args__)


def business_capability(kind: str = "Query") -> Any:
    item = capability(kind)
    item.reference.business_id, item.reference.business_version_id = BUSINESS, VERSION
    return item


def test_scope_and_targets_come_from_the_turns_own_context() -> None:
    query, offer = business_capability(), business_capability("Action")
    external = business_capability()
    external.enterprise_parameters = {"type": "object", "properties": {}}
    external.reference.business_id = uuid4()
    instance, mine = uuid4(), uuid4()
    runtime = [
        SimpleNamespace(
            publication_id=query.reference.publication_id,
            projection=SimpleNamespace(summary=stamped(), id=instance),
        ),
        SimpleNamespace(
            publication_id=offer.reference.publication_id,
            projection=SimpleNamespace(
                task=SimpleNamespace(id=mine, revision=1),
                summary=stamped(),
                node_name="审批",
                fields=(),
                actions=(
                    SimpleNamespace(action="approve", enabled=True, eligible_target_ids=()),
                    SimpleNamespace(action="reject", enabled=False, eligible_target_ids=()),
                ),
            ),
        ),
    ]
    view = context([query, offer, external], runtime)
    assert business_scope(view) == SCOPE
    targets = offered_targets(build_tools(view), view)
    assert targets.queries == (QueryTarget("query_1", BUSINESS, VERSION, None),)
    assert targets.actions == {str(mine): frozenset({"approve"})}


def test_the_tool_is_offered_only_with_the_flag_and_declares_no_parameters() -> None:
    assert LIST_MY_TASKS not in offered_fixed_tool_names(True, True, None)
    assert LIST_MY_TASKS in offered_fixed_tool_names(False, False, (), my_tasks=True)
    (tool,) = [t for t in fixed_tools(False, False, (), my_tasks=True)]
    assert tool["parameters"] == {"type": "object", "properties": {}, "additionalProperties": False}
    assert "向用户不说ID" in str(tool["description"])


def session(frames: list[dict[str, Any]], *, wired: bool = True, business: bool = True) -> Any:
    """A real worker with a scripted model host, a real list over the fake reads."""
    real = _real_query_capability()
    query = real.model_copy(
        update={
            "reference": real.reference.model_copy(
                update={"business_id": BUSINESS, "business_version_id": VERSION}
            ),
            **({} if business else {"enterprise_parameters": {"type": "object", "properties": {}}}),
        }
    )
    offered = uuid4()
    runtime = (
        SimpleNamespace(
            publication_id=query.reference.publication_id,
            projection=SimpleNamespace(summary=stamped(), id=offered),
        ),
    )
    host = ScriptedHost(frames)
    reads = Queries([])
    worker, turns, records = make_worker(
        host,
        lambda *_a, **_k: reply("好"),
        SimpleNamespace(),
        query=query,
        runtime=runtime,
        my_tasks=MyTaskList(reads, clock=lambda: NOW) if wired else None,  # type: ignore[arg-type]
    )
    # the person's open task is not among the query tool's offered targets
    row = task(who=turns.turn.owner_id)
    reads.tasks.append(row)
    return worker, turns, records, host, row


CALL = {"type": "tool_request", "id": "t1", "name": LIST_MY_TASKS, "args": {}}


def test_all_the_places_that_offer_and_dispatch_the_tool_agree() -> None:
    worker, turns, records, host, row = session([CALL])
    worker.run(turns.turn.id)
    names = [t["name"] for t in host.start["tools"]]
    assert names[-1] == LIST_MY_TASKS
    assert "调用 list_my_tasks，不要用关键词查找" in host.start["system"]
    (run,) = records.rows["add_run"]
    tools = build_tools(worker.routing._context_under_shared_latch())
    assert run["tools_hash"] == tools_hash(tools, tuple(host.start["tools"][len(tools) :]))
    (call,) = records.rows["add_attachment_call"]
    assert (call["tool_name"], call["status"], call["input"]) == (LIST_MY_TASKS, "ok", {})
    assert call["result"] == {"待办总数": 1, "task_ids": [str(row.id)]}


@pytest.mark.parametrize(("wired", "business"), [(False, True), (True, False)])
def test_not_offered_without_the_reader_or_a_business_capability(
    wired: bool, business: bool
) -> None:
    worker, turns, records, host, _row = session([], wired=wired, business=business)
    worker.run(turns.turn.id)
    assert LIST_MY_TASKS not in [t["name"] for t in host.start["tools"]]
    assert "list_my_tasks，不要" not in host.start["system"]


def test_a_returned_query_id_is_accepted_and_any_other_is_refused() -> None:
    frames = [CALL]
    worker, turns, records, host, row = session(frames)
    seen: list[Any] = []
    worker._governed_query = lambda call, tool, target, *a: seen.append(target) or {"result": {}}
    frames.append(
        {"type": "tool_request", "id": "t2", "name": "query_1", "args": {"target_id": "PLACE"}}
    )
    frames[1]["args"]["target_id"] = str(row.instance_id)
    frames.append(
        {"type": "tool_request", "id": "t3", "name": "query_1", "args": {"target_id": str(row.id)}}
    )
    replies: list[Any] = []

    def run_turn(start: Any, *, on_http: Any, on_tool: Any, cancelled: Any) -> Any:
        replies.extend(on_tool(frame) for frame in frames)
        return {"end": {}}

    host.run_turn = run_turn  # type: ignore[method-assign]
    worker.run(turns.turn.id)
    assert seen == [row.instance_id]
    assert replies[2] == {"error": "session_tool_target_unavailable"}


@pytest.mark.parametrize("args", [{}, {"target_id": "a", "keyword": "b"}])
def test_an_ambiguous_query_call_tells_the_model_what_to_do(args: dict[str, str]) -> None:
    worker, turns, _records, host, _row = session([])
    replies: list[Any] = []

    def run_turn(start: Any, *, on_http: Any, on_tool: Any, cancelled: Any) -> Any:
        replies.append(
            on_tool({"type": "tool_request", "id": "t", "name": "query_1", "args": args})
        )
        return {"end": {}}

    host.run_turn = run_turn  # type: ignore[method-assign]
    worker.run(turns.turn.id)
    assert replies == [
        {"error": "需要且只能填写 target_id 或 keyword 之一；查用户自己的待办请用 list_my_tasks"}
    ]
    tools = build_tools(worker.routing._context_under_shared_latch())
    with pytest.raises(AgentError, match="session_tool_input_invalid"):
        resolve_tool(tools, "query_1", args)
