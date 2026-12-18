"""A user who can see many instances never makes a turn fail: each tool gets at most 30 targets."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent import router as router_module
from agent_platform_api.agent.context import IN_PROGRESS_STATES, MAX_TARGETS
from agent_platform_api.agent.router import AgentRouter

BUSINESS, VERSION, NODE = uuid4(), uuid4(), "review"
NOW = datetime(2026, 12, 18, tzinfo=UTC)


@pytest.fixture(autouse=True)
def plain_contexts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(router_module, "RuntimeContext", lambda **fields: SimpleNamespace(**fields))


def instance(state: str, age: int, version: UUID = VERSION) -> Any:
    return SimpleNamespace(
        id=uuid4(), version_id=version, workflow_state=state, business_id=BUSINESS,
        updated_at=NOW - timedelta(minutes=age),
    )  # fmt: skip


def page(items: list[Any]) -> Any:
    return SimpleNamespace(items=tuple(items), next_cursor=None)


def instance_router(items: list[Any]) -> tuple[AgentRouter, list[UUID], list[UUID]]:
    prefetched: list[UUID] = []
    projected: list[UUID] = []

    def query(publication: UUID, body: Any, **_: Any) -> Any:
        projected.append(body.target_id)
        return SimpleNamespace(target=body.target_id)

    router = AgentRouter.__new__(AgentRouter)
    router.queries = SimpleNamespace(  # type: ignore[assignment]
        queries=SimpleNamespace(
            instances=lambda subject, **_: page(items),
            prefetch_instance_tasks=lambda subject, business, targets: prefetched.extend(targets),
        ),
        query=query,
    )
    return router, prefetched, projected


def test_130_visible_instances_give_30_targets_with_every_running_one_first() -> None:
    running = [instance("running", age) for age in range(0, 32, 2)]  # 16
    completed = [instance("completed", 1000 + age) for age in range(7)]
    cancelled = [instance("cancelled", 2000 + age) for age in range(107)]
    foreign = [instance("running", 0, version=uuid4())]  # another version never counts
    everything = [*cancelled, *completed, *foreign, *running]
    router, prefetched, projected = instance_router(everything)
    contexts = router._query_targets(
        uuid4(), BUSINESS, VERSION, "instance", None, SimpleNamespace(), uuid4(), {}
    )
    assert len(contexts) == len(projected) == len(prefetched) == MAX_TARGETS
    assert set(projected[:16]) == {item.id for item in running}
    assert projected[16:] == [item.id for item in completed] + [
        item.id for item in cancelled[: MAX_TARGETS - 16 - len(completed)]
    ]
    assert not {item.id for item in foreign} & set(projected)


def test_the_selection_matches_what_the_model_is_offered() -> None:
    assert MAX_TARGETS == 30 and "running" in IN_PROGRESS_STATES
    from agent_platform_api.agent import agent_session

    assert agent_session.MAX_TARGETS == MAX_TARGETS


def test_a_listing_under_the_limit_projects_everything_in_progress_first() -> None:
    items = [instance("completed", 5), instance("running", 50), instance("completed", 1)]
    router, _, projected = instance_router(items)
    router._query_targets(
        uuid4(), BUSINESS, VERSION, "instance", None, SimpleNamespace(), uuid4(), {}
    )
    assert projected == [items[1].id, items[2].id, items[0].id]


def work_router(count: int) -> tuple[AgentRouter, list[Any], list[UUID]]:
    instances = {}
    tasks = []
    for index in range(count):
        item = instance("running", index)
        instances[item.id] = item
        tasks.append(SimpleNamespace(id=uuid4(), node_id=NODE, instance_id=item.id))
    inspected: list[UUID] = []

    def inspect(publication: UUID, target: Any, **_: Any) -> Any:
        inspected.append(target.task_id)
        return SimpleNamespace(interaction=SimpleNamespace(task=target.task_id))

    router = AgentRouter.__new__(AgentRouter)
    router.actions = SimpleNamespace(  # type: ignore[assignment]
        queries=SimpleNamespace(
            my_work=lambda subject, **_: page(tasks),
            human=SimpleNamespace(
                runtime=SimpleNamespace(instance=lambda identifier: instances[identifier])
            ),
        ),
        inspect=inspect,
    )
    return router, tasks, inspected


def test_more_than_30_matching_tasks_are_bounded_newest_first() -> None:
    router, tasks, inspected = work_router(45)
    contexts = router._tasks(uuid4(), BUSINESS, VERSION, NODE, SimpleNamespace(), uuid4(), {})
    assert len(contexts) == len(inspected) == MAX_TARGETS
    assert inspected == [task.id for task in tasks[:MAX_TARGETS]]  # ages 0..29: the newest


def test_start_deployments_are_capped() -> None:
    deployments = [SimpleNamespace(id=uuid4(), version_id=VERSION, ready=True) for _ in range(40)]
    inspected: list[Any] = []
    router = AgentRouter.__new__(AgentRouter)
    router.actions = SimpleNamespace(  # type: ignore[assignment]
        queries=SimpleNamespace(deployments=lambda subject, **_: page(deployments)),
        inspect=lambda publication, target, **_: (
            inspected.append(target) or SimpleNamespace(interaction=SimpleNamespace())
        ),
    )
    assert (
        len(router._starts(uuid4(), BUSINESS, VERSION, SimpleNamespace(), uuid4(), {}))
        == MAX_TARGETS
    )


def test_the_runtime_layer_keeps_every_capability_and_never_exceeds_100() -> None:
    groups = [tuple(f"c{c}-{i}" for i in range(30)) for c in range(5)]  # 150 in all
    groups.append(("only-one",))
    kept = AgentRouter._bounded(groups)  # type: ignore[arg-type]
    assert len(kept) == 100
    assert "only-one" in kept
    for c in range(5):
        assert any(item.startswith(f"c{c}-") for item in kept)
    # priority order inside each capability, grouped by capability
    assert [item for item in kept if item.startswith("c0-")] == [f"c0-{i}" for i in range(20)]
    small = [("a", "b"), ("c",)]
    assert AgentRouter._bounded(small) == ("a", "b", "c")  # type: ignore[arg-type]
