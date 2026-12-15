"""Ending (终止) an analyst turn: before dispatch, during the stream, and a late answer."""

from collections.abc import Callable
from copy import deepcopy
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline  # noqa: F401 -- fixture
from test_model_qualification import runtime as runtime

from agent_platform_api.analyst.domain import AnalystCancellationRequest, AnalystError
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution.domain import ProviderResultRejected
from agent_platform_api.provider_http import ProviderUsageResult


def stop(
    runtime: MemoryRuntime, analyst: ProviderAnalystService, conversation_id: UUID, turn_id: UUID
) -> None:
    """What POST .../turns/{turn}/cancel does: the turn becomes `cancelled`, nothing else."""
    conversation = analyst.repository.get(conversation_id)
    turn = analyst.repository.turn(conversation_id, turn_id)
    analyst.analyst.cancel(
        conversation,
        turn_id,
        AnalystCancellationRequest(
            expected_conversation_revision=conversation.revision,
            expected_turn_revision=turn.revision,
        ),
        uuid4(),
    )


def snapshot(runtime: MemoryRuntime, conversation_id: UUID) -> dict[str, Any]:
    data = runtime.case.state.data
    business_id = data["conversations"][conversation_id].business_id
    return {
        "business": deepcopy(data["businesses"][business_id]),
        "drafts": deepcopy(data.get("drafts")),
        "messages": [m.id for m in data["messages"].values()] if "messages" in data else None,
    }


def test_a_stop_during_the_stream_ends_the_read_honestly_and_changes_nothing_else(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, runtime.repository)
    before = snapshot(runtime, conversation.id)
    sent_before = runtime.wire.sent
    consumed: list[int] = []

    def streaming(
        claim: Any,
        admission: Any,
        context: Any,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        resolve()
        runtime.wire.sent += 1
        for index in range(50):  # a long answer; the gateway asks `cancelled` while reading chunks
            if cancelled():
                raise ProviderBoundaryError("provider_cancelled", outcome_unknown=True)
            consumed.append(index)
            if index == 2:  # the person presses 终止 while the answer is streaming
                stop(runtime, analyst, conversation.id, turn.id)
        raise AssertionError("the stream must have been stopped")

    monkeypatch.setattr(runtime.wire, "run_claim", streaming)
    with pytest.raises(ProviderResultRejected):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )

    assert consumed == [0, 1, 2]  # no further chunk was read after the stop
    assert runtime.wire.sent == sent_before + 1  # one call, never repeated
    retained = analyst.repository.turn(conversation.id, turn.id)
    assert retained.status == "cancelled"
    completion = case.ledger.completion(retained.job.id)  # type: ignore[union-attr]
    assert completion is not None and completion.status in ("unknown", "blocked")
    assert completion.cost_minor_units is None and completion.output_hash is None
    assert snapshot(runtime, conversation.id) == before  # no proposal, no draft change, no reply
    assert not runtime.slot.locked()


def test_a_stop_before_dispatch_prevents_the_call(runtime: MemoryRuntime) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, runtime.repository)
    sent_before = runtime.wire.sent
    stop(runtime, analyst, conversation.id, turn.id)
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        runtime.preflight_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    assert runtime.wire.sent == sent_before
    assert analyst.repository.turn(conversation.id, turn.id).status == "cancelled"
    assert not runtime.slot.locked()


def test_an_answer_that_arrives_after_the_stop_is_discarded(runtime: MemoryRuntime) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, runtime.repository)
    before = snapshot(runtime, conversation.id)
    sent_before = runtime.wire.sent
    runtime.wire.after = lambda: stop(runtime, analyst, conversation.id, turn.id)
    with pytest.raises((ProviderResultRejected, AnalystError)):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    assert analyst.repository.turn(conversation.id, turn.id).status == "cancelled"
    assert snapshot(runtime, conversation.id) == before
    assert runtime.wire.sent == sent_before + 1
    assert not runtime.slot.locked()
