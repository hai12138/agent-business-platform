"""Offline launch-adapter tests; no listener, TLS material, engine or database use."""

import asyncio
import socket
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any, cast
from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest
import uvicorn
from test_content_live_runtime import graph as graph

from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.content import live_network_runner as network
from agent_platform_api.content.live_listeners import LocalListenerError
from agent_platform_api.content.live_runtime import install_content_live_runtime
from agent_platform_api.knowledge_engine.rc2_local_edge import Rc2LocalEdge
from agent_platform_api.knowledge_engine.rc2_provisioning import ProvisioningPlan


@pytest.fixture(autouse=True)
def no_io(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> None:
        pytest.fail("network-runner unit test attempted actual database/network/TLS I/O")

    original_socket = socket.socket

    def guarded_socket(*args: Any, **kwargs: Any) -> socket.socket:
        if args and args[0] == socket.AF_UNIX:
            return original_socket(*args, **kwargs)
        pytest.fail("network-runner unit test attempted a network socket")

    monkeypatch.setattr(psycopg, "connect", forbidden)
    monkeypatch.setattr(socket, "socket", guarded_socket)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(network, "serve_with_local_services", forbidden)


@pytest.fixture
def prepared(graph: NS) -> NS:
    configuration = replace(
        graph.config, target=replace(graph.config.target, endpoint="https://localhost:19448")
    )
    runtime = install_content_live_runtime(graph.app, configuration, graph.access)
    primary = uvicorn.Server(
        uvicorn.Config(graph.app, host="localhost", port=19444, log_config=None)
    )
    selected = network.ContentLocalNetwork(
        "https://localhost:19448", "https://localhost:19449",
        Path("unread-synthetic-cert"), Path("unread-synthetic-key"),
    )
    return NS(primary=primary, selected=selected, runtime=runtime, graph=graph)


def test_default_returns_the_exact_existing_server_without_graph_or_io() -> None:
    primary = uvicorn.Server(uvicorn.Config("unimported:app", log_config=None))
    primary.run = Mock()  # type: ignore[method-assign]
    returned = network.content_network_runner(primary)
    assert returned is primary
    returned.run()
    primary.run.assert_called_once_with()


def test_explicit_preparation_reuses_installed_graph_without_starting(prepared: NS) -> None:
    before = tuple(prepared.graph.app.routes)
    runner = network.content_network_runner(prepared.primary, prepared.selected)
    assert isinstance(runner, network.ContentNetworkRunner)
    assert runner.config is prepared.primary.config
    assert not runner.started
    services = network._services(prepared.primary, prepared.selected)
    assert [service.origin for service in services] == [
        "https://localhost:19449", "https://localhost:19448"
    ]
    assert services[0].application is prepared.runtime.broker_app
    assert prepared.graph.app.routes == list(before)
    assert services[0].application is not prepared.graph.app
    assert all(service.certificate == prepared.selected.certificate for service in services)
    assert "unread-synthetic-key" not in repr(runner) + repr(prepared.selected)
    prepared.graph.store.assert_not_called()
    prepared.graph.token.assert_not_called()


def test_original_loop_choice_server_and_started_state_are_preserved(
    prepared: NS, monkeypatch: pytest.MonkeyPatch,
) -> None:
    loops: list[asyncio.AbstractEventLoop] = []
    calls: list[tuple[uvicorn.Server, object]] = []

    def selected_loop() -> asyncio.AbstractEventLoop:
        loop = asyncio.new_event_loop()
        loops.append(loop)
        return loop

    monkeypatch.setattr(prepared.primary.config, "get_loop_factory", lambda: selected_loop)

    async def serve(primary: uvicorn.Server, services: object) -> None:
        calls.append((primary, services))
        assert asyncio.get_running_loop() is loops[0]
        primary.started = True

    monkeypatch.setattr(network, "serve_with_local_services", serve)
    runner = network.content_network_runner(prepared.primary, prepared.selected)
    assert not loops and not calls
    runner.run()
    assert len(calls) == 1 and calls[0][0] is prepared.primary
    assert len(loops) == 1 and loops[0].is_closed()
    assert runner.started and runner.config is prepared.primary.config
    prepared.graph.token.assert_not_called()


@pytest.mark.parametrize("cancelled", [False, True])
def test_supervisor_failure_or_cancellation_propagates_without_another_start(
    prepared: NS, monkeypatch: pytest.MonkeyPatch, cancelled: bool,
) -> None:
    calls: list[object] = []

    async def serve(primary: uvicorn.Server, services: object) -> None:
        calls.append(primary)
        if cancelled:
            raise asyncio.CancelledError
        raise LocalListenerError("local_listener_startup_failed")

    monkeypatch.setattr(network, "serve_with_local_services", serve)
    runner = network.content_network_runner(prepared.primary, prepared.selected)
    expected = asyncio.CancelledError if cancelled else LocalListenerError
    with pytest.raises(expected):
        runner.run()
    assert calls == [prepared.primary] and not runner.started


@pytest.mark.parametrize(
    "change",
    [
        "uninstalled", "wrong-access", "development", "prod", "wrong-command",
        "wrong-publication", "wrong-command-live", "wrong-transport", "wrong-engine",
        "ordinary-api-broker", "foreign-broker", "duplicate-port", "invalid-path",
        "started", "exiting", "workers", "reload", "all-interface", "middleware-started",
        "bad-provisioning-origin", "bad-provisioning-plan",
    ],
)
def test_invalid_or_changed_graph_rejects_before_any_launch(prepared: NS, change: str) -> None:
    p, selected, graph = prepared.primary, prepared.selected, prepared.graph
    if change == "uninstalled":
        del graph.app.state.content_live_runtime
    elif change == "wrong-access":
        graph.app.state.access_application = object()
    elif change == "development":
        graph.access.authorization._platform_access_mode = PlatformAccessMode.DEVELOPMENT
    elif change == "prod":
        graph.access.environment = "PROD"
    elif change == "wrong-command":
        graph.app.state.content_live_service = object()
    elif change == "wrong-publication":
        graph.app.state.content_live_v2_service = object()
    elif change == "wrong-command-live":
        prepared.runtime.composition.commands.live = object()
    elif change == "wrong-transport":
        prepared.runtime.composition.live.transport = object()
    elif change == "wrong-engine":
        selected = replace(selected, engine_origin="https://localhost:18443")
    elif change == "ordinary-api-broker":
        object.__setattr__(prepared.runtime.composition, "broker_app", graph.app)
    elif change == "foreign-broker":
        selected = replace(selected, broker_origin="https://example.test:19449")
    elif change == "duplicate-port":
        selected = replace(selected, broker_origin="https://localhost:19444")
    elif change == "invalid-path":
        selected = replace(selected, private_key=cast(Any, "path-not-explicit"))
    elif change == "started":
        p.started = True
    elif change == "exiting":
        p.should_exit = True
    elif change == "workers":
        p.config.workers = 2
    elif change == "reload":
        p.config.reload = True
    elif change == "all-interface":
        p.config.host = "0.0.0.0"
    elif change == "middleware-started":
        graph.app.middleware_stack = object()
    else:
        plan = ProvisioningPlan(
            uuid4(), "tenant", "OpenAI-API-Compatible", "wire-model",
            "https://localhost:19447/v1" if change == "bad-provisioning-origin"
            else "https://localhost:19449/v1", 0 if change == "bad-provisioning-plan" else 512,
        )
        selected = replace(selected, provisioning=plan)
    with pytest.raises(LocalListenerError, match="^content_local_network_configuration$"):
        network.content_network_runner(p, selected)
    graph.token.assert_not_called()


def test_preparation_is_rechecked_when_the_launcher_actually_runs(prepared: NS) -> None:
    runner = network.content_network_runner(prepared.primary, prepared.selected)
    prepared.graph.app.state.content_live_v2_service = object()
    with pytest.raises(LocalListenerError, match="configuration"):
        runner.run()
    assert not prepared.primary.started


def test_optional_setup_allowlist_is_bound_to_exact_broker(prepared: NS) -> None:
    plan = ProvisioningPlan(
        uuid4(), "tenant", "OpenAI-API-Compatible", "wire-model", "https://localhost:19449/v1", 512
    )
    selected = replace(prepared.selected, provisioning=plan)
    services = network._services(prepared.primary, selected)
    edge = services[1].application
    assert isinstance(edge, Rc2LocalEdge)
    assert edge.provisioning is plan
    assert edge.origin == prepared.runtime.composition.live.transport.target.endpoint
