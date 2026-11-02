"""No-socket lifecycle doubles; passing here does not prove retained TLS topology."""

import asyncio
import socket
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any, cast
from unittest.mock import Mock

import psycopg
import pytest
from fastapi import FastAPI
from starlette.types import Message, Receive, Scope, Send

from agent_platform_api.content import live_listeners as listeners
from agent_platform_api.content_provider.http import create_broker_app
from agent_platform_api.knowledge_engine.rc2_local_edge import Rc2LocalEdge


@pytest.fixture(autouse=True)
def no_io(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> None:
        pytest.fail("listener unit test attempted actual database/socket/TLS file I/O")

    monkeypatch.setattr(psycopg, "connect", forbidden)
    original_socket = socket.socket

    def network_socket_guard(*args: Any, **kwargs: Any) -> socket.socket:
        # asyncio's local self-pipe uses AF_UNIX; all network sockets remain forbidden.
        if args and args[0] == socket.AF_UNIX:
            return original_socket(*args, **kwargs)
        pytest.fail("pure test attempted a network socket")

    monkeypatch.setattr(socket, "socket", network_socket_guard)
    monkeypatch.setattr(listeners, "verify_server_tls", forbidden)


def services() -> tuple[listeners.LocalTlsService, ...]:
    broker = create_broker_app(cast(Any, object()))  # Identity omitted: deny; never executed here.
    edge = Rc2LocalEdge("https://localhost:19448", allow_data=True)
    return (
        listeners.LocalTlsService(
            "content_broker",
            "https://localhost:19447",
            broker,
            Path("synthetic-cert"),
            Path("synthetic-key"),
        ),
        listeners.LocalTlsService(
            "rc2_edge",
            "https://localhost:19448",
            edge,
            Path("synthetic-cert"),
            Path("synthetic-key"),
        ),
    )


class FakeServer:
    def __init__(self, behavior: str = "wait", port: int = 19444) -> None:
        self.config = NS(host="localhost", port=port)
        self.started = False
        self.should_exit = False
        self.force_exit = False
        self.calls = 0
        self.behavior = behavior
        self.servers = [Mock()]
        self.stopped = False

    async def serve(self) -> None:
        self.calls += 1
        try:
            if self.behavior == "bind-failure":
                raise SystemExit(1)
            if self.behavior == "early-exit":
                return
            self.started = self.behavior != "not-ready"
            if self.behavior == "finish":
                await asyncio.sleep(0.04)
                return
            if self.behavior == "late-exit":
                await asyncio.sleep(0.02)
                return
            while not self.should_exit or self.behavior == "ignore-stop":
                await asyncio.sleep(0.001)
        finally:
            self.stopped = True
            for server in self.servers:
                server.close()


def group(
    monkeypatch: pytest.MonkeyPatch, primary: FakeServer, children: tuple[FakeServer, ...]
) -> Mock:
    tls = Mock(side_effect=lambda origin, *args: int(origin.rsplit(":", 1)[1]))
    monkeypatch.setattr(listeners, "verify_server_tls", tls)
    monkeypatch.setattr(listeners, "_server", Mock(side_effect=children))
    return tls


def test_default_none_preserves_primary_serve_without_extra_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary = FakeServer("finish")
    factory = Mock(side_effect=AssertionError("no side listener expected"))
    monkeypatch.setattr(listeners, "_server", factory)
    asyncio.run(listeners.serve_with_local_services(cast(Any, primary)))
    assert primary.calls == 1 and primary.stopped
    assert not primary.should_exit  # Supervisor did not modify the original shutdown behavior.
    factory.assert_not_called()


def test_group_owns_readiness_and_stops_children_after_primary_finishes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary, a, b = FakeServer("finish"), FakeServer(port=19447), FakeServer(port=19448)
    tls = group(monkeypatch, primary, (a, b))
    asyncio.run(listeners.serve_with_local_services(cast(Any, primary), services()))
    assert tls.call_count == 2
    assert all(
        server.calls == 1 and server.stopped and server.should_exit for server in (primary, a, b)
    )
    assert not any(server.force_exit for server in (primary, a, b))


@pytest.mark.parametrize(
    "behavior,code",
    [
        ("early-exit", "startup_failed"),
        ("bind-failure", "startup_failed"),
        ("late-exit", "runtime_failed"),
    ],
)
def test_any_child_failure_stops_primary_and_peer_without_respawn(
    monkeypatch: pytest.MonkeyPatch, behavior: str, code: str
) -> None:
    primary, a, b = FakeServer(), FakeServer(behavior, 19447), FakeServer(port=19448)
    group(monkeypatch, primary, (a, b))
    with pytest.raises(listeners.LocalListenerError, match=code):
        asyncio.run(listeners.serve_with_local_services(cast(Any, primary), services()))
    assert all(
        server.calls == 1 and server.stopped and server.should_exit for server in (primary, a, b)
    )


def test_startup_timeout_stops_all_without_waiting_for_real_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary, a, b = FakeServer(), FakeServer("not-ready", 19447), FakeServer(port=19448)
    group(monkeypatch, primary, (a, b))
    timeout = asyncio.timeout
    monkeypatch.setattr(asyncio, "timeout", lambda _: timeout(0.03))
    with pytest.raises(listeners.LocalListenerError, match="startup_failed"):
        asyncio.run(listeners.serve_with_local_services(cast(Any, primary), services()))
    assert all(server.stopped for server in (primary, a, b))


def test_cancellation_runs_owned_cleanup_and_propagates(monkeypatch: pytest.MonkeyPatch) -> None:
    primary, a, b = FakeServer(), FakeServer(port=19447), FakeServer(port=19448)
    group(monkeypatch, primary, (a, b))

    async def run() -> None:
        task = asyncio.create_task(
            listeners.serve_with_local_services(cast(Any, primary), services())
        )
        await asyncio.sleep(0.02)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert all(server.stopped and server.should_exit for server in (primary, a, b))


def test_nonresponsive_child_is_force_closed_and_cancelled_boundedly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary, a, b = FakeServer("finish"), FakeServer("ignore-stop", 19447), FakeServer(port=19448)
    group(monkeypatch, primary, (a, b))
    wait = asyncio.wait

    async def bounded(*args: Any, **kwargs: Any) -> Any:
        if kwargs.get("timeout") is not None:
            kwargs["timeout"] = 0.02
        return await wait(*args, **kwargs)

    monkeypatch.setattr(asyncio, "wait", bounded)
    asyncio.run(listeners.serve_with_local_services(cast(Any, primary), services()))
    assert a.stopped and a.force_exit
    assert a.servers[0].close.call_count >= 1


@pytest.mark.parametrize(
    "bad",
    [
        "foreign-origin",
        "duplicate-port",
        "duplicate-kind",
        "ordinary-api",
        "foreign-edge-origin",
        "all-interface-primary",
        "already-started",
    ],
)
def test_invalid_composition_rejects_before_tls_or_server_start(
    monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    primary = FakeServer()
    selected = services()
    if bad == "foreign-origin":
        selected = (replace(selected[0], origin="https://127.0.0.1:19447"),)
    elif bad == "duplicate-port":
        selected = (replace(selected[0], origin="https://localhost:19444"),)
    elif bad == "duplicate-kind":
        selected = (selected[0], replace(selected[0], origin="https://localhost:19449"))
    elif bad == "ordinary-api":
        selected = (replace(selected[0], application=FastAPI()),)
    elif bad == "foreign-edge-origin":
        selected = (replace(selected[1], origin="https://localhost:19449"),)
    elif bad == "all-interface-primary":
        primary.config.host = "0.0.0.0"
    else:
        primary.started = True
    tls = Mock(side_effect=AssertionError("invalid config must not read TLS material"))
    factory = Mock(side_effect=AssertionError("invalid config must not construct servers"))
    monkeypatch.setattr(listeners, "verify_server_tls", tls)
    monkeypatch.setattr(listeners, "_server", factory)
    with pytest.raises(listeners.LocalListenerError, match="configuration"):
        asyncio.run(listeners.serve_with_local_services(cast(Any, primary), selected))
    tls.assert_not_called()
    factory.assert_not_called()
    assert primary.calls == 0


def test_tls_failure_before_start_preserves_original_api(monkeypatch: pytest.MonkeyPatch) -> None:
    primary = FakeServer()
    monkeypatch.setattr(
        listeners, "verify_server_tls", Mock(side_effect=ValueError("private TLS details"))
    )
    with pytest.raises(listeners.LocalListenerError, match="^local_listener_configuration$"):
        asyncio.run(listeners.serve_with_local_services(cast(Any, primary), services()))
    assert primary.calls == 0 and not primary.should_exit


def test_secondary_server_uses_only_localhost_and_does_not_claim_process_signals() -> None:
    for service in services():
        server = listeners._server(service)
        config = server.config
        assert config.host == "localhost" and config.port == service.port()
        assert config.workers == 1 and not config.reload and not config.proxy_headers
        assert not config.access_log and config.log_config is None and config.log_level is None
        assert config.ws == "none" and config.limit_concurrency == 8
        assert config.timeout_graceful_shutdown == 5
        assert isinstance(server, listeners._SecondaryServer)
        with server.capture_signals():
            pass


def test_broker_slow_body_and_raw_errors_are_bounded_without_disclosing_payload() -> None:
    async def run(slow: bool) -> list[Message]:
        messages: list[Message] = []

        async def receive() -> Message:
            await asyncio.sleep(1)
            return {"type": "http.request", "body": b"private"}

        async def send(message: Message) -> None:
            messages.append(message)

        async def app(scope: Scope, receive: Receive, send: Send) -> None:
            if slow:
                await receive()
            raise RuntimeError("private-provider-secret")

        await listeners._BoundedApplication(app, 0.01)(cast(Scope, {"type": "http"}), receive, send)
        return messages

    for slow in (True, False):
        result = asyncio.run(run(slow))
        assert result[0]["status"] == 503 and b"private" not in result[1]["body"]


def test_started_response_is_not_replaced_after_application_failure() -> None:
    async def run() -> list[Message]:
        messages: list[Message] = []

        async def receive() -> Message:
            return {"type": "http.disconnect"}

        async def send(message: Message) -> None:
            messages.append(message)

        async def app(scope: Scope, receive: Receive, send: Send) -> None:
            await send({"type": "http.response.start", "status": 200, "headers": []})
            raise RuntimeError("private-response")

        await listeners._BoundedApplication(app, 1)(cast(Scope, {"type": "http"}), receive, send)
        return messages

    assert [event["type"] for event in asyncio.run(run())] == ["http.response.start"]
