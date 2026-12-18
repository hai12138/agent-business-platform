"""A session turn is judged by what it offered the model, not by every capability of the run."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

from agent_platform_api.agent.routing_evaluation import AgentRoutingEvaluations
from agent_platform_api.agent.routing_evaluation_domain import AgentRoutingEvaluationResult

A, B = UUID(int=1), UUID(int=2)


class Offers:
    def __init__(self, offers: dict[UUID, frozenset[UUID]]) -> None:
        self.offers, self.calls = offers, 0

    def session_offers(self, turn_ids: list[UUID]) -> dict[UUID, frozenset[UUID]]:
        self.calls += 1
        return {turn: self.offers[turn] for turn in turn_ids if turn in self.offers}


def result(
    index: int,
    verdict: str,
    outcome: str,
    selected: tuple[UUID, ...],
    turn: UUID,
    follow: UUID | None,
) -> AgentRoutingEvaluationResult:
    from datetime import UTC, datetime

    return AgentRoutingEvaluationResult(
        id=uuid4(), run_id=uuid4(), run_hash="a" * 64, case_index=index, turn_id=turn,
        follow_up_turn_id=follow, outcome=outcome, selected_publication_ids=selected,
        verdict=verdict, actor_id=uuid4(), trace_id=uuid4(),
        created_at=datetime.now(UTC), integrity_hash="b" * 64,
    )  # type: ignore[arg-type]  # fmt: skip


def analyse(repository: Offers, *results: AgentRoutingEvaluationResult) -> list[str]:
    service = AgentRoutingEvaluations.__new__(AgentRoutingEvaluations)
    service.repository = repository  # type: ignore[assignment]
    service.routing = None
    run = SimpleNamespace(
        cases=[SimpleNamespace(expected_publication_id=A, expected_data_qa_model_id=None)] * 8,
        capabilities=[SimpleNamespace(publication_id=A), SimpleNamespace(publication_id=B)],
        data_qa_models=(),
    )
    views = service.analysed(run, tuple(results))  # type: ignore[arg-type]
    return [view.category for view in views]


def test_an_expected_capability_that_no_turn_offered_is_unavailable_not_a_wrong_choice() -> None:
    first, follow = uuid4(), uuid4()
    repository = Offers({first: frozenset({B}), follow: frozenset({B})})
    assert analyse(
        repository,
        result(0, "failed", "single_match", (B,), first, follow),
        result(1, "failed", "no_match", (), uuid4(), None),  # legacy turn: the run's capabilities
    ) == ["capability_unavailable", "not_recognized"]


def test_an_offered_expected_capability_keeps_the_old_categories() -> None:
    one, two = uuid4(), uuid4()
    repository = Offers({one: frozenset({A, B}), two: frozenset({A})})
    assert analyse(
        repository,
        result(0, "failed", "single_match", (B,), one, None),
        result(1, "failed", "no_match", (), two, None),
    ) == ["wrong_capability", "not_recognized"]


def test_the_follow_up_turn_can_offer_what_the_first_turn_did_not() -> None:
    first, follow = uuid4(), uuid4()
    repository = Offers({first: frozenset({B}), follow: frozenset({A})})
    assert analyse(repository, result(0, "failed", "no_match", (), first, follow)) == [
        "not_recognized"
    ]


def test_a_turn_without_the_record_keeps_the_run_wide_approximation() -> None:
    assert analyse(Offers({}), result(0, "failed", "no_match", (), uuid4(), None)) == [
        "not_recognized"
    ]


def test_one_read_serves_the_whole_readback() -> None:
    repository = Offers({})
    analyse(
        repository,
        *(result(index, "failed", "no_match", (), uuid4(), uuid4()) for index in range(5)),
    )
    assert repository.calls == 1
