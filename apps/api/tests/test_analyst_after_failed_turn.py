"""After a turn the provider rejected, the owner can keep sending (the next invoke is admitted)."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from dsh_integration_support import FIXTURE_TOKEN
from pydantic import SecretStr
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline  # noqa: F401 -- fixture
from test_model_qualification import runtime as runtime

from agent_platform_api.analyst.domain import AnalystMessageRequest
from agent_platform_api.analyst.execution_status import execution_status
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.provider_execution.gateway import GatewayError
from agent_platform_api.provider_http import ProviderUsageResult

DETAIL = "the prompt is longer than the context length currently available to the model"


def test_a_second_message_after_a_provider_rejection_can_be_invoked(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    conversation, first = case.start_turn()
    calls = 0

    def rejected(
        claim: Any,
        admission: Any,
        context: Any,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        nonlocal calls
        calls += 1
        resolve()
        raise GatewayError("provider_request_rejected", detail=DETAIL)

    monkeypatch.setattr(runtime.wire, "run_claim", rejected)
    analyst = ProviderAnalystService(case.analyst.service, runtime.repository)
    from agent_platform_api.analyst.domain import AnalystError

    with pytest.raises(AnalystError):
        runtime.run_analyst(
            case.registry_id, conversation.id, first.id, case.actor, uuid4(), analyst
        )
    failed = analyst.repository.turn(conversation.id, first.id)
    assert failed.status == "failed"
    status = execution_status(failed, runtime.repository)
    assert status.execution_state == "blocked"
    assert (status.failure_code, status.failure_detail) == ("provider_request_rejected", DETAIL)
    assert calls == 1  # one dispatch, no automatic resend or repair call

    with case.access.authenticated(FIXTURE_TOKEN):
        current = conversation
        second = case.analyst.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=current.revision,
                expected_business_revision=1,
                idempotency_key="integration-message-2",
                text="你好?",
            ),
        )
    runtime.preflight_analyst(
        case.registry_id, conversation.id, second.id, case.actor, uuid4(), analyst
    )


def test_a_refused_invocation_is_logged_with_the_failing_check(
    runtime: MemoryRuntime, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_configured_analyst_preflight import invoke
    from test_configured_analyst_preflight import (
        memory_calls_in_transaction_thread as memory_calls_in_transaction_thread,  # noqa: F401
    )

    conversation, turn = runtime.case.start_turn()
    runtime.case.egress.rows = [
        p if p.scope == "platform" else p.model_copy(update={"enabled": False})
        for p in runtime.case.egress.rows
    ]  # a Business rule that was switched off tightens to a refusal

    async def inline(function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        return function(*args, **kwargs)

    monkeypatch.setattr("agent_platform_api.model_credentials.api.run_in_threadpool", inline)
    with caplog.at_level("WARNING"):
        response = invoke(runtime, conversation.id, turn.id)
    assert response.status == 403 and response.body == {"code": "provider_egress_denied"}
    assert (
        "analyst_invoke_refused stage=preflight kind=ExecutionError detail=provider_egress_denied egress=policy_disabled"
        in caplog.text
    )
