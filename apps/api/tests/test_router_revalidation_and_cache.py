"""B1 narrower re-validation and B2 run-scoped capability layer, with counting fakes."""

import inspect as stdlib_inspect
from contextlib import nullcontext
from dataclasses import dataclass
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent import router as router_module
from agent_platform_api.agent import routing_evaluation_worker as worker_module
from agent_platform_api.agent.router import (
    AgentRouter,
    CapabilityLayerCache,
    IntentClassification,
    RoutingDecision,
)
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError

CAPABILITIES, TASKS, NODES = 15, 25, 5
PER_NODE = TASKS // NODES  # inspect calls per task capability (router limit: 100 contexts per call)
IDS = [UUID(int=100 + i) for i in range(CAPABILITIES)]


@dataclass(frozen=True)
class Reference:
    publication_id: UUID
    candidate_id: UUID
    digest: str
    business_hash: str
    business_id: UUID
    business_version_id: UUID
    capability_id: UUID
    capability_version: str


class Counting:
    def __init__(self) -> None:
        self.resolve = 0
        self.inspect = 0
        self.my_work = 0
        self.revoked: set[UUID] = set()
        self.builds: list[object] = []


def make_router(
    cache: CapabilityLayerCache | None = None, version: UUID | None = None
) -> tuple[AgentRouter, Counting, SimpleNamespace]:
    counts = Counting()
    version = version or UUID(int=7)
    references = [
        Reference(identifier, identifier, "d", "h", UUID(int=1), UUID(int=2), identifier, "1")
        for identifier in IDS
    ]
    agent = SimpleNamespace(
        capabilities=references, configuration=SimpleNamespace(extra_knowledge=())
    )

    def resolve(identifier: UUID) -> SimpleNamespace:
        counts.resolve += 1
        return SimpleNamespace(
            id=identifier,
            digest="d",
            business_hash="h",
            mapping=SimpleNamespace(
                business_id=UUID(int=1),
                business_version_id=UUID(int=2),
                operation="task_action",
                node_id=f"n{identifier.int % NODES}",
                task_action="approve",
            ),
            declaration=SimpleNamespace(
                id=identifier, version="1", kind="Action", name=f"c{identifier.int}", semantics="s"
            ),
        )

    tasks = [
        SimpleNamespace(
            id=UUID(int=1000 + i), instance_id=UUID(int=5000 + i), node_id=f"n{i % NODES}"
        )
        for i in range(TASKS)
    ]

    def instance(_identifier: UUID) -> SimpleNamespace:
        return SimpleNamespace(
            business_id=UUID(int=1), version_id=UUID(int=2), workflow_state="running"
        )

    def my_work(
        _subject: Subject, *, business_id: UUID, after_id: UUID, open_only: bool = False
    ) -> SimpleNamespace:
        counts.my_work += 1
        return SimpleNamespace(items=tasks, next_cursor=None)

    def inspect(
        publication_id: UUID, target: object, *, subject: Subject, trace_id: UUID
    ) -> SimpleNamespace:
        counts.inspect += 1
        if publication_id in counts.revoked:
            raise AccessDeniedError()
        return SimpleNamespace(interaction=f"{publication_id.int}:{target.task_id.int}")  # type: ignore[attr-defined]

    conversation = SimpleNamespace(
        status="active",
        agent_id=UUID(int=3),
        agent_version_id=version,
        agent_hash="a" * 64,
        configuration_id=UUID(int=4),
        entry_revision=1,
        entry_digest="e" * 64,
    )
    router = AgentRouter.__new__(AgentRouter)
    router.conversations = SimpleNamespace(
        get=lambda *_a, **_k: conversation,
        repository=SimpleNamespace(transaction=nullcontext),
        entry=SimpleNamespace(
            administration=SimpleNamespace(agents=SimpleNamespace(version=lambda *_a: agent))
        ),
    )  # type: ignore[assignment]
    router.queries = SimpleNamespace(publications=SimpleNamespace(resolve_available=resolve))  # type: ignore[assignment]
    router.actions = SimpleNamespace(  # type: ignore[assignment]
        queries=SimpleNamespace(
            my_work=my_work, human=SimpleNamespace(runtime=SimpleNamespace(instance=instance))
        ),
        inspect=inspect,
    )
    router.knowledge = None
    router.capability_cache = cache
    return router, counts, conversation


