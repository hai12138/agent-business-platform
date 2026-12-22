from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent import router as router_module
from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.runtime.domain import RuntimeConflict, RuntimeNotFound

BUSINESS = UUID(int=1)
VERSION = UUID(int=2)


@pytest.fixture(autouse=True)
def plain_contexts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        router_module,
        "RuntimeContext",
        lambda publication_id, projection: SimpleNamespace(
            publication_id=publication_id, projection=projection
        ),
    )


def _instance(version: UUID = VERSION, state: str = "running") -> SimpleNamespace:
    return SimpleNamespace(business_id=BUSINESS, version_id=version, workflow_state=state)


def _router(
    denied: set[UUID], instances: dict[UUID, SimpleNamespace] | None = None
) -> tuple[AgentRouter, list[tuple[UUID, UUID | None]], list[UUID]]:
    work_calls: list[tuple[UUID, UUID | None]] = []
    inspected: list[UUID] = []
    tasks = [
        SimpleNamespace(
            id=UUID(int=100 + i), instance_id=UUID(int=900 + i), node_id="a" if i % 2 == 0 else "b"
        )
        for i in range(6)
    ]
    pages = {None: (tasks[:3], UUID(int=500)), UUID(int=500): (tasks[3:], None)}

    def my_work(
        _subject: Subject, *, business_id: UUID, after_id: UUID | None, open_only: bool = False
    ):
        work_calls.append((business_id, after_id))
        items, nxt = pages[after_id]
        return SimpleNamespace(items=items, next_cursor=nxt)

    known = (
        instances if instances is not None else {UUID(int=900 + i): _instance() for i in range(6)}
    )

    def instance(instance_id: UUID) -> SimpleNamespace:
        if instance_id not in known:
            raise RuntimeNotFound("missing")
        return known[instance_id]

    def inspect(publication_id: UUID, target, *, subject, trace_id):  # type: ignore[no-untyped-def]
        inspected.append(target.task_id)
        task = next(item for item in tasks if item.id == target.task_id)
        current = known.get(task.instance_id)
        if current is None:
            raise RuntimeNotFound("missing")
        if (current.business_id, current.version_id) != (BUSINESS, VERSION):
            raise PublicationError("action_target_mismatch")
        if current.workflow_state != "running":
            raise PublicationError("action_not_available")
        if target.task_id in denied:
            raise AccessDeniedError()
        return SimpleNamespace(interaction=f"{publication_id}:{target.task_id}")

    router = AgentRouter.__new__(AgentRouter)
    router.actions = SimpleNamespace(
        queries=SimpleNamespace(
            my_work=my_work, human=SimpleNamespace(runtime=SimpleNamespace(instance=instance))
        ),
        inspect=inspect,
    )  # type: ignore[assignment]
    return router, work_calls, inspected


def _run(router: AgentRouter, listings: dict, publication: int, node: str) -> list[str]:  # type: ignore[type-arg]
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    return [
        str(item.projection)  # type: ignore[attr-defined]
        for item in router._tasks(
            UUID(int=publication), BUSINESS, VERSION, node, subject, uuid4(), listings
        )  # noqa: SLF001
    ]


def test_my_work_is_listed_once_per_business_and_decisions_are_unchanged() -> None:
    denied = {UUID(int=102)}
    shared, shared_calls, shared_inspected = _router(denied)
    listings: dict = {}  # type: ignore[type-arg]
    reused = {(p, n): _run(shared, listings, p, n) for p in (10, 11, 12) for n in ("a", "b")}
    assert shared_calls == [(BUSINESS, None), (BUSINESS, UUID(int=500))]

    fresh_results = {}
    fresh_calls = 0
    for p in (10, 11, 12):
        for n in ("a", "b"):
            fresh, calls, _ = _router(denied)
            fresh_results[(p, n)] = _run(fresh, {}, p, n)
            fresh_calls += len(calls)
    assert reused == fresh_results
    assert fresh_calls == 12
    assert len(shared_inspected) == 18
    assert all(not item.endswith(str(UUID(int=102))) for item in reused[(10, "a")])
    assert len(reused[(10, "a")]) == 2


