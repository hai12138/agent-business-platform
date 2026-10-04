"""Offline future-admission fixtures: no real engine or configured-generation claim."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.content.processing import (
    Observation,
    ProcessingConflict,
    ProcessingState,
    transition,
)

NOW = datetime(2026, 10, 4, tzinfo=UTC)


def initial() -> ProcessingState:
    return ProcessingState(
        intent_id=uuid4(), generation_id=uuid4(), asset_id=uuid4(), source_revision=1
    )


def claimed() -> ProcessingState:
    queued, _ = transition(initial(), "queue", NOW)
    return transition(queued, "claim", NOW)[0]


def observation(state: ProcessingState, outcome: str = "complete") -> Observation:
    return Observation.model_validate(
        dict(
            generation_id=state.generation_id,
            attempt_id=state.attempt_id,
            fence=state.fence,
            outcome=outcome,
        )
    )


def test_expiry_is_unknown_not_retry_or_no_effect() -> None:
    state = claimed()
    expired, _ = transition(state, "expire", NOW + timedelta(seconds=60))
    assert expired.state == "pending_verification" and expired.attempt == 1
    with pytest.raises(ProcessingConflict):
        transition(expired, "queue", NOW)
    with pytest.raises(ProcessingConflict):
        transition(expired, "claim", NOW)


@pytest.mark.parametrize("outcome", ["unknown", "running"])
def test_readonly_observations_do_not_authorize_replay(outcome: str) -> None:
    state = claimed()
    state, _ = transition(state, "expire", NOW + timedelta(seconds=60))
    result, _ = transition(state, "reconcile", NOW, observation=observation(state, outcome))
    assert result.state == "pending_verification" and result.attempt_id == state.attempt_id


def test_verified_no_effect_allows_new_attempt_with_new_fence() -> None:
    first = claimed()
    failed, _ = transition(first, "observe", NOW, observation=observation(first, "no_effect"))
    queued, _ = transition(failed, "queue", NOW)
    second, _ = transition(queued, "claim", NOW)
    assert second.attempt == 2 and second.fence != first.fence
    late, disposition = transition(second, "observe", NOW, observation=observation(first))
    assert disposition == "stale" and late.state == "dispatching"
    assert late.attempt_id == second.attempt_id and late.fence == second.fence


@pytest.mark.parametrize("queued", [False, True])
def test_cancel_before_dispatch_is_final(queued: bool) -> None:
    state = initial()
    if queued:
        state, _ = transition(state, "queue", NOW)
    cancelled, _ = transition(state, "cancel", NOW)
    assert cancelled.state == "cancelled" and cancelled.attempt == 0
    with pytest.raises(ProcessingConflict):
        transition(cancelled, "claim", NOW)


@pytest.mark.parametrize(
    "outcome,expected",
    [("complete", "complete"), ("no_effect", "cancelled"), ("unknown", "pending_verification")],
)
def test_cancel_after_send_is_not_external_cancellation(outcome: str, expected: str) -> None:
    state = claimed()
    cancelled, _ = transition(state, "cancel", NOW)
    assert cancelled.state == "pending_verification" and cancelled.cancel_requested
    worker, disposition = transition(cancelled, "observe", NOW, observation=observation(state))
    assert disposition == "stale" and worker.state == "pending_verification"
    result, _ = transition(worker, "reconcile", NOW, observation=observation(state, outcome))
    assert result.state == expected and result.cancel_requested
    with pytest.raises(ProcessingConflict):
        transition(result, "queue", NOW)


def test_expired_worker_result_cannot_complete_without_readonly_verification() -> None:
    state = claimed()
    late, disposition = transition(
        state, "observe", NOW + timedelta(seconds=60), observation=observation(state)
    )
    assert disposition == "stale" and late.state == "dispatching"
    expired, _ = transition(late, "expire", NOW + timedelta(seconds=60))
    result, _ = transition(
        expired, "reconcile", NOW + timedelta(seconds=61), observation=observation(state)
    )
    assert result.state == "complete"


def test_foreign_generation_never_changes_state() -> None:
    state, foreign = claimed(), claimed()
    with pytest.raises(ProcessingConflict, match="foreign_generation"):
        transition(state, "observe", NOW, observation=observation(foreign))
    assert state.state_revision == 3


@pytest.mark.parametrize("seconds", [0, -1, 301, True])
def test_lease_is_bounded(seconds: int) -> None:
    state, _ = transition(initial(), "queue", NOW)
    with pytest.raises(ProcessingConflict, match="invalid_lease"):
        transition(state, "claim", NOW, lease_seconds=seconds)


def test_observations_are_closed_and_have_no_raw_provider_fields() -> None:
    with pytest.raises(ValidationError):
        Observation.model_validate({**observation(claimed()).model_dump(), "raw_error": "secret"})
    with pytest.raises(ValidationError):
        ProcessingState.model_validate({**initial().model_dump(), "state": "complete"})
