"""The production in-process worker composes the existing durable S4 bridge."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from workflow_lifecycle_fixtures import LifecycleEngine, access_factory, configuration

from agent_platform_api import main
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.integrations.settings import IntegrationSettings
from agent_platform_api.runtime.local_runtime import install_workflow_runtime

DSN = "postgresql://synthetic@localhost:1/synthetic"


def configured(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any, Any]:
    access = access_factory(monkeypatch, DSN)
    monkeypatch.setattr(main, "read_integration_settings", IntegrationSettings)
    engine = LifecycleEngine()
    app = main.create_production_app(workflow_runtime=configuration(DSN, engine))
    return app, app.state.workflow_runtime, access


def test_bridge_uses_the_same_runtime_engine_and_retained_history_without_io(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, worker, _ = configured(monkeypatch)
    bridge = worker.capabilities
    assert bridge.runtime is worker.repository
    assert bridge.versions is worker.service.versions
    assert bridge.capabilities is app.state.capability_runtime
    assert bridge.engine is worker.config.workflow
    assert bridge.repository is worker.monitor.lifecycle.capability_history
    assert bridge.repository._dsn == DSN
    assert worker.config.health.health_calls == 0 and not worker.active


@pytest.mark.parametrize("broken", ["ledger", "catalog", "directory", "policy", "provider", "port"])
def test_mixed_capability_graph_is_rejected_before_effects(
    monkeypatch: pytest.MonkeyPatch,
    broken: str,
) -> None:
    app, worker, access = configured(monkeypatch)
    del app.state.workflow_runtime
    service = app.state.capability_runtime
    if broken == "port":
        monkeypatch.setattr(worker.config.workflow, "waiting_activities", None)
    else:
        repository = {
            "ledger": service.ledger.repository,
            "catalog": service.registry.repository,
            "directory": service.authority.directory,
            "policy": service.authority.egress,
            "provider": service.providers.registry.repository,
        }[broken]
        repository._dsn += "-foreign"
    with pytest.raises(ValueError, match="workflow_capability_configuration"):
        install_workflow_runtime(app, worker.config, access)
    assert worker.config.health.health_calls == 0


@pytest.mark.parametrize("case", ["normal", "held", "denied", "stop", "human_only", "terminal"])
def test_tick_uses_durable_occurrences_before_observing_completion(
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    _, worker, _ = configured(monkeypatch)
    worker.active = True
    monkeypatch.setattr(worker.capabilities.repository, "list", lambda _: ())
    monkeypatch.setattr(worker.capability_operations.repository, "pending", lambda **_: ())
    monkeypatch.setattr(worker, "_require_test", lambda: None)
    monkeypatch.setattr(worker.repository, "pending_commands", lambda **_: ())
    instance = SimpleNamespace(
        id=uuid4(),
        business_id=uuid4(),
        version_id=uuid4(),
        workflow_state="completed" if case == "terminal" else "running",
    )
    monkeypatch.setattr(worker.repository, "active_instances", lambda **_: (instance,))
    monkeypatch.setattr(worker, "_instance_supported", lambda _: True)
    monkeypatch.setattr(
        worker.service.versions,
        "version",
        lambda *_: SimpleNamespace(
            blueprint=SimpleNamespace(
                runtime_definition=SimpleNamespace(
                    capability_nodes=() if case == "human_only" else (object(),),
                )
            ),
        ),
    )
    events: list[str] = []
    occurrence = SimpleNamespace(id=uuid4())

    def synchronize(identifier: Any) -> tuple[Any, ...]:
        assert identifier == instance.id
        events.append("capability-read")
        if case == "denied":
            raise CapabilityConflict("current denial")
        return (occurrence,)

    def dispatch(identifier: Any) -> Any:
        assert identifier == occurrence.id
        events.append("capability-dispatch")
        if case == "stop":
            worker.stopping.set()
        return SimpleNamespace(state="waiting" if case == "held" else "resumed")

    monkeypatch.setattr(worker.capabilities, "synchronize", synchronize)
    monkeypatch.setattr(worker.capabilities, "dispatch", dispatch)
    observe = Mock(side_effect=lambda _: events.append("observe") or ())
    monkeypatch.setattr(worker.monitor, "synchronize", observe)
    worker.tick()
    if case in ("human_only", "terminal"):
        assert events == ["observe"]
    elif case == "denied":
        assert events == ["capability-read"]
        assert worker.last_code == "workflow_observation_unavailable"
    elif case == "stop":
        assert events == ["capability-read", "capability-dispatch"]
    else:
        assert events == ["capability-read", "capability-dispatch", "observe"]
        # A held invocation is checked through the bridge; the worker never re-enqueues it.
        worker.tick()
        assert events == ["capability-read", "capability-dispatch", "observe"] * 2


def test_operations_dispatch_only_explicit_intents_linked_to_current_instance(monkeypatch):
    app, worker, _ = configured(monkeypatch)
    assert worker.capability_operations is app.state.capability_operations
    target, unrelated = uuid4(), uuid4()
    operation, foreign = (
        SimpleNamespace(id=uuid4(), invocation_id=target),
        SimpleNamespace(id=uuid4(), invocation_id=unrelated),
    )
    monkeypatch.setattr(
        worker.capabilities.repository, "list", lambda _: (SimpleNamespace(invocation_id=target),)
    )
    monkeypatch.setattr(
        worker.capability_operations.repository, "pending", lambda **_: (foreign, operation)
    )
    dispatch = Mock()
    monkeypatch.setattr(worker.capability_operations, "dispatch", dispatch)
    worker._dispatch_capability_operations(SimpleNamespace(id=uuid4()))
    dispatch.assert_called_once_with(operation.id)
    worker.stopping.set()
    worker._dispatch_capability_operations(SimpleNamespace(id=uuid4()))
    dispatch.assert_called_once_with(operation.id)


@pytest.mark.parametrize("mixed", ["store", "runtime"])
def test_operation_graph_must_use_same_runtime_and_store(monkeypatch, mixed):
    app, worker, access = configured(monkeypatch)
    del app.state.workflow_runtime
    if mixed == "store":
        app.state.capability_operations.repository._dsn += "-foreign"
    else:
        app.state.capability_operations.runtime = Mock()
    with pytest.raises(ValueError, match="workflow_capability_operations_configuration"):
        install_workflow_runtime(app, worker.config, access)