@pytest.fixture(autouse=True)
def plain_models(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        router_module,
        "RuntimeContext",
        lambda publication_id, projection: SimpleNamespace(
            publication_id=publication_id, projection=projection
        ),
    )
    monkeypatch.setattr(
        router_module,
        "CapabilityContext",
        lambda **kw: SimpleNamespace(**kw, model_copy=lambda **_k: None),
    )

    class Builder:
        def build(
            self,
            *,
            agent: object,
            capabilities: tuple,
            runtime: tuple,
            user_input: str,
            **_k: object,
        ) -> SimpleNamespace:
            items = [
                SimpleNamespace(reference=c.reference, kind=c.kind, name=c.name)
                for c in capabilities
            ]
            return SimpleNamespace(layers=[None, None, SimpleNamespace(items=items), runtime])

    monkeypatch.setattr(router_module, "ContextBuilder", Builder)
    monkeypatch.setattr(router_module, "RoutingDecision", lambda **kw: SimpleNamespace(**kw))
    monkeypatch.setattr(router_module, "IntentClassification", router_module.IntentClassification)


SUBJECT = Subject(uuid4(), SubjectKind.HUMAN)


def reference_complete(
    router: AgentRouter, prepared: SimpleNamespace, response: IntentClassification
) -> SimpleNamespace:
    """The implementation before B1: always a full prepare()."""
    allowed = {item.reference.publication_id: item for item in prepared.layers[2].items}
    current = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4())
    available = {item.reference.publication_id: item for item in current.layers[2].items}
    choices = tuple(available[i] for i in response.matching_publication_ids if i in available)
    if not available:
        return SimpleNamespace(outcome="no_match", choices=(), requires_confirmation=False)
    current_references = {choice.reference for choice in available.values()}
    clarification = response.clarification
    if clarification and any(
        choice.reference not in current_references for choice in allowed.values()
    ):
        clarification = None
    outcome = (
        "clarification_required"
        if clarification
        else "single_match"
        if len(choices) == 1
        else "ambiguous"
        if choices
        else "no_match"
    )
    return SimpleNamespace(
        outcome=outcome,
        choices=choices,
        requires_confirmation=any(c.kind == "Action" for c in choices),
        clarification=clarification,
    )


def comparable(decision: SimpleNamespace) -> tuple[object, ...]:
    return (
        decision.outcome,
        tuple(c.reference.publication_id for c in decision.choices),
        decision.requires_confirmation,
        getattr(decision, "clarification", None),
    )


MATRIX = {
    "single": (lambda: IntentClassification(matching_publication_ids=(IDS[2],)), set()),
    "multiple": (
        lambda: IntentClassification(matching_publication_ids=(IDS[1], IDS[5], IDS[9])),
        set(),
    ),
    "revoked_selection": (
        lambda: IntentClassification(matching_publication_ids=(IDS[2], IDS[3])),
        {IDS[2]},
    ),
    "all_revoked": (lambda: IntentClassification(matching_publication_ids=(IDS[4],)), {IDS[4]}),
    "clarification": (lambda: IntentClassification(clarification="哪一个？"), set()),
    "clarification_other_revoked": (
        lambda: IntentClassification(clarification="哪一个？"),
        {IDS[7]},
    ),
    "no_selection": (lambda: IntentClassification(), set()),
    "dialogue_reply": (lambda: IntentClassification(dialogue_reply="你好"), set()),
}


@pytest.mark.parametrize("name", MATRIX)
def test_complete_gives_the_same_decision_as_the_full_revalidation(name: str) -> None:
    make, revoked = MATRIX[name]
    router, counts, _ = make_router()
    prepared = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4())
    counts.revoked |= revoked
    response = make()
    expected = reference_complete(router, prepared, response)
    new = router.complete(uuid4(), "x", prepared, response, subject=SUBJECT, trace_id=uuid4())
    assert comparable(new) == comparable(expected)


