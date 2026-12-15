"""CR-ANALYST-CHAT-ROUTING: one light call decides reply or analysis; the analysis is unchanged."""

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from pydantic import SecretStr
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline  # noqa: F401 -- fixture
from test_model_qualification import runtime as runtime

from agent_platform_api.analyst.domain import AnalystCancellationRequest, ProviderAnalystTurn
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.provider_boundary import (
    ANALYST_CHAT_ROUTE_EXECUTION_PROFILE,
    ProviderBoundaryError,
)
from agent_platform_api.provider_execution.domain import ProviderResultRejected
from agent_platform_api.provider_http import ProviderUsageResult

REPLY = {"kind": "questions", "questions": ["你好！请描述你要做的业务。"]}
ANALYZE = {"kind": "analyze"}


class Script:
    """Routes the synthetic transport: what the routing call answers, what the analysis answers."""

    def __init__(self, runtime: MemoryRuntime, route: Any) -> None:
        self.runtime, self.route, self.calls = runtime, route, []
        runtime.chat_route = True
        runtime.wire.run_claim = self.run  # type: ignore[method-assign]

    def run(
        self,
        claim: Any,
        admission: Any,
        context: Any,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        assert not cancelled()
        resolve()
        profile = admission.configuration.execution_profile
        self.calls.append((profile, context))
        self.runtime.wire.sent += 1
        if profile == ANALYST_CHAT_ROUTE_EXECUTION_PROFILE:
            if isinstance(self.route, BaseException):
                raise self.route
            if callable(self.route):
                return self.route()
            return ProviderUsageResult(self.route, 1, 5, 2, "analyst_route")
        return ProviderUsageResult(
            {"kind": "questions", "questions": ["Who approves this fictional request?"]}, 1, 5, 2
        )

    @property
    def profiles(self) -> list[str | None]:
        return [profile for profile, _ in self.calls]


def invoke(runtime: MemoryRuntime) -> tuple[Any, Any, ProviderAnalystService]:
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, runtime.repository)
    return conversation, turn, analyst


def run(runtime: MemoryRuntime, analyst: Any, conversation: Any, turn: Any) -> None:
    runtime.run_analyst(
        runtime.case.registry_id, conversation.id, turn.id, runtime.case.actor, uuid4(), analyst
    )


def final(analyst: Any, conversation: Any, turn: Any) -> ProviderAnalystTurn:
    value = analyst.repository.turn(conversation.id, turn.id)
    assert isinstance(value, ProviderAnalystTurn)
    return value


def test_a_reply_verdict_answers_with_one_light_call_and_no_analysis(
    runtime: MemoryRuntime,
) -> None:
    script = Script(runtime, REPLY)
    conversation, turn, analyst = invoke(runtime)
    draft = runtime.case.analyst.service.modeling.get(conversation.business_id)
    run(runtime, analyst, conversation, turn)
    assert script.profiles == [ANALYST_CHAT_ROUTE_EXECUTION_PROFILE]
    done = final(analyst, conversation, turn)
    assert done.status == "questions" and done.provider_result is not None
    assert done.provider_result.reply is True
    assistant = [m for m in analyst.repository.messages(conversation.id) if m.role == "assistant"]
    assert [m.text for m in assistant] == ["你好！请描述你要做的业务。"]
    assert runtime.case.analyst.service.modeling.get(conversation.business_id) == draft
    assert not runtime.slot.locked()


def test_an_analyze_verdict_then_runs_the_unchanged_analysis_on_the_same_turn(
    runtime: MemoryRuntime,
) -> None:
    script = Script(runtime, ANALYZE)
    conversation, turn, analyst = invoke(runtime)
    run(runtime, analyst, conversation, turn)
    assert script.profiles[0] == ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
    assert len(script.profiles) == 2 and script.profiles[1] != ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
    assert script.calls[0][1] == script.calls[1][1]  # the analysis gets the very same context
    done = final(analyst, conversation, turn)
    assert done.status == "questions" and not done.provider_result.reply  # type: ignore[union-attr]
    assert done.job.provider_admission_id != turn.id


