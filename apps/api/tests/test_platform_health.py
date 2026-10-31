"""Composition readiness reports process state and never changes authorization."""

import io
import json
import os
import time
from email.message import Message
from pathlib import Path
from unittest.mock import Mock
from urllib.request import HTTPHandler, HTTPSHandler, Request
from urllib.response import addinfourl

import pytest
from workflow_lifecycle_fixtures import LifecycleEngine

from agent_platform_api.main import health
from agent_platform_api.platform_health import (
    WORKER_HEARTBEAT_MAX_AGE_SECONDS,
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

    def opener(url: str, timeout: float) -> None:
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
    assert json.loads(body)["last_success_at"] is None


@pytest.mark.parametrize(
    ("timestamp", "expected"),
    [
        pytest.param(1000.0, True, id="current"),
        pytest.param(1000 - WORKER_HEARTBEAT_MAX_AGE_SECONDS, True, id="boundary"),
        pytest.param(1000 - WORKER_HEARTBEAT_MAX_AGE_SECONDS - 0.001, False, id="expired"),
        pytest.param(1000.001, False, id="future"),
        pytest.param(0, False, id="old"),
        pytest.param(None, False, id="missing"),
        pytest.param(True, False, id="boolean-true"),
        pytest.param(False, False, id="boolean-false"),
        pytest.param("1000", False, id="string"),
        pytest.param(float("nan"), False, id="nan"),
        pytest.param(float("inf"), False, id="infinity"),
        pytest.param(float("-inf"), False, id="negative-infinity"),
        pytest.param(10**400, False, id="overflow"),
    ],
)
def test_worker_requires_a_fresh_successful_heartbeat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, timestamp: object, expected: bool
) -> None:
    monkeypatch.setattr(time, "time", lambda: 1000.0)
    status = tmp_path / "worker.json"
    body: dict[str, object] = {"pid": os.getpid(), "alive": True}
    if timestamp is not None:
        body["last_success_at"] = timestamp
    status.write_text(json.dumps(body))
    component = worker_status(str(status))
    assert component.up is expected
    assert ("ready yes" in report((component,))) is expected
    if expected:
        assert isinstance(timestamp, (int, float))
        assert f"last_success_at={float(timestamp)}" in report((component,))


def test_worker_success_time_is_not_refreshed_by_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from agent_platform_api import platform_worker
    from agent_platform_api.batch_isolation import IsolatedBatch

    status = tmp_path / "worker.json"
    monkeypatch.setenv("PLATFORM_WORKER", "enabled")
    monkeypatch.setenv("PLATFORM_WORKER_STATUS", str(status))
    monkeypatch.delenv("PLATFORM_EVENT_DELIVERY", raising=False)
    monkeypatch.setattr(time, "time", lambda: 1000.0)
    monkeypatch.setattr(platform_worker, "create_worker_app", lambda: object())
    worker = Mock()
    worker.run_once.side_effect = [
        (IsolatedBatch((), ()), IsolatedBatch((), ())),
        RuntimeError("private failure"),
    ]
    monkeypatch.setattr(platform_worker, "build_worker", lambda *_args: worker)
    successful: list[dict[str, object]] = []

    def next_round(_seconds: float) -> None:
        successful.append(json.loads(status.read_text()))
        monkeypatch.setattr(time, "time", lambda: 1010.0)

    monkeypatch.setattr(time, "sleep", next_round)
    assert platform_worker.main(["--poll"]) == 1
    assert successful == [
        {
            "pid": os.getpid(),
            "alive": True,
            "error_class": "",
            "last_success_at": 1000.0,
        }
    ]
    failed = json.loads(status.read_text())
    assert failed["last_success_at"] == 1000.0
    assert failed["alive"] is False
    assert failed["error_class"] == "RuntimeError"
    assert "private failure" not in capsys.readouterr().out
    assert not worker_status(str(status)).up


