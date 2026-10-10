"""No database/network required for configuration, lifecycle and queue profile boundaries."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from threading import Event
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from workflow_lifecycle_fixtures import LifecycleEngine, access_factory, configuration

from agent_platform_api import main
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.runtime.admission import DispatchAdmission
from agent_platform_api.runtime.local_runtime import install_workflow_runtime

DSN = "postgresql://synthetic@127.0.0.1:1/synthetic"


def configured(monkeypatch: pytest.MonkeyPatch) -> tuple[FastAPI, Any, LifecycleEngine, Any]:
    access = access_factory(monkeypatch, DSN)
    engine = LifecycleEngine()
    app = main.create_production_app(workflow_runtime=configuration(DSN, engine))
    return app, app.state.workflow_runtime, engine, access


def test_default_and_construction_do_not_start_or_connect(monkeypatch: pytest.MonkeyPatch) -> None:
    access_factory(monkeypatch, DSN)
    assert not hasattr(main.create_production_app().state, "workflow_runtime")
    app, runtime, engine, _ = configured(monkeypatch)
    assert engine.health_calls == 0 and engine.deploys == 0 and not runtime.active
    runtime.tick()
    assert runtime.last_code == "workflow_dispatch_closed"
    assert DSN not in repr(runtime.config) and "synthetic@" not in repr(runtime.config)
    with pytest.raises(ValueError, match="configuration"):
        install_workflow_runtime(app, runtime.config, runtime.access)


@pytest.mark.parametrize(
    "field,value",
    [
        ("dsn", DSN + "-other"),
        ("worker_processes", 2),
        ("worker_processes", True),
        ("reload_enabled", True),
        ("poll_seconds", 0),
        ("poll_seconds", True),
        ("poll_seconds", float("inf")),
        ("poll_seconds", float("nan")),
        ("health", LifecycleEngine()),
    ],
)
def test_bad_operator_configuration_rejects_without_io(
    monkeypatch: pytest.MonkeyPatch, field: str, value: Any
) -> None:
    access_factory(monkeypatch, DSN)
    engine = LifecycleEngine()
    config = replace(configuration(DSN, engine), **{field: value})
    with pytest.raises(ValueError, match="configuration"):
        main.create_production_app(workflow_runtime=config)
    assert engine.health_calls == 0


@pytest.mark.parametrize("broken", ["auth", "environment", "directory", "runtime", "authority"])
def test_mixed_graph_rejects_before_io(monkeypatch: pytest.MonkeyPatch, broken: str) -> None:
    app, runtime, engine, access = configured(monkeypatch)
    del app.state.workflow_runtime
    if broken == "auth":
        access = None
    elif broken == "environment":
        access.environment = "PROD"
    elif broken == "directory":
        access.directory._dsn = DSN + "-other"
    elif broken == "runtime":
        app.state.runtime_service.repository._dsn = DSN + "-other"
    else:
        app.state.task_action_service.human.authorization.repository = Mock()
    with pytest.raises(ValueError, match="configuration"):
        install_workflow_runtime(app, runtime.config, access)
    assert engine.health_calls == 0


def test_management_graph_uses_its_own_exact_s5_admission(monkeypatch: pytest.MonkeyPatch) -> None:
    access_factory(monkeypatch, DSN)
    engine = LifecycleEngine()
    app = main.create_production_app(
        agent_runtime_management_enabled=True, workflow_runtime=configuration(DSN, engine)
    )
    runtime, agent, publications = (
        app.state.workflow_runtime,
        app.state.agent_runtime_services,
        app.state.publication_services,
    )
    business, conversation = Mock(), Mock()
    monkeypatch.setattr(publications.actions, "require", business)
    monkeypatch.setattr(agent.execution, "require", conversation)
    receipt = Mock()
    port = runtime.dispatcher.admission
    assert runtime.tasks.admission is port
    for authority, expected in (
        ("business_capability", business),
        ("conversation_action", conversation),
    ):
        admission = DispatchAdmission(authority=authority, reference_id=uuid4())
        port.require(admission, receipt)
        expected.assert_called_once_with(admission, receipt)
    with pytest.raises(AccessDeniedError):
        port.require(DispatchAdmission(authority="forged", reference_id=uuid4()), receipt)
    app, runtime, _, _ = configured(monkeypatch)
    with pytest.raises(AccessDeniedError):
        runtime.dispatcher.admission.require(
            DispatchAdmission(authority="conversation_action", reference_id=uuid4()), receipt
        )


def test_lifespan_composes_stops_and_can_restart_without_overlapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    access = access_factory(monkeypatch, DSN)
    engine, dispatched = LifecycleEngine(), Event()
    events: list[str] = []
    app = main.create_production_app()

    @asynccontextmanager
    async def previous(_: FastAPI) -> AsyncIterator[None]:
        events.append("enter")
        try:
            yield
        finally:
            events.append("exit")

    app.router.lifespan_context = previous
    install_workflow_runtime(app, configuration(DSN, engine), access)
    runtime = app.state.workflow_runtime
    monkeypatch.setattr(runtime, "_require_test", lambda: None)
    monkeypatch.setattr(runtime, "tick", dispatched.set)

    async def run() -> None:
        for _ in range(2):
            dispatched.clear()
            async with app.router.lifespan_context(app):
                assert runtime.active
                assert await asyncio.to_thread(dispatched.wait, 2)
                with pytest.raises(ValueError, match="already_running"):
                    async with runtime.lifespan(app):
                        pytest.fail("duplicate worker started")
            assert not runtime.active and runtime.stopping.is_set()

    asyncio.run(run())
    assert engine.health_calls == 2 and events == ["enter", "exit", "enter", "exit"]


@pytest.mark.parametrize("version", [None, "9.0.0", "8.0.1"])
def test_health_failure_leaves_closed_worker(
    monkeypatch: pytest.MonkeyPatch, version: str | None
) -> None:
    app, runtime, engine, _ = configured(monkeypatch)
    engine.version = version
    monkeypatch.setattr(runtime, "_require_test", lambda: None)

    async def run() -> None:
        with pytest.raises(ValueError, match="start_unavailable"):
            async with app.router.lifespan_context(app):
                pytest.fail("unqualified engine admitted")

    asyncio.run(run())
    assert not runtime.active and not runtime._running and engine.health_calls == 1


@pytest.mark.parametrize(
    "kind,state",
    [(k, s) for k in ("deploy", "start", "task") for s in ("pending", "outcome_unknown")],
)
def test_v5_and_wrong_target_associations_skip_every_effect(
    monkeypatch: pytest.MonkeyPatch, kind: str, state: str
) -> None:
    _, runtime, _, _ = configured(monkeypatch)
    business, version, target, instance_id = uuid4(), uuid4(), uuid4(), uuid4()
    deployment = SimpleNamespace(
        id=target, business_id=business, version_id=version, definition_id="def", environment="TEST"
    )
    instance = SimpleNamespace(
        id=instance_id,
        deployment_id=target,
        business_id=business,
        version_id=version,
        definition_id="def",
    )
    receipt = SimpleNamespace(
        id=uuid4(),
        kind=kind,
        state=state,
        business_id=business,
        version_id=version,
        target_id=target if kind == "deploy" else instance_id,
    )
    repo = runtime.repository
    monkeypatch.setattr(repo, "deployment", lambda _: deployment)
    monkeypatch.setattr(repo, "instance", lambda _: instance)
    monkeypatch.setattr(
        runtime.tasks.commands,
        "command",
        lambda _: SimpleNamespace(
            before=SimpleNamespace(id=receipt.target_id), instance_id=instance_id
        ),
    )
    monkeypatch.setattr(
        runtime.service.versions,
        "version",
        lambda *_: SimpleNamespace(blueprint=SimpleNamespace(schema_version="5")),
    )
    assert not runtime._command_supported(receipt)
    assert not runtime._instance_supported(instance)
    monkeypatch.setattr(
        runtime.service.versions,
        "version",
        lambda *_: SimpleNamespace(blueprint=SimpleNamespace(schema_version="4")),
    )
    assert runtime._command_supported(receipt)
    receipt.version_id = uuid4()
    assert not runtime._command_supported(receipt)
    instance.definition_id = "foreign"
    assert not runtime._instance_supported(instance)


def test_queue_advances_across_blocked_items_and_stops_between_effects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, runtime, _, _ = configured(monkeypatch)
    runtime.active = True
    monkeypatch.setattr(runtime, "_require_test", lambda: None)
    rows = [SimpleNamespace(id=UUID(int=i + 1), kind="deploy", state="pending") for i in range(101)]
    cursors: list[UUID | None] = []

    def pending(*, after_id: UUID | None) -> tuple[SimpleNamespace, ...]:
        cursors.append(after_id)
        return tuple(row for row in rows if after_id is None or row.id > after_id)[:100]

    monkeypatch.setattr(runtime.repository, "pending_commands", pending)
    monkeypatch.setattr(runtime.repository, "active_instances", lambda **_: ())
    monkeypatch.setattr(runtime, "_command_supported", lambda row: row.id.int > 100)
    dispatch = Mock()
    monkeypatch.setattr(runtime.dispatcher, "dispatch", dispatch)
    runtime.tick()
    dispatch.assert_not_called()
    runtime.tick()
    dispatch.assert_called_once_with(rows[-1].id)
    assert cursors == [None, rows[99].id] and runtime._command_cursor is None
    dispatch.reset_mock()
    monkeypatch.setattr(runtime, "_command_supported", lambda _: True)
    dispatch.side_effect = lambda _: runtime.stopping.set()
    runtime.tick()
    assert dispatch.call_count == 1
    runtime.tick()
    assert dispatch.call_count == 1


def test_cancelled_shutdown_joins_old_worker_before_restart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, runtime, _, _ = configured(monkeypatch)
    entered, release = Event(), Event()
    monkeypatch.setattr(runtime, "_require_test", lambda: None)

    def in_flight() -> None:
        entered.set()
        assert release.wait(3)

    monkeypatch.setattr(runtime, "tick", in_flight)

    async def run() -> None:
        async def owner() -> None:
            async with app.router.lifespan_context(app):
                await asyncio.Event().wait()

        running = asyncio.create_task(owner())
        assert await asyncio.to_thread(entered.wait, 2)
        running.cancel()
        await asyncio.sleep(0)
        running.cancel()  # Cancel cleanup while the engine request is still in flight.
        await asyncio.sleep(0)
        assert runtime._running
        with pytest.raises(ValueError, match="already_running"):
            async with runtime.lifespan(app):
                pytest.fail("old worker still in flight")
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(running, 2)
        assert not runtime._running
        assert not [
            task for task in asyncio.all_tasks() if task.get_name() == "workflow-local-dispatch"
        ]
        async with app.router.lifespan_context(app):
            assert runtime.active
        assert not runtime.active

    asyncio.run(run())
