"""The platform worker hosts accepted loops and does not start Flowable or a provider."""

from typing import cast
from uuid import uuid4

import pytest
from workflow_lifecycle_fixtures import LifecycleEngine, access_factory

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.analyst.domain import AnalystError, AnalystGenerationContext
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

    monkeypatch.setattr(
        "agent_platform_api.main.install_workflow_runtime", reject_workflow
    )
    monkeypatch.setattr(
        "agent_platform_api.main.install_provider_runtime", reject_provider
    )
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