@pytest.mark.parametrize(
    ("selected", "expected_inspect"),
    [((IDS[2],), PER_NODE), ((IDS[1], IDS[5], IDS[9]), 3 * PER_NODE), ((), 0)],
)
def test_revalidation_does_capability_work_only_for_the_selected_publications(
    selected: tuple[UUID, ...], expected_inspect: int
) -> None:
    router, counts, _ = make_router()
    prepared = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4())
    assert counts.inspect == CAPABILITIES * PER_NODE
    counts.inspect = counts.resolve = counts.my_work = 0
    router.complete(
        uuid4(),
        "x",
        prepared,
        IntentClassification(matching_publication_ids=selected),
        subject=SUBJECT,
        trace_id=uuid4(),
    )
    assert counts.inspect == expected_inspect
    assert counts.resolve == len(selected)
    assert counts.my_work == (1 if selected else 0)


def test_a_clarification_keeps_the_full_prepare() -> None:
    router, counts, _ = make_router()
    prepared = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4())
    counts.inspect = 0
    router.complete(
        uuid4(),
        "x",
        prepared,
        IntentClassification(clarification="?"),
        subject=SUBJECT,
        trace_id=uuid4(),
    )
    assert counts.inspect == CAPABILITIES * PER_NODE


def test_a_selection_outside_the_prepared_context_is_still_rejected() -> None:
    from agent_platform_api.agent.errors import AgentError

    router, _, _ = make_router()
    prepared = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4())
    with pytest.raises(AgentError, match="router_selection_invalid"):
        router.complete(
            uuid4(),
            "x",
            prepared,
            IntentClassification(matching_publication_ids=(UUID(int=999),)),
            subject=SUBJECT,
            trace_id=uuid4(),
        )


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_the_run_cache_builds_the_capability_layer_once_and_expires() -> None:
    clock = Clock()
    cache = CapabilityLayerCache(120, clock)
    router, counts, _ = make_router(cache)
    router.prepare(uuid4(), "一", subject=SUBJECT, trace_id=uuid4(), capability_cache=cache)
    first = counts.inspect
    router.prepare(uuid4(), "二", subject=SUBJECT, trace_id=uuid4(), capability_cache=cache)
    assert first == CAPABILITIES * PER_NODE and counts.inspect == first and cache.builds == 1
    clock.now = 119
    router.prepare(uuid4(), "三", subject=SUBJECT, trace_id=uuid4(), capability_cache=cache)
    assert cache.builds == 1
    clock.now = 121
    router.prepare(uuid4(), "四", subject=SUBJECT, trace_id=uuid4(), capability_cache=cache)
    assert cache.builds == 2 and counts.inspect == 2 * first


def test_the_cache_key_separates_subject_and_agent_version() -> None:
    cache = CapabilityLayerCache(120, Clock())
    router, counts, _ = make_router(cache)
    router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4(), capability_cache=cache)
    router.prepare(
        uuid4(),
        "x",
        subject=Subject(uuid4(), SubjectKind.HUMAN),
        trace_id=uuid4(),
        capability_cache=cache,
    )
    other, other_counts, _ = make_router(cache, version=UUID(int=8))
    other.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4(), capability_cache=cache)
    assert (
        cache.builds == 3
        and counts.inspect == 2 * CAPABILITIES * PER_NODE
        and other_counts.inspect == CAPABILITIES * PER_NODE
    )


def test_without_a_cache_every_prepare_builds_and_a_restricted_prepare_never_uses_it() -> None:
    router, counts, _ = make_router()
    for _ in range(2):
        router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4())
    assert counts.inspect == 2 * CAPABILITIES * PER_NODE
    cache = CapabilityLayerCache(120, Clock())
    router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4(), capability_cache=cache)
    counts.inspect = 0
    router.prepare(
        uuid4(),
        "x",
        subject=SUBJECT,
        trace_id=uuid4(),
        only=frozenset({IDS[0]}),
        capability_cache=cache,
    )
    assert counts.inspect == PER_NODE and cache.builds == 1


