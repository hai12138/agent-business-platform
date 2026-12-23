"""CR-RETURN-REASON-20261223: which rejection or return a task comes from."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from agent_platform_api.runtime.returns import ReturnCommand, Returned, returned_from
from agent_platform_api.runtime.tasks import HumanTask

T0 = datetime(2026, 12, 23, 8, tzinfo=UTC)
INSTANCE = uuid4()


def blueprint(**targets: dict[str, str | None]) -> Any:
    """node -> {action: target}"""
    return SimpleNamespace(
        runtime_definition=SimpleNamespace(
            human_tasks=tuple(
                SimpleNamespace(
                    node_id=node,
                    actions=tuple(
                        SimpleNamespace(action=action, target_node_id=target)
                        for action, target in actions.items()
                    ),
                )
                for node, actions in targets.items()
            )
        )
    )


FLOW = blueprint(
    submit={"submit": None},
    rework={"submit": None},
    approve={"approve": "boss", "reject": "rework"},
    boss={"approve": None, "return": "submit"},
    other={"complete": None},
)


def task(node: str, minute: int, done: int | None = None) -> HumanTask:
    at = T0 + timedelta(minutes=done if done is not None else minute)
    return HumanTask(
        id=uuid4(),
        instance_id=INSTANCE,
        engine_task_id=f"{node}-{minute}",
        node_id=node,
        state="completed" if done is not None else "assigned",
        revision=1,
        created_at=T0 + timedelta(minutes=minute),
        updated_at=at,
    )


def command(
    source: HumanTask, action: str, comment: str = "", event: str = "task.completed"
) -> ReturnCommand:
    return ReturnCommand(source.id, action, event, "rejected", comment, uuid4(), source.updated_at)


def reasons(found: Returned | None) -> list[str] | None:
    return None if found is None else [c.comment for c in found.commands]


def test_a_rejection_reaches_the_rework_task_it_creates() -> None:
    submit, approve = task("submit", 0, 5), task("approve", 5, 10)
    rework = task("rework", 10)
    commands = (command(approve, "reject", "利率太少"),)
    found = returned_from(FLOW, rework, (submit, approve, rework), commands)
    assert found is not None and found.source == approve and reasons(found) == ["利率太少"]
    assert found.completing.action == "reject" and found.completing.outcome == "rejected"
    # it keeps it after it finishes, and after any later step was created
    finished = rework.model_copy(
        update={"state": "completed", "updated_at": T0 + timedelta(minutes=20)}
    )
    later = task("approve", 20)
    assert reasons(returned_from(FLOW, finished, (submit, approve, finished, later), commands))


def test_a_return_straight_back_to_the_same_submit_node() -> None:
    first = task("submit", 0, 5)
    boss = task("boss", 5, 10)
    again = task("submit", 10)
    commands = (command(boss, "return", "缺合同"),)
    assert reasons(returned_from(FLOW, again, (first, boss, again), commands)) == ["缺合同"]
    assert returned_from(FLOW, first, (first, boss, again), commands) is None


def test_only_the_current_rounds_reason_shows_and_an_old_one_never_reaches_the_approver() -> None:
    a1, r1 = task("approve", 0, 5), task("rework", 5, 10)
    a2 = task("approve", 10, 15)
    r2 = task("rework", 15)
    commands = (command(a1, "reject", "第一次"), command(a2, "reject", "第二次"))
    tasks = (a1, r1, a2, r2)
    assert reasons(returned_from(FLOW, r2, tasks, commands)) == ["第二次"]
    assert reasons(returned_from(FLOW, r1, tasks, commands)) == ["第一次"]
    # after the resubmission the approver's new task is not itself "returned"
    resubmitted = (a1, r1, task("approve", 10))
    assert returned_from(FLOW, resubmitted[2], resubmitted, commands) is None


def test_an_approval_path_returns_nothing() -> None:
    approve, boss = task("approve", 0, 5), task("boss", 5)
    assert returned_from(FLOW, boss, (approve, boss), ()) is None
    delegated = command(approve, "reject", "代理意见", "task.delegation_resolved")
    final = ReturnCommand(approve.id, "approve", "task.completed", "ok", "", uuid4(), T0)
    assert returned_from(FLOW, boss, (approve, boss), (delegated, final)) is None


def test_without_a_human_target_the_rejection_must_be_the_step_just_before() -> None:
    gateway = blueprint(
        submit={"submit": None},
        approve={"approve": "gate", "reject": "gate"},
        other={"complete": None},
    )
    for flow in (gateway, blueprint(submit={}, approve={"reject": None}, other={})):
        approve, again = task("approve", 0, 5), task("submit", 5)
        commands = (command(approve, "reject", "重填"),)
        assert reasons(returned_from(flow, again, (approve, again), commands)) == ["重填"]
        # something else finished in between: it is not certain the rejection led here
        between, later = task("other", 1, 7), task("submit", 8)
        assert returned_from(flow, later, (approve, between, later), commands) is None


def test_a_parallel_branch_finishing_between_does_not_hide_an_explicit_target() -> None:
    approve, parallel = task("approve", 0, 5), task("other", 0, 7)
    rework = task("rework", 8)
    commands = (command(approve, "reject", "改"),)
    assert reasons(returned_from(FLOW, rework, (approve, parallel, rework), commands)) == ["改"]
    # an explicit target elsewhere never matches, even right after
    elsewhere = task("submit", 8)
    assert returned_from(FLOW, elsewhere, (approve, parallel, elsewhere), commands) is None


def test_every_succeeded_comment_of_the_returning_task_is_listed_oldest_first() -> None:
    approve, rework = task("approve", 0, 5), task("rework", 5)
    delegate = ReturnCommand(
        approve.id, "reject", "task.delegation_resolved", "rejected", "代理：不行", uuid4(), T0
    )
    owner = command(approve, "reject", "确认驳回")
    found = returned_from(FLOW, rework, (approve, rework), (owner, delegate))
    assert reasons(found) == ["代理：不行", "确认驳回"]
    assert found is not None and found.completing == owner
