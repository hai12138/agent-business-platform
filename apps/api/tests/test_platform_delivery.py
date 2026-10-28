"""Registered local delivery stays out of the platform worker until explicitly enabled."""

import os
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

import pytest
from workflow_lifecycle_fixtures import LifecycleEngine

from agent_platform_api.batch_isolation import IsolatedBatch
from agent_platform_api.events.delivery import Delivery, EventEnvelope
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


def _result(state: Literal["pending", "skipped", "delivered", "retry", "dead"]) -> Delivery:
    return Delivery(
        id=uuid4(),
        sequence=1,
        subscription_id=uuid4(),
        revision=1,
        state=state,
        attempts=1,
        next_attempt_at=datetime.now(UTC),
        event=EventEnvelope(
            id=uuid4(),
            stream="model_governance",
            payload={"private": "never-log-payload"},
        ),
    )


class _Delivery:
    def __init__(self, results: tuple[Delivery, ...] | None = None) -> None:
        self.calls = 0
        self.results = (_result("delivered"),) if results is None else results

    def run_once(self, limit: int = 100) -> tuple[Delivery, ...]:
        del limit
        self.calls += 1
        return self.results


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
    assert delivery.calls == 1 and worker.deliveries == delivery.results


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

    monkeypatch.setattr("agent_platform_api.events.worker.build_installed_delivery", forbidden)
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


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        (
            tuple(_result(state) for state in ("delivered", "retry", "dead", "pending", "skipped")),
            1,
        ),
        ((_result("retry"), _result("dead")), 0),
        ((_result("pending"), _result("skipped")), 0),
        ((), 0),
    ],
    ids=["mixed", "all-failed", "unfinished", "empty"],
)
def test_completed_count_excludes_every_non_delivered_state(
    results: tuple[Delivery, ...],
    expected: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PLATFORM_WORKER", "enabled")
    monkeypatch.setenv("PLATFORM_EVENT_DELIVERY", "enabled")
    monkeypatch.setenv("PLATFORM_EVENT_SUBSCRIPTIONS", str(uuid4()))
    monkeypatch.setenv("PLATFORM_DATABASE_URL", "unused-memory-port")
    delivery = _Delivery(results)
    monkeypatch.setattr(
        "agent_platform_api.events.worker.build_installed_delivery",
        lambda *_args: delivery,
    )
    monkeypatch.setattr("agent_platform_api.platform_worker.create_worker_app", lambda: object())
    monkeypatch.setattr(
        "agent_platform_api.platform_worker.build_worker",
        lambda _application, delivery=None: PlatformWorker(_Loop(), _Loop(), delivery),  # type: ignore[arg-type]
    )
    assert main(["--limit", "100"]) == 0
    assert delivery.calls == 1
    assert capsys.readouterr().out == (
        "conversation succeeded=0 rejected=0\nanalyst succeeded=0 rejected=0\n"
        f"delivery completed={expected}\n"
    )


def test_delivery_results_are_reset_for_empty_and_interrupted_rounds() -> None:
    conversation, analyst, delivery = _Loop(), _Loop(), _Delivery()
    worker = PlatformWorker(conversation, analyst, delivery)  # type: ignore[arg-type]
    worker.run_once()
    first_round = worker.deliveries
    assert first_round == delivery.results
    delivery.results = ()
    worker.run_once()
    empty_round = worker.deliveries
    assert empty_round == ()
    delivery.results = (_result("delivered"),)
    worker.run_once()
    recovered_round = worker.deliveries
    assert recovered_round == delivery.results
    analyst.error = ConnectionError("private-storage-error")
    with pytest.raises(ConnectionError, match="^private-storage-error$"):
        worker.run_once()
    assert delivery.calls == 3
    assert worker.deliveries == ()