@pytest.mark.parametrize("successful_round", [False, True], ids=["worker-error", "status-error"])
def test_worker_status_write_errors_do_not_escape_or_disclose_original_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], successful_round: bool
) -> None:
    from agent_platform_api import platform_worker
    from agent_platform_api.batch_isolation import IsolatedBatch

    monkeypatch.setenv("PLATFORM_WORKER", "enabled")
    monkeypatch.setenv("PLATFORM_WORKER_STATUS", "/synthetic/worker.json")
    monkeypatch.delenv("PLATFORM_EVENT_DELIVERY", raising=False)
    application = Mock(return_value=object())
    if not successful_round:
        application.side_effect = RuntimeError("private original database detail")
    monkeypatch.setattr(platform_worker, "create_worker_app", application)
    worker = Mock()
    worker.run_once.return_value = (IsolatedBatch((), ()), IsolatedBatch((), ()))
    monkeypatch.setattr(platform_worker, "build_worker", lambda *_args: worker)
    failed_write = Mock(side_effect=PermissionError("private status path detail"))
    monkeypatch.setattr(os, "open", failed_write)
    assert platform_worker.main([]) == 1
    captured = capsys.readouterr()
    assert captured.out.endswith("FAIL: platform worker unavailable; durable work retained\n")
    assert "private" not in captured.out
    assert captured.err == ""
    assert failed_write.call_count == (2 if successful_round else 1)


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost:bad/health",
        "https://127.0.0.1:65536/health",
        "https://localhost:-1/health",
        "https://localhost:0/health",
        "https://[broken/health",
        "https://localhost/health",
        "http://localhost:8443/health",
        "https://outside.invalid:8443/health",
        "https://user:private@localhost:8443/health",
        "https://localhost:8443/health?private=detail",
        pytest.param(" https://localhost:8443/health", id="leading-space"),
        pytest.param("\x01https://localhost:8443/health", id="leading-control"),
        pytest.param("https://local\rhost:8443/health", id="hostname-cr"),
        pytest.param("https://local\nhost:8443/health", id="hostname-lf"),
        pytest.param("https://local\thost:8443/health", id="hostname-tab"),
        pytest.param("https://local\x00host:8443/health", id="hostname-nul"),
        pytest.param("https://local\x7fhost:8443/health", id="hostname-del"),
        pytest.param("https://localhost:8443/hea\rlth", id="path-cr"),
        pytest.param("https://localhost:8443/hea\nlth", id="path-lf"),
        pytest.param("https://localhost:8443/hea\tlth", id="path-tab"),
        pytest.param("https://localhost:8443/hea\x00lth", id="path-nul"),
        pytest.param("https://localhost:8443/hea\x7flth", id="path-del"),
    ],
)
def test_invalid_api_configuration_is_reported_down(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], url: str
) -> None:
    from agent_platform_api import platform_health

    forbidden = Mock(side_effect=AssertionError("must not connect"))
    monkeypatch.setattr(platform_health, "build_opener", forbidden)
    # A plain environment mapping also covers NUL, which the OS itself cannot store.
    monkeypatch.setattr(os, "environ", {"PLATFORM_HEALTH_API": url})
    monkeypatch.delenv("PLATFORM_WORKER_STATUS", raising=False)
    monkeypatch.delenv("PLATFORM_GATEWAY", raising=False)
    assert platform_health.main([]) == 1
    captured = capsys.readouterr()
    assert captured.out == "api down\nworker down\nready no\n"
    assert captured.err == ""
    forbidden.assert_not_called()


class _HealthResponse(addinfourl):
    def __init__(self, url: str, code: int, location: str = "") -> None:
        headers = Message()
        if location:
            headers["Location"] = location
        super().__init__(io.BytesIO(b'{"status":"ok"}'), headers, url, code)
        self.msg = "synthetic response"


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
@pytest.mark.parametrize(
    "target",
    [
        "https://outside.invalid/health",
        "http://127.0.0.1:8080/health",
    ],
)
def test_real_urllib_handlers_reject_every_redirect(
    monkeypatch: pytest.MonkeyPatch, code: int, target: str
) -> None:
    import socket

    visited: list[str] = []

    def response(_handler: HTTPSHandler | HTTPHandler, request: Request) -> _HealthResponse:
        visited.append(request.full_url)
        return _HealthResponse(request.full_url, code, target)

    monkeypatch.setattr(socket, "create_connection", Mock(side_effect=AssertionError("network")))
    monkeypatch.setattr(HTTPSHandler, "https_open", response)
    monkeypatch.setattr(HTTPHandler, "http_open", response)
    assert not api_status("https://127.0.0.1:8443/health").up
    assert visited == ["https://127.0.0.1:8443/health"]


def test_default_api_probe_ignores_environment_proxies(monkeypatch: pytest.MonkeyPatch) -> None:
    from urllib.request import ProxyHandler

    visited: list[str] = []

    def response(_handler: HTTPSHandler, request: Request) -> _HealthResponse:
        visited.append(request.full_url)
        assert request.host == "127.0.0.1:8443"
        return _HealthResponse(request.full_url, 200)

    monkeypatch.setenv("https_proxy", "http://outside.invalid:8123")
    monkeypatch.setenv("HTTPS_PROXY", "http://outside.invalid:8123")
    monkeypatch.setenv("no_proxy", "")
    monkeypatch.setenv("NO_PROXY", "")
    forbidden = Mock(side_effect=AssertionError("environment proxy"))
    monkeypatch.setattr(ProxyHandler, "proxy_open", forbidden)
    monkeypatch.setattr(HTTPSHandler, "https_open", response)
    assert api_status("https://127.0.0.1:8443/health").up
    assert visited == ["https://127.0.0.1:8443/health"]
    forbidden.assert_not_called()


@pytest.mark.parametrize("eventually_removed", [False, True])
def test_owned_pg_cleanup_observation_waits_boundedly_without_removing_resources(
    monkeypatch: pytest.MonkeyPatch, eventually_removed: bool,
) -> None:
    import platform_health_owned_fixtures as fixture
    from tools.analyst_owned_postgres import OwnedPg

    pg = OwnedPg("unix:///test-only.sock", "owned-container", "owned-name", "owner",
                 "image", 12345, "owned-volume")
    observations: list[tuple[str, ...]] = []
    clock = iter((0.0, 0.0, 11.0))
    monkeypatch.setattr(fixture.time, "monotonic", lambda: next(clock))
    sleeper = Mock()
    monkeypatch.setattr(fixture, "Event", lambda: sleeper)
    monkeypatch.setattr(fixture, "port_closed", lambda port: port == pg.port)

    def docker(endpoint: str, *arguments: str) -> str:
        assert endpoint == pg.endpoint
        observations.append(arguments)
        assert arguments in (("ps", "-aq", "--no-trunc"), ("volume", "ls", "-q"))
        if len(observations) > 2 and eventually_removed:
            return ""
        return pg.container_id if arguments[0] == "ps" else pg.volume

    monkeypatch.setattr(fixture, "_docker", docker)
    result = fixture.pg_removed(pg)
    assert result == {"container_removed": eventually_removed,
                      "volume_removed": eventually_removed, "port_closed": True}
    assert len(observations) == 4
    sleeper.wait.assert_called_once_with(0.05)