def test_a_capability_revoked_after_case_one_is_not_a_choice_in_case_two() -> None:
    cache = CapabilityLayerCache(120, Clock())
    router, counts, _ = make_router(cache)
    first = router.prepare(uuid4(), "一", subject=SUBJECT, trace_id=uuid4(), capability_cache=cache)
    one = router.complete(
        uuid4(),
        "一",
        first,
        IntentClassification(matching_publication_ids=(IDS[2],)),
        subject=SUBJECT,
        trace_id=uuid4(),
    )
    assert [c.reference.publication_id for c in one.choices] == [IDS[2]]
    counts.revoked.add(IDS[2])
    second = router.prepare(
        uuid4(), "二", subject=SUBJECT, trace_id=uuid4(), capability_cache=cache
    )
    assert IDS[2] in {i.reference.publication_id for i in second.layers[2].items}
    two = router.complete(
        uuid4(),
        "二",
        second,
        IntentClassification(matching_publication_ids=(IDS[2],)),
        subject=SUBJECT,
        trace_id=uuid4(),
    )
    assert two.outcome == "no_match" and two.choices == ()


def test_only_the_evaluation_worker_gets_a_cache_and_a_fresh_one_per_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    router, _, _ = make_router()
    assert router.capability_cache is None
    assert (
        stdlib_inspect.signature(AgentRouter.__init__).parameters["capability_cache"].default
        is None
    )
    monkeypatch.setattr(worker_module, "require_standalone_dispatch", lambda: None)
    run = SimpleNamespace(id=uuid4(), cases=(), actor_id=uuid4())
    evaluations = SimpleNamespace(
        admit=lambda _id: run, repository=SimpleNamespace(results=lambda _id: ())
    )
    worker = worker_module.AgentRoutingEvaluationWorker(evaluations, SimpleNamespace())  # type: ignore[arg-type]
    assert worker.capability_cache is None
    worker.run(run.id)
    first = worker.capability_cache
    worker.run(run.id)
    assert isinstance(first, CapabilityLayerCache) and worker.capability_cache is not first
    for name in ("runtime_evidence_worker", "conversation_worker", "invocation_dispatch"):
        try:
            source = open(
                worker_module.__file__.replace("routing_evaluation_worker", name), encoding="utf-8"
            ).read()
        except FileNotFoundError:
            continue
        assert "capability_cache" not in source


def test_decision_type_is_unchanged() -> None:
    assert RoutingDecision.model_fields.keys() == {
        "outcome",
        "choices",
        "requires_confirmation",
        "clarification",
    }


def test_short_transactions_skip_the_outer_transaction_and_give_the_same_context() -> None:
    router, counts, _ = make_router()
    opened = []

    class Counted:
        def __enter__(self) -> None:
            opened.append(1)

        def __exit__(self, *_a: object) -> None:
            return None

    router.conversations.repository.transaction = Counted  # type: ignore[assignment]
    full = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4())
    assert opened == [1]
    short = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4(), short_transactions=True)
    assert opened == [1]
    ids = lambda ctx: [i.reference.publication_id for i in ctx.layers[2].items]  # noqa: E731
    assert ids(short) == ids(full) and counts.inspect == 2 * CAPABILITIES * PER_NODE


def test_a_clarification_uses_the_prebuilt_context_instead_of_a_full_reprepare() -> None:
    router, counts, _ = make_router()
    prepared = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4())
    before = counts.inspect
    fresh = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4(), short_transactions=True)
    after_build = counts.inspect
    decision = router.complete(
        uuid4(),
        "x",
        prepared,
        IntentClassification(clarification="哪一个？"),
        subject=SUBJECT,
        trace_id=uuid4(),
        current_context=fresh,
    )
    assert counts.inspect == after_build and after_build - before == CAPABILITIES * PER_NODE
    assert decision.outcome == "clarification_required"
    counts.revoked.add(IDS[4])
    stale = router.prepare(uuid4(), "x", subject=SUBJECT, trace_id=uuid4(), short_transactions=True)
    revoked = router.complete(
        uuid4(),
        "x",
        prepared,
        IntentClassification(clarification="哪一个？"),
        subject=SUBJECT,
        trace_id=uuid4(),
        current_context=stale,
    )
    assert revoked.clarification is None and revoked.outcome == "no_match"
