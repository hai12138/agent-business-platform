"""Automatic repair: content rejections repaired, authority checked, unusable repair cancelled."""

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from test_analyst_continuation import missing_runtime_transport
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline  # noqa: F401 -- fixture
from test_model_qualification import runtime as runtime

from agent_platform_api.analyst.domain import ProviderAnalystTurn
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.worker import AnalystWorkerAuthority
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.provider_execution.configured_model import ConfiguredModelRuntime


def fake(code: str | None, key: str = "user-key", status: str = "failed") -> tuple[Any, Any, list]:
    sent: list[Any] = []
    turn = ProviderAnalystTurn.model_construct(
        status=status,
        failure=None if code is None else SimpleNamespace(code=code),
        request=SimpleNamespace(idempotency_key=key),
    )

    @contextmanager
    def transaction() -> Any:
        yield

    repository = SimpleNamespace(
        transaction=transaction,
        get=lambda _id: SimpleNamespace(id=uuid4(), business_id=uuid4(), revision=3),
        turn=lambda _c, _t: turn,
    )
    analyst = SimpleNamespace(
        repository=repository,
        modeling=SimpleNamespace(get=lambda _b: SimpleNamespace(revision=5)),
        analyst=SimpleNamespace(
            send=lambda _c, request, _t: sent.append(request) or SimpleNamespace(id=uuid4())
        ),
    )
    value = ConfiguredModelRuntime.__new__(ConfiguredModelRuntime)
    value.access = SimpleNamespace(  # type: ignore[assignment]
        repository=None, directory=None, authorization=None, environment="TEST"
    )
    return value, analyst, sent


@pytest.fixture(autouse=False)
def allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(AnalystWorkerAuthority, "authorize_propose", lambda *_a: None)


@pytest.mark.parametrize("code", ["analyst_output_invalid_json", "analyst_output_schema", "other"])
def test_content_rejections_queue_exactly_one_repair(code: str, allowed: None) -> None:
    value, analyst, sent = fake(code)
    assert value._analyst_repair(analyst, uuid4(), uuid4(), uuid4()) is not None
    assert len(sent) == 1 and sent[0].idempotency_key.startswith("analyst-repair:")


def test_truncation_and_a_repair_turn_never_queue_another(allowed: None) -> None:
    for code, key in (
        ("analyst_output_truncated", "user-key"),
        ("analyst_output_schema", "analyst-repair:abc"),
    ):
        value, analyst, sent = fake(code, key)
        assert value._analyst_repair(analyst, uuid4(), uuid4(), uuid4()) is None and not sent


def test_lost_propose_authority_means_no_repair(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(*_a: Any) -> None:
        raise AccessDeniedError()

    monkeypatch.setattr(AnalystWorkerAuthority, "authorize_propose", denied)
    value, analyst, sent = fake("analyst_output_schema")
    assert value._analyst_repair(analyst, uuid4(), uuid4(), uuid4()) is None and not sent


def test_a_repair_that_cannot_be_admitted_is_cancelled_and_the_conversation_stays_sendable(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    missing_runtime_transport(runtime, monkeypatch)
    analyst = ProviderAnalystService(case.analyst.service, case.ledger)
    original = runtime._analyst_candidate
    calls: list[Any] = []

    def candidate(registry: Any, conversation_id: Any, turn_id: Any, *rest: Any) -> Any:
        calls.append(turn_id)
        if turn_id != turn.id:
            raise RuntimeError("repair admission refused")
        return original(registry, conversation_id, turn_id, *rest)

    monkeypatch.setattr(runtime, "_analyst_candidate", candidate)
    runtime.run_analyst(case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst)
    assert len(calls) == 2
    failed = analyst.repository.turn(conversation.id, turn.id)
    assert failed.status == "failed"
    repair = analyst.repository.turn(conversation.id, calls[1])
    assert repair.status == "cancelled"
    assert not analyst.repository.has_open_turn(conversation.id)
    assert runtime.wire.sent == 2  # the original generation only; no repair call


def test_a_retried_run_asks_for_the_same_repair_key_so_there_are_at_most_two_calls(
    allowed: None,
) -> None:
    value, analyst, sent = fake("analyst_output_schema")
    turn = uuid4()
    value._analyst_repair(analyst, uuid4(), turn, uuid4())
    value._analyst_repair(analyst, uuid4(), turn, uuid4())
    assert [r.idempotency_key for r in sent] == [f"analyst-repair:{turn}"] * 2


def test_the_feedback_for_the_repair_carries_paths_and_rule_text_only() -> None:
    from agent_platform_api.analyst.domain import AnalystTurnFailure
    from agent_platform_api.analyst.provider_service import failure_text
    from agent_platform_api.business.problems import ModelingProblem

    text = failure_text(
        AnalystTurnFailure(
            code="analyst_output_schema",
            problems=(
                ModelingProblem(
                    path="interview.operations[4]", type="missing", message="Field required"
                ),
            ),
        )
    )
    assert "interview.operations[4]: Field required [missing]" in text
    assert "按以上问题修正后重新生成" in text
