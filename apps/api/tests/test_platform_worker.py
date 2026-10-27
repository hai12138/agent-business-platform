"""The platform worker hosts accepted loops and does not start Flowable or a provider."""

from copy import deepcopy
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest
from fastapi import FastAPI
from test_batch_worker_failures import Scenario
from test_batch_worker_failures import scenario as scenario
from workflow_lifecycle_fixtures import LifecycleEngine, access_factory

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelPolicies
from agent_platform_api.agent.runtime_worker import ConversationRuntimeWorker
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.analyst.domain import AnalystError, AnalystGenerationContext
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.batch_isolation import IsolatedBatch, RejectedItem
from agent_platform_api.platform_worker import (
    PlatformWorker,
    _ClosedAnalystModel,
    _report,
    build_worker,
    create_worker_app,
    main,
)

DSN = "postgresql://synthetic@127.0.0.1:1/synthetic?connect_timeout=2"


class _Loop:
    def __init__(self, batch: IsolatedBatch[object] | None = None, error: Exception | None = None):
        self.batch = batch if batch is not None else IsolatedBatch((), ())
        self.error = error
        self.calls = 0

    def run_once(self, limit: int = 100) -> IsolatedBatch[object]:
        del limit
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.batch


def test_disabled_worker_does_not_build_an_application(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PLATFORM_WORKER", raising=False)

    def forbidden(**_kwargs: object) -> None:
        raise AssertionError("application")

    monkeypatch.setattr("agent_platform_api.platform_worker.create_production_app", forbidden)
    assert main([]) == 1


def test_production_options_keep_policy_credentials_and_engines_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, object] = {}

    def capture(**kwargs: object) -> None:
        seen.update(kwargs)
        raise RuntimeError("stop")

    monkeypatch.setenv("PLATFORM_WORKER", "enabled")
    monkeypatch.setattr("agent_platform_api.platform_worker.create_production_app", capture)
    assert main([]) == 1
    assert seen == {
        "agent_runtime_management_enabled": True,
        "business_policy_management_enabled": False,
        "business_policy_runtime_enabled": False,
        "model_credentials_enabled": False,
        "model_credential_reveal_enabled": False,
    }


def test_closed_model_rejects_before_reading_a_provider() -> None:
    with pytest.raises(AnalystError, match="^analyst_model_not_configured$"):
        _ClosedAnalystModel().analyze(cast(AnalystGenerationContext, object()))


def test_infrastructure_error_stops_before_the_analyst_loop() -> None:
    analyst = _Loop()
    worker = PlatformWorker(_Loop(error=RuntimeError("database")), analyst)  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="^database$"):
        worker.run_once()
    assert analyst.calls == 0


def test_one_round_reports_counts_only(capsys: pytest.CaptureFixture[str]) -> None:
    rejected = (RejectedItem(uuid4()),)
    conversation = _Loop(IsolatedBatch(("done",), rejected))
    analyst = _Loop(IsolatedBatch((), ()))
    worker = PlatformWorker(conversation, analyst)  # type: ignore[arg-type]
    first, second = worker.run_once()
    assert len(first) == 1 and len(first.rejected) == 1
    assert second == () and second.rejected == ()
    _report("conversation", first)
    _report("analyst", second)
    output = capsys.readouterr().out
    assert output == "conversation succeeded=1 rejected=1\nanalyst succeeded=0 rejected=0\n"
    assert "database" not in output


