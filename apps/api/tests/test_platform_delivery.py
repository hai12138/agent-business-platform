"""Registered local delivery stays out of the platform worker until explicitly enabled."""

import os
from uuid import uuid4

import pytest
from workflow_lifecycle_fixtures import LifecycleEngine

from agent_platform_api.batch_isolation import IsolatedBatch
from agent_platform_api.platform_worker import PlatformWorker, event_subscriptions, main


class _Loop:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def run_once(self, limit: int = 100) -> IsolatedBatch[object]:
        del limit
        self.calls += 1
        if self.error is not None:
            raise self.error
        return IsolatedBatch((), ())


class _Delivery:
    def __init__(self) -> None:
        self.calls = 0

    def run_once(self, limit: int = 100) -> tuple[str, ...]:
        del limit
        self.calls += 1
        return ("done",)


def test_delivery_is_skipped_until_the_earlier_loops_finish() -> None:
    delivery = _Delivery()
    worker = PlatformWorker(_Loop(error=RuntimeError("database")), _Loop(), delivery)  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="^database$"):
        worker.run_once()
    assert delivery.calls == 0


def test_registered_delivery_runs_after_both_loops() -> None:
    delivery = _Delivery()
    worker = PlatformWorker(_Loop(), _Loop(), delivery)  # type: ignore[arg-type]
    worker.run_once()
    assert delivery.calls == 1 and worker.deliveries == ("done",)


def test_subscriptions_reject_duplicates_and_blank_values(monkeypatch: pytest.MonkeyPatch) -> None:
    identifier = str(uuid4())
    monkeypatch.setenv("PLATFORM_EVENT_SUBSCRIPTIONS", f"{identifier},{identifier}")
    with pytest.raises(ValueError, match="^platform_worker_not_enabled$"):
        event_subscriptions()
    monkeypatch.setenv("PLATFORM_EVENT_SUBSCRIPTIONS", "not-a-uuid")
    with pytest.raises(ValueError, match="^platform_worker_not_enabled$"):
        event_subscriptions()


def test_default_process_does_not_construct_delivery(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PLATFORM_WORKER", "enabled")
    monkeypatch.delenv("PLATFORM_EVENT_DELIVERY", raising=False)
    engine = LifecycleEngine()

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("delivery")

    monkeypatch.setattr(
        "agent_platform_api.events.worker.build_installed_delivery", forbidden
    )
    monkeypatch.setattr("agent_platform_api.platform_worker.create_worker_app", lambda: object())
    monkeypatch.setattr(
        "agent_platform_api.platform_worker.build_worker",
        lambda _application, delivery=None: PlatformWorker(_Loop(), _Loop(), delivery),  # type: ignore[arg-type]
    )
    assert main(["--limit", "1"]) == 0
    assert engine.health_calls == 0
    assert capsys.readouterr().out == (
        "conversation succeeded=0 rejected=0\nanalyst succeeded=0 rejected=0\n"
    )
    assert "database" not in capsys.readouterr().out


def test_enabled_delivery_reports_only_the_count(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    identifier = uuid4()
    monkeypatch.setenv("PLATFORM_WORKER", "enabled")
    monkeypatch.setenv("PLATFORM_EVENT_DELIVERY", "enabled")
    monkeypatch.setenv("PLATFORM_EVENT_SUBSCRIPTIONS", str(identifier))
    monkeypatch.setenv("PLATFORM_DATABASE_URL", "postgresql://secret@127.0.0.1:1/secret")
    seen: dict[str, object] = {}

    def build(dsn: str, subscriptions: tuple[object, ...]) -> _Delivery:
        seen["dsn"] = dsn
        seen["subscriptions"] = subscriptions
        return _Delivery()

    monkeypatch.setattr("agent_platform_api.events.worker.build_installed_delivery", build)
    monkeypatch.setattr("agent_platform_api.platform_worker.create_worker_app", lambda: object())
    monkeypatch.setattr(
        "agent_platform_api.platform_worker.build_worker",
        lambda _application, delivery=None: PlatformWorker(_Loop(), _Loop(), delivery),  # type: ignore[arg-type]
    )
    assert main(["--limit", "1"]) == 0
    assert seen["subscriptions"] == (identifier,)
    output = capsys.readouterr().out
    assert output.endswith("delivery completed=1\n")
    assert "secret" not in output
    assert os.environ["PLATFORM_DATABASE_URL"] not in output