@pytest.mark.parametrize(
    "route",
    [
        TimeoutError("routing timed out"),
        ProviderBoundaryError("provider_timeout", outcome_unknown=True),
        ProviderBoundaryError("provider_service_error"),
    ],
)
def test_a_failed_routing_call_never_blocks_the_analysis_and_it_runs_once(
    runtime: MemoryRuntime, route: BaseException
) -> None:
    script = Script(runtime, route)
    conversation, turn, analyst = invoke(runtime)
    run(runtime, analyst, conversation, turn)
    assert script.profiles.count(ANALYST_CHAT_ROUTE_EXECUTION_PROFILE) == 1
    assert len([p for p in script.profiles if p != ANALYST_CHAT_ROUTE_EXECUTION_PROFILE]) == 1
    assert final(analyst, conversation, turn).status == "questions"


def test_a_stop_during_routing_ends_the_turn_without_an_analysis(runtime: MemoryRuntime) -> None:
    conversation, turn, analyst = invoke(runtime)

    def stop() -> ProviderUsageResult:
        current = analyst.repository.get(conversation.id)
        analyst.analyst.cancel(
            current,
            turn.id,
            AnalystCancellationRequest(
                expected_conversation_revision=current.revision,
                expected_turn_revision=analyst.repository.turn(conversation.id, turn.id).revision,
            ),
            uuid4(),
        )
        return ProviderUsageResult(ANALYZE, 1, 5, 2, "analyst_route")

    script = Script(runtime, stop)
    with pytest.raises(ProviderResultRejected):
        run(runtime, analyst, conversation, turn)
    assert script.profiles == [ANALYST_CHAT_ROUTE_EXECUTION_PROFILE]
    assert analyst.repository.turn(conversation.id, turn.id).status == "cancelled"
    assert not runtime.slot.locked()


def test_the_repair_turn_is_never_routed(runtime: MemoryRuntime) -> None:
    runtime.chat_route = True
    conversation, turn, analyst = invoke(runtime)
    assert runtime._routed(analyst, conversation.id, turn.id) is True
    stored = analyst.repository.turn(conversation.id, turn.id)
    repair = stored.model_copy(
        update={
            "request": stored.request.model_copy(update={"idempotency_key": "analyst-repair:x"})
        }
    )
    stub = SimpleNamespace(repository=SimpleNamespace(turn=lambda *_a: repair))
    assert runtime._routed(stub, conversation.id, turn.id) is False  # type: ignore[arg-type]


def test_the_route_is_off_unless_the_composition_switches_it_on(runtime: MemoryRuntime) -> None:
    conversation, turn, analyst = invoke(runtime)
    assert MemoryRuntime.chat_route is False
    assert runtime._routed(analyst, conversation.id, turn.id) is False


def test_while_the_routing_call_is_the_current_job_the_status_is_pending_routing_whatever_it_did(
    runtime: MemoryRuntime,
) -> None:
    from agent_platform_api.analyst.execution_status import execution_status

    seen: list[Any] = []

    def failing() -> ProviderUsageResult:
        current = analyst_ref[0].repository.turn(conversation_ref[0].id, turn_ref[0].id)
        seen.append(execution_status(current, runtime.repository))
        raise ProviderBoundaryError("provider_timeout", outcome_unknown=True)

    script = Script(runtime, failing)
    conversation, turn, analyst = invoke(runtime)
    analyst_ref, conversation_ref, turn_ref = [analyst], [conversation], [turn]
    run(runtime, analyst, conversation, turn)
    assert script.profiles[0] == ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
    assert seen and seen[0].execution_state == "pending" and seen[0].phase == "routing"
    done = final(analyst, conversation, turn)
    after = execution_status(done, runtime.repository)
    assert after.phase is None and after.execution_state == "completed"
