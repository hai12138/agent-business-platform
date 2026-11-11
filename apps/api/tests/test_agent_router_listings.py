from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent import router as router_module
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError

BUSINESS = UUID(int=1)


@pytest.fixture(autouse=True)
def plain_contexts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        router_module,
        "RuntimeContext",
        lambda publication_id, projection: SimpleNamespace(
            publication_id=publication_id, projection=projection
        ),
    )


def _router(denied: set[UUID]) -> tuple[AgentRouter, list[tuple[UUID, UUID | None]], list[UUID]]:
    work_calls: list[tuple[UUID, UUID | None]] = []
    inspected: list[UUID] = []
    tasks = [
        SimpleNamespace(id=UUID(int=100 + i), node_id="a" if i % 2 == 0 else "b") for i in range(6)
    ]
    pages = {None: (tasks[:3], UUID(int=500)), UUID(int=500): (tasks[3:], None)}

    def my_work(_subject: Subject, *, business_id: UUID, after_id: UUID | None):
        work_calls.append((business_id, after_id))
        items, nxt = pages[after_id]
        return SimpleNamespace(items=items, next_cursor=nxt)

    def inspect(publication_id: UUID, target, *, subject, trace_id):  # type: ignore[no-untyped-def]
        inspected.append(target.task_id)
        if target.task_id in denied:
            raise AccessDeniedError()
        return SimpleNamespace(interaction=f"{publication_id}:{target.task_id}")

    router = AgentRouter.__new__(AgentRouter)
    router.actions = SimpleNamespace(queries=SimpleNamespace(my_work=my_work), inspect=inspect)  # type: ignore[assignment]
    return router, work_calls, inspected


def _run(router: AgentRouter, listings: dict, publication: int, node: str) -> list[str]:  # type: ignore[type-arg]
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    return [
        str(item.projection)  # type: ignore[attr-defined]
        for item in router._tasks(UUID(int=publication), BUSINESS, node, subject, uuid4(), listings)  # noqa: SLF001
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