def test_per_task_inspection_still_runs_for_every_task_and_capability() -> None:
    router, _, inspected = _router(set())
    listings: dict = {}  # type: ignore[type-arg]
    _run(router, listings, 10, "a")
    _run(router, listings, 11, "a")
    assert inspected == [UUID(int=100), UUID(int=102), UUID(int=104)] * 2


def _unfiltered(router: AgentRouter, listings: dict, publication: int, node: str) -> list[str]:  # type: ignore[type-arg]
    """The previous behaviour: inspect every task at the node, skip the four caught errors."""
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    out = []
    actions = router.actions
    assert actions is not None
    for task in router._listing(  # noqa: SLF001
        listings,
        ("work", BUSINESS),
        lambda after: actions.queries.my_work(subject, business_id=BUSINESS, after_id=after),
    ):
        if task.node_id != node:
            continue
        try:
            projected = actions.inspect(
                UUID(int=publication),
                SimpleNamespace(task_id=task.id),
                subject=subject,
                trace_id=uuid4(),
            )
        except (AccessDeniedError, PublicationError, RuntimeConflict, RuntimeNotFound):
            continue
        out.append(str(projected.interaction))
    return out


def test_prefilter_gives_the_same_projections_as_inspecting_every_task() -> None:
    other = UUID(int=77)
    scenarios = [
        {UUID(int=900 + i): _instance() for i in range(6)},
        {UUID(int=900 + i): _instance(other if i % 2 else VERSION) for i in range(6)},
        {UUID(int=900 + i): _instance(state="cancelled" if i < 3 else "running") for i in range(6)},
        {UUID(int=900 + i): _instance(state="intervention_required") for i in range(6)},
        {UUID(int=900 + i): _instance() for i in range(0, 6, 2)},
        {},
    ]
    for instances in scenarios:
        for denied in (set(), {UUID(int=102)}):
            old_router, _, old_inspected = _router(denied, instances)
            new_router, _, new_inspected = _router(denied, instances)
            for node in ("a", "b"):
                assert _run(new_router, {}, 10, node) == _unfiltered(old_router, {}, 10, node)
            assert len(new_inspected) <= len(old_inspected)


def test_instances_are_read_once_per_task_across_capabilities() -> None:
    router, _, inspected = _router(set())
    reads: list[UUID] = []
    original = router.actions.queries.human.runtime.instance  # type: ignore[union-attr]

    def counting(instance_id: UUID) -> SimpleNamespace:
        reads.append(instance_id)
        return original(instance_id)

    router.actions.queries.human.runtime.instance = counting  # type: ignore[union-attr]
    listings: dict = {}  # type: ignore[type-arg]
    for publication in (10, 11, 12):
        _run(router, listings, publication, "a")
    assert len(reads) == 3 and len(set(reads)) == 3
    assert len(inspected) == 9


def test_the_action_listing_asks_for_open_tasks_only_and_is_kept_apart_from_the_query_listing() -> (
    None
):
    router, _, _ = _router(set())
    assert router.actions is not None
    real = router.actions.queries.my_work
    asked: list[bool] = []

    def spy(subject: Subject, **kwargs: Any) -> object:
        asked.append(bool(kwargs.get("open_only", False)))
        return real(subject, **kwargs)

    router.actions.queries.my_work = spy  # type: ignore[assignment]
    listings: dict = {}  # type: ignore[type-arg]
    _run(router, listings, 10, "a")
    assert asked == [True, True]  # two pages, both for open tasks
    assert ("open_work", BUSINESS) in listings and ("work", BUSINESS) not in listings
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    actions = router.actions
    full = router._listing(  # noqa: SLF001
        listings,
        ("work", BUSINESS),
        lambda after: actions.queries.my_work(subject, business_id=BUSINESS, after_id=after),
    )
    assert asked == [True, True, False, False]  # a task query still reads the full listing
    assert len(full) == 6 and ("open_work", BUSINESS) in listings
