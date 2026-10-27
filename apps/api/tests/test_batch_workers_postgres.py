"""B13 real workers/SQL/claims with opt-in owned PG; no Gateway acceptance claim.

External IdP/model and runtime-availability admission are explicit test Ports; current
authorization, durable claims, concurrent transactions and both pending queries are real.
"""

import os
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from inspect import unwrap
from threading import Barrier, Event
from typing import Any
from uuid import UUID

import pytest
import test_analyst_delivery_http as original_http
from batch_worker_fixtures import BatchCase
from batch_worker_fixtures import batch_case as batch_case
from batch_worker_fixtures import owned_batch_dsn as owned_batch_dsn
from test_access_http import secured as secured_fixture
from test_analyst_worker_faults import timeout_attempt as timeout_fixture

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("B13_OWNED_PG") != "1", reason="B13 owned PG opt-in required"
    ),
]


def ids(turns: tuple[Any, ...]) -> tuple[UUID, ...]:
    return tuple(turn.id for turn in turns)


def test_rejected_head_and_later_success_share_one_real_worker_round(batch_case: BatchCase) -> None:
    case = batch_case
    rejected, later = case.enqueue(0), case.enqueue(1)
    before = case.events(rejected)
    case.set_enabled(0, False)

    result = case.worker().run_once(2)

    assert case.succeeded_ids(result) == (later.id,)
    assert [(item.id, item.status) for item in result.rejected] == [(rejected.id, "rejected")]
    assert case.state(rejected) == rejected and case.events(rejected) == before
    assert case.claims(rejected) == 0 and case.claims(later) == 1
    assert case.model.calls == 1 and case.result_count(later) == 1
    assert ids(case.pending(100, None)) == (rejected.id,)


def test_sql_cursor_survives_rejected_then_completed_predecessor(batch_case: BatchCase) -> None:
    case = batch_case
    first, second, third = case.enqueue(0), case.enqueue(1), case.enqueue(1)
    assert ids(case.pending(1, None)) == (first.id,)
    case.set_enabled(0, False)
    assert len(case.worker().run_once(1).rejected) == 1
    assert ids(case.pending(1, first.id)) == (second.id,)

    result = case.worker().run_once(2)

    assert case.succeeded_ids(result) == (second.id,)
    assert ids(case.pending(100, first.id)) == (third.id,)
    assert ids(case.pending(1, second.id)) == (third.id,)
    assert ids(case.pending(100, third.id)) == ()
    assert ids(case.pending(100, None)) == (first.id, third.id)
    assert case.model.calls == 1


def test_claimed_failure_is_excluded_and_never_calls_the_model_again(batch_case: BatchCase) -> None:
    case = batch_case
    turn = case.enqueue(0)
    case.model.fail = True
    result = case.worker().run_once()
    assert case.succeeded_ids(result) == ()
    assert [(item.id, item.status) for item in result.rejected] == [(turn.id, "rejected")]
    assert case.state(turn).status == "failed" and case.claims(turn) == 1
    assert case.result_count(turn) == 0 and case.model.calls == 1
    state, events = case.state(turn), case.events(turn)
    case.model.fail = False
    later = case.enqueue(1)
    assert ids(case.pending(100, None)) == (later.id,)
    assert ids(case.pending(100, turn.id)) == (later.id,)
    assert case.succeeded_ids(case.worker().run_once()) == (later.id,)
    assert case.worker().run_once() == ()
    assert case.state(turn) == state and case.events(turn) == events
    assert case.claims(turn) == 1 and case.model.calls == 2


def test_revocation_after_committed_claim_prevents_completion_and_replay(
    batch_case: BatchCase,
) -> None:
    case = batch_case
    turn = case.enqueue(0)

    def revoke_during_model() -> None:
        assert case.claims(turn) == 1
        assert case.state(turn).status == ("generating" if case.kind == "analyst" else "routing")
        assert turn.id not in ids(case.pending(100, None))
        case.set_enabled(0, False)

    case.model.hook = revoke_during_model
    result = case.worker().run_once()
    assert case.succeeded_ids(result) == ()
    assert [item.id for item in result.rejected] == [turn.id]
    assert case.state(turn).status == ("generating" if case.kind == "analyst" else "failed")
    assert case.claims(turn) == 1 and case.result_count(turn) == 0
    state, events = case.state(turn), case.events(turn)
    case.set_enabled(0, True)
    assert case.worker().run_once() == ()
    assert case.model.calls == 1 and case.claims(turn) == 1
    assert case.state(turn) == state and case.events(turn) == events


def test_two_workers_read_same_pending_turn_but_commit_one_claim_and_model_call(
    batch_case: BatchCase, monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = batch_case
    turn = case.enqueue(0)
    workers = (case.worker(), case.worker())
    fetched = Barrier(2, timeout=20)
    model_started, release_model = Event(), Event()

    def hold_committed_claim() -> None:
        assert case.claims(turn) == 1
        assert ids(case.pending(100, None)) == ()
        model_started.set()
        assert release_model.wait(20), "test must release the one committed model attempt"

    case.model.hook = hold_committed_claim
    for worker in workers:
        repository = (
            worker.service.repository if case.kind == "analyst" else worker.turns.repository
        )
        name = "pending" if case.kind == "analyst" else "pending_runtime"
        real_pending = getattr(repository, name)

        def read_then_meet(
            limit: int = 100, after: UUID | None = None, *, fetch: Any = real_pending,
        ) -> Any:
            rows = fetch(limit, after)
            if after is None:
                assert ids(rows) == (turn.id,)
                fetched.wait()
            return rows

        monkeypatch.setattr(repository, name, read_then_meet)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(worker.run_once, 1) for worker in workers]
        try:
            assert model_started.wait(20), "one worker must commit before the external model call"
            done, pending = wait(futures, timeout=20, return_when=FIRST_COMPLETED)
            assert len(done) == len(pending) == 1
            loser = next(iter(done)).result()
            assert case.succeeded_ids(loser) == ()
            assert [item.id for item in loser.rejected] == [turn.id]
        finally:
            release_model.set()
        results = [future.result(timeout=20) for future in futures]

    assert sorted(len(result) for result in results) == [0, 1]
    assert sum(len(result.rejected) for result in results) == 1
    assert case.model.calls == case.claims(turn) == case.result_count(turn) == 1
    assert ids(case.pending(100, None)) == ()
    assert case.worker().run_once() == () and case.model.calls == 1


def test_original_http_delivery_on_owned_postgres(owned_batch_dsn: str) -> None:
    """Execute the unchanged HTTP regression body on fresh full-schema owned PostgreSQL."""
    original = original_http
    original.test_worker_delivers_committed_http_turn_and_does_not_repeat_completed_generation(
        owned_batch_dsn, unwrap(secured_fixture)(owned_batch_dsn)
    )


def test_original_http_revocation_and_retention_on_owned_postgres(owned_batch_dsn: str) -> None:
    secured = unwrap(secured_fixture)(owned_batch_dsn)
    attempt = unwrap(timeout_fixture)(owned_batch_dsn, secured)
    original_http.test_delivery_rechecks_current_authority_and_never_requeues_a_failed_attempt(
        attempt, secured
    )