def test_unreachable_store_leaves_local_flowable_idle(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    access_factory(monkeypatch, DSN)
    engine = LifecycleEngine()
    monkeypatch.setenv("PLATFORM_WORKER", "enabled")

    def reject_workflow(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("workflow")

    def reject_provider(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("provider")

    def unavailable_store(*_args: object, **_kwargs: object) -> None:
        raise ConnectionError("synthetic unavailable store")

    monkeypatch.setattr(psycopg, "connect", unavailable_store)
    monkeypatch.setattr("agent_platform_api.main.install_workflow_runtime", reject_workflow)
    monkeypatch.setattr("agent_platform_api.main.install_provider_runtime", reject_provider)
    assert main(["--limit", "1"]) == 1
    assert engine.health_calls == 0
    captured = capsys.readouterr()
    assert captured.out == "FAIL: platform worker unavailable; durable work retained\n"
    assert DSN not in captured.out and DSN not in captured.err
    app = create_worker_app()
    assert not hasattr(app.state, "workflow_runtime")
    assert not hasattr(app.state, "provider_runtime")
    worker = build_worker(app)
    with pytest.raises(AgentError, match="^agent_model_policy_unresolved$"):
        worker.conversation.policies.resolve(
            None, pool="agent_runtime", task="intent_classification", environment="TEST"
        )


def _memory_app(scenario: Scenario) -> FastAPI:
    """Keep real worker polling; only the empty Conversation repository is synthetic."""
    turns = Mock(spec=ConversationTurns)
    turns.repository = Mock()
    turns.repository.pending_runtime.return_value = ()
    conversation = ConversationRuntimeWorker(Mock(), turns, Mock(), AgentTestModelPolicies(()))
    application = FastAPI()
    application.state.agent_runtime_services = SimpleNamespace(worker=conversation)
    application.state.analyst_application = SimpleNamespace(service=scenario.worker.service)
    application.state.access_application = SimpleNamespace(
        repository=scenario.worker.access_repository,
        directory=scenario.worker.directory,
        authorization=scenario.worker.authorization,
        environment=scenario.worker.environment,
    )
    return application


def test_unconfigured_worker_preserves_requests_across_rounds_and_reconstruction(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    application = _memory_app(scenario)
    original = deepcopy(scenario.state.data)
    audits = tuple(scenario.security.audits)
    prepare = Mock(wraps=scenario.worker.service.prepare)
    fail = Mock(wraps=scenario.worker.service.fail)
    save = Mock(wraps=scenario.repository.save_turn)
    monkeypatch.setattr(scenario.worker.service, "prepare", prepare)
    monkeypatch.setattr(scenario.worker.service, "fail", fail)
    monkeypatch.setattr(scenario.repository, "save_turn", save)

    for _ in range(2):
        worker = build_worker(application)
        assert isinstance(worker.analyst, AnalystGenerationWorker)
        for _ in range(2):
            conversation, analyst = worker.run_once(2)
            assert tuple(conversation) == () and conversation.rejected == ()
            assert tuple(analyst) == ()
            assert tuple((item.id, item.status) for item in analyst.rejected) == tuple(
                (turn.id, "rejected") for turn in scenario.turns
            )
            assert scenario.state.data == original
            assert scenario.repository.pending() == scenario.turns
            assert all(turn.status == "accepted" and turn.job is None for turn in scenario.turns)
            assert tuple(scenario.security.audits) == audits
            prepare.assert_not_called()
            fail.assert_not_called()
            save.assert_not_called()
            assert scenario.model.calls == []


def test_unconfigured_single_run_rejects_before_claim(scenario: Scenario) -> None:
    worker = build_worker(_memory_app(scenario))
    original = deepcopy(scenario.state.data)
    first = scenario.turns[0]

    with pytest.raises(AnalystError, match="^analyst_model_not_configured$"):
        worker.analyst.run(first.conversation_id, first.id)

    assert scenario.state.data == original
    assert scenario.repository.pending() == scenario.turns


@pytest.mark.parametrize("entrypoint", ["run", "run_once"])
def test_unconfigured_worker_retains_standalone_constraint(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, entrypoint: str
) -> None:
    worker = build_worker(_memory_app(scenario))
    original = deepcopy(scenario.state.data)
    monkeypatch.setattr(
        "agent_platform_api.persistence.connection._active",
        SimpleNamespace(get=lambda: ("synthetic ambient transaction", None)),
    )

    with pytest.raises(RuntimeError, match="standalone transaction boundary"):
        if entrypoint == "run":
            first = scenario.turns[0]
            worker.analyst.run(first.conversation_id, first.id)
        else:
            worker.analyst.run_once()

    assert scenario.state.data == original


def test_analyst_polling_storage_failure_stops_and_main_redacts_diagnostics(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    application = _memory_app(scenario)
    worker = build_worker(application)
    original = deepcopy(scenario.state.data)
    pending = Mock(side_effect=ConnectionError("synthetic-private-database-diagnostic"))
    monkeypatch.setattr(scenario.repository, "pending", pending)

    with pytest.raises(ConnectionError, match="synthetic-private-database-diagnostic"):
        worker.run_once(2)

    monkeypatch.setenv("PLATFORM_WORKER", "enabled")
    monkeypatch.setattr("agent_platform_api.platform_worker.create_worker_app", lambda: application)
    assert main(["--poll", "--limit", "2"]) == 1
    assert pending.call_count == 2
    assert scenario.state.data == original
    captured = capsys.readouterr()
    assert captured.out == "FAIL: platform worker unavailable; durable work retained\n"
    assert captured.err == ""
