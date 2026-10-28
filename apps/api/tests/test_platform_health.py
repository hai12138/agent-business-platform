"""Composition readiness reports process state and never changes authorization."""

import os
from pathlib import Path

import pytest
from workflow_lifecycle_fixtures import LifecycleEngine

from agent_platform_api.main import health
from agent_platform_api.platform_health import (
    Component,
    api_status,
    error_class,
    gateway_status,
    readiness,
    report,
    worker_status,
    write_gateway_status,
    write_worker_status,
)


def test_error_class_drops_the_message() -> None:
    assert error_class(RuntimeError("secret database detail")) == "RuntimeError"


def test_missing_component_is_not_ready(tmp_path: Path) -> None:
    worker = tmp_path / "worker.json"
    gateway = tmp_path / "gateway.json"
    write_worker_status(str(worker), pid=os.getpid())
    write_gateway_status(str(gateway), os.getpid())
    components = (
        Component("api", True),
        worker_status(str(worker)),
        gateway_status(str(gateway)),
    )
    assert readiness(components)
    assert not readiness((Component("api", True), Component("worker", False, "RuntimeError")))
    failed = report((Component("worker", False, "RuntimeError"),))
    assert "secret" not in failed
    assert "error_class=RuntimeError" in failed
    assert "ready no" in failed


def test_api_health_stays_local_and_flowable_is_idle() -> None:
    engine = LifecycleEngine()
    assert health() == {"status": "ok", "phase": "S0"}
    assert not api_status("http://localhost:1/health").up
    assert not api_status("https://example.test/health").up
    seen: list[str] = []

    def opener(url: str, timeout: float):
        seen.append(url)
        assert timeout == 2
        raise OSError("secret")

    assert not api_status("https://127.0.0.1:9/health", opener).up
    assert seen == ["https://127.0.0.1:9/health"]
    assert engine.health_calls == 0
    from agent_platform_api import platform_health

    source = Path(platform_health.__file__).read_text().lower()
    assert "agent_platform_api.authorization" not in source and "flowable" not in source


def test_worker_failure_records_only_the_class(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from agent_platform_api.platform_worker import main

    status = tmp_path / "worker.json"
    monkeypatch.setenv("PLATFORM_WORKER", "enabled")
    monkeypatch.setenv("PLATFORM_WORKER_STATUS", str(status))
    monkeypatch.delenv("PLATFORM_EVENT_DELIVERY", raising=False)

    def broken() -> None:
        raise RuntimeError("do not print")

    monkeypatch.setattr("agent_platform_api.platform_worker.create_worker_app", broken)
    assert main(["--limit", "1"]) == 1
    captured = capsys.readouterr().out
    assert captured == "FAIL: platform worker unavailable; durable work retained\n"
    body = status.read_text()
    assert "do not print" not in body
    assert '"error_class":"RuntimeError"' in body
    assert not worker_status(str(status)).up
