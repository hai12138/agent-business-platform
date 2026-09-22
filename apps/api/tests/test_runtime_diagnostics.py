from uuid import uuid4

import pytest
from runtime_aggregation_fixtures import aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
from agent_platform_api.runtime.failures import classify_failure

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_observation_diagnostics_deduplicate_recover_and_retain_atomic_history(
    runtime_database: str,
) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    instance = runtime.instance(task.instance_id)
    diagnostics = PostgresRuntimeDiagnostics(runtime_database)
    assert diagnostics.current(instance.id) == ()
    assert diagnostics.record(instance.id, "workflow_observation", None, trace_id=uuid4()) is None
    failure = classify_failure("engine_timeout")
    first = diagnostics.record(instance.id, "workflow_observation", failure, trace_id=uuid4())
    assert first is not None and first.failure == failure and first.revision == 1
    assert diagnostics.current(instance.id) == (first,)
    repeated = diagnostics.record(instance.id, "workflow_observation", failure, trace_id=uuid4())
    assert repeated == first
    resolved = diagnostics.record(instance.id, "workflow_observation", None, trace_id=uuid4())
    assert resolved is not None and resolved.failure is None and resolved.revision == 2
    assert diagnostics.current(instance.id) == (resolved,)
    assert diagnostics.history(instance.id) == (first, resolved)
    assert runtime.instance(instance.id) == instance
    assert {first.event_id, resolved.event_id} <= {event.id for event in runtime.outbox()}
    recovery = next(event for event in runtime.events(instance.id) if event.id == resolved.event_id)
    assert recovery.cause_event_id == first.event_id


def test_monitor_retains_timer_intervention_across_transport_failure(runtime_database: str) -> None:
    from dataclasses import replace

    from test_runtime_observation import HistoryEngine, ObservationRecord, ObservationResult
    from test_runtime_task_effects import Error

    from agent_platform_api.persistence.runtime_observations import PostgresRuntimeObservations
    from agent_platform_api.runtime.monitor import RuntimeMonitor
    from agent_platform_api.runtime.observation import RuntimeObserver
    from agent_platform_api.runtime.task_observer import TaskObserver

    class ReadEngine(HistoryEngine):
        task_result = ObservationResult(error=Error())

        def tasks(self, instance_id: str, trace_id: str, *, offset: int = 0) -> ObservationResult:
            return self.task_result

    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    engine = ReadEngine()
    engine.history = ObservationResult(
        (ObservationRecord(business_key=str(task.instance_id), ended=False),)
    )
    engine.deadletters = ObservationResult((ObservationRecord(id="failed-timer"),), total=1)
    diagnostics = PostgresRuntimeDiagnostics(runtime_database)
    monitor = RuntimeMonitor(
        TaskObserver(scenario.actions.human, engine),
        RuntimeObserver(
            scenario.actions.human.runtime,
            scenario.actions.human.versions,
            PostgresRuntimeObservations(runtime_database),
            engine,
        ),
        diagnostics,
    )
    first = monitor.synchronize(task.instance_id)
    assert {item.failure.code for item in first if item.failure} == {
        "engine_task_observation_unavailable",
        "timer_execution_failed",
    }
    engine.task_result = ObservationResult()
    engine.history = replace(engine.history, error=Error())
    failed_read = monitor.synchronize(task.instance_id)
    assert {item.failure.code for item in failed_read if item.failure} == {
        "engine_timeout",
        "timer_execution_failed",
    }
    engine.history = replace(engine.history, error=None)
    engine.deadletters = ObservationResult()
    reread = monitor.synchronize(task.instance_id)
    assert {item.failure.code for item in reread if item.failure} == {"timer_execution_failed"}
    assert scenario.actions.human.runtime.instance(task.instance_id).workflow_state == "running"
    from test_runtime_task_effects import TaskEngine

    from agent_platform_api.runtime.task_dispatch import TaskDispatcher

    command = scenario.submit(task.id, scenario.humans[0])
    assert TaskDispatcher(scenario.actions, TaskEngine()).dispatch(command.id).state == "succeeded"
    engine.history = ObservationResult((ObservationRecord(business_key=str(task.instance_id)),))
    engine.task_result = ObservationResult(error=Error())
    monitor.synchronize(task.instance_id)
    assert scenario.actions.human.runtime.instance(task.instance_id).workflow_state == "running"
    engine.task_result = ObservationResult()
    assert all(item.failure is None for item in monitor.synchronize(task.instance_id))
    assert scenario.actions.human.runtime.instance(task.instance_id).workflow_state == "completed"


def test_missing_timer_failure_observation_is_not_proof_of_repair(runtime_database: str) -> None:
    from test_runtime_observation import HistoryEngine, ObservationRecord, ObservationResult
    from test_runtime_task_effects import TaskEngine

    from agent_platform_api.persistence.runtime_observations import PostgresRuntimeObservations
    from agent_platform_api.runtime.observation import RuntimeObserver
    from agent_platform_api.runtime.task_dispatch import TaskDispatcher

    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    diagnostics = PostgresRuntimeDiagnostics(runtime_database)
    issue = diagnostics.record(
        task.instance_id,
        "timer_execution",
        classify_failure("timer_execution_failed"),
        trace_id=uuid4(),
    )
    assert diagnostics.record(task.instance_id, "timer_execution", None, trace_id=uuid4()) == issue
    command = scenario.submit(task.id, scenario.humans[0])
    assert TaskDispatcher(scenario.actions, TaskEngine()).dispatch(command.id).state == "succeeded"
    engine = HistoryEngine()
    engine.history = ObservationResult((ObservationRecord(business_key=str(task.instance_id)),))
    observed = RuntimeObserver(
        scenario.actions.human.runtime,
        scenario.actions.human.versions,
        PostgresRuntimeObservations(runtime_database),
        engine,
    ).synchronize(task.instance_id)
    assert observed.applied and observed.error_code is None
    resolved = diagnostics.record(task.instance_id, "timer_execution", None, trace_id=uuid4())
    assert resolved is not None and resolved.failure is None and resolved.revision == 2
