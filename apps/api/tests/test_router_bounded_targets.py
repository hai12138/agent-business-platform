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


# --- keyword lookup over the same population (CR-AGENT-TARGET-LOOKUP item 2) ------------------

from agent_platform_api.agent.router import TargetSearch  # noqa: E402
from agent_platform_api.authorization.domain import Subject, SubjectKind  # noqa: E402
from agent_platform_api.authorization.errors import AccessDeniedError  # noqa: E402

USER = Subject(uuid4(), SubjectKind.HUMAN)


def search_router(
    items: list[Any], denied: frozenset[UUID] = frozenset()
) -> tuple[AgentRouter, list[UUID]]:
    router, _prefetched, projected = instance_router(items)

    def query(publication: UUID, body: Any, **_: Any) -> Any:
        if body.target_id in denied:
            raise AccessDeniedError()
        projected.append(body.target_id)
        summary = next(item for item in items if item.id == body.target_id)
        summary = SimpleNamespace(
            id=summary.id, business_status_label="办理中", workflow_state=summary.workflow_state,
            created_at=None, updated_at=summary.updated_at,
        )  # fmt: skip
        return SimpleNamespace(summary=summary, secret=str(body.target_id)[:4])

    router.queries.query = query  # type: ignore[attr-defined]
    router._verified_candidate = lambda reference: SimpleNamespace(  # type: ignore[method-assign]
        mapping=SimpleNamespace(operation="instance", node_id=None),
        declaration=SimpleNamespace(kind="Query"),
    )
    return router, projected


REFERENCE = SimpleNamespace(
    publication_id=uuid4(), business_id=BUSINESS, business_version_id=VERSION
)


def population() -> list[Any]:
    running = [instance("running", age) for age in range(16)]
    ended = [instance("cancelled", 1000 + age) for age in range(114)]
    return [*ended, *running]


def test_a_match_ranked_beyond_the_offered_30_is_found() -> None:
    items = population()
    target = items[100]  # an old cancelled instance: far beyond the 30 offered targets
    router, projected = search_router(items)
    found = router.search_targets(
        REFERENCE, "x", subject=USER, trace_id=uuid4(), matches=lambda p: p.summary.id == target.id
    )
    assert found.matches[0][0] == target.id and not found.more
    assert found.scanned > 30 and len(projected) == found.scanned
    assert "更新" in found.matches[0][1] and "办理中" in found.matches[0][1]
    assert target.id.hex[:4] not in found.matches[0][1].replace(
        "-", ""
    )  # a label has no field values


def test_the_scan_limit_is_respected_and_reported() -> None:
    items = population()
    router, projected = search_router(items)
    found = router.search_targets(
        REFERENCE, "x", subject=USER, trace_id=uuid4(), matches=lambda p: False, scan_limit=40
    )
    assert (found.scanned, found.more, found.matches) == (40, True, ())
    assert len(projected) == 40
    everything = router.search_targets(
        REFERENCE, "x", subject=USER, trace_id=uuid4(), matches=lambda p: False
    )
    assert (everything.scanned, everything.more) == (130, False)


def test_the_match_limit_stops_the_search_and_in_progress_come_first() -> None:
    items = population()
    router, projected = search_router(items)
    found = router.search_targets(
        REFERENCE, "x", subject=USER, trace_id=uuid4(), matches=lambda p: True, match_limit=10
    )
    assert len(found.matches) == 10 and found.more and found.scanned == 10
    running_ids = {item.id for item in items if item.workflow_state == "running"}
    assert {identifier for identifier, _ in found.matches} <= running_ids


def test_a_candidate_the_user_may_not_read_is_skipped_and_never_matches() -> None:
    items = population()
    hidden = {items[-1].id, items[-2].id}
    router, projected = search_router(items, frozenset(hidden))
    found = router.search_targets(
        REFERENCE, "x", subject=USER, trace_id=uuid4(), matches=lambda p: True, match_limit=130
    )
    assert not hidden & {identifier for identifier, _ in found.matches}
    assert len(found.matches) == 128
    assert isinstance(found, TargetSearch)


def test_a_capability_that_is_not_an_instance_or_task_query_cannot_search() -> None:
    from agent_platform_api.agent.errors import AgentError

    router, _ = search_router(population())
    router._verified_candidate = lambda reference: SimpleNamespace(  # type: ignore[method-assign]
        mapping=SimpleNamespace(operation="start", node_id=None),
        declaration=SimpleNamespace(kind="Action"),
    )
    with pytest.raises(AgentError, match="router_search_unsupported"):
        router.search_targets(
            REFERENCE, "x", subject=USER, trace_id=uuid4(), matches=lambda p: True
        )
