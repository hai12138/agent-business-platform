from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID, uuid4

import pytest
from runtime_aggregation_fixtures import aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import Error, TaskEngine

from agent_platform_api.persistence.runtime_observations import PostgresRuntimeObservations
from agent_platform_api.runtime.observation import RuntimeObserver
from agent_platform_api.runtime.task_dispatch import TaskDispatcher

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class ObservationRecord:
    id: str = "process"
    definition_id: str = "definition"
    instance_id: str = "process"
    node_id: str | None = None
    activity_type: str | None = None
    ended: bool = True
    ended_at: str | None = "2026-09-23T01:00:00Z"
    business_key: str | None = None
    delete_reason: str | None = None
    task_id: str | None = None


@dataclass(frozen=True)
class ObservationResult:
    records: tuple[ObservationRecord, ...] = ()
    error: Error | None = None
    total: int = 0


class HistoryEngine:
    history = ObservationResult()
    activities = ObservationResult()
    deadletters = ObservationResult()

    def deadletter_timers(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> ObservationResult:
        return self.deadletters

    def instance(
        self, instance_id: str, trace_id: str, *, history: bool = False
    ) -> ObservationResult:
        assert history
        return self.history

    def finished_activities(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> ObservationResult:
        return self.activities


@pytest.mark.parametrize(
    "problem",
    [
        "unavailable",
        "wrong_instance",
        "wrong_definition",
        "wrong_business_key",
        "foreign_cancellation",
        "ambiguous_history",
        "unknown_activity",
        "unknown_flow",
        "unfinished_activity",
        "duplicate_occurrence",
        "incomplete_page",
        "foreign_timer",
        "wrong_timer_definition",
        "unavailable_timer_read",
    ],
)
def test_untrusted_or_incomplete_history_has_no_runtime_effect(
    runtime_database: str, problem: str
) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    instance = runtime.instance(task.instance_id)
    original = runtime.events(instance.id)
    engine = HistoryEngine()
    record = ObservationRecord(business_key=str(instance.id))
    activity = ObservationRecord(id="activity", node_id="review", activity_type="userTask")
    if problem == "wrong_instance":
        record = replace(record, id="foreign")
    elif problem == "wrong_definition":
        record = replace(record, definition_id="foreign")
    elif problem == "wrong_business_key":
        record = replace(record, business_key=str(uuid4()))
    elif problem == "foreign_cancellation":
        record = replace(record, delete_reason="unowned operation")
    engine.history = ObservationResult((record,))
    if problem == "unavailable":
        engine.history = ObservationResult(error=Error())
    elif problem == "ambiguous_history":
        engine.history = ObservationResult((record, record))
    elif problem in ("unknown_activity", "unknown_flow"):
        engine.activities = ObservationResult(
            (
                replace(
                    activity,
                    node_id="undeclared",
                    activity_type="sequenceFlow" if problem == "unknown_flow" else "userTask",
                ),
            ),
            total=1,
        )
    elif problem == "unfinished_activity":
        engine.activities = ObservationResult((replace(activity, ended=False),), total=1)
    elif problem == "duplicate_occurrence":
        engine.activities = ObservationResult((activity, activity), total=2)
    elif problem == "incomplete_page":
        engine.activities = ObservationResult(total=1)
    elif problem == "foreign_timer":
        engine.deadletters = ObservationResult((replace(activity, instance_id="foreign"),), total=1)
    elif problem == "wrong_timer_definition":
        engine.deadletters = ObservationResult(
            (replace(activity, definition_id="foreign"),), total=1
        )
    elif problem == "unavailable_timer_read":
        engine.deadletters = ObservationResult(error=Error())
    result = RuntimeObserver(
        runtime,
        scenario.actions.human.versions,
        PostgresRuntimeObservations(runtime_database),
        engine,
    ).synchronize(instance.id)
    assert result.error_code is not None and not result.applied
    assert runtime.instance(instance.id) == instance
    assert runtime.events(instance.id) == original


@pytest.mark.parametrize("problem", ["unowned_human", "excess_page"])
def test_unaccounted_history_cannot_complete_an_instance(
    runtime_database: str, problem: str
) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    command = scenario.submit(task.id, scenario.humans[0])
    assert TaskDispatcher(scenario.actions, TaskEngine()).dispatch(command.id).state == "succeeded"
    runtime = scenario.actions.human.runtime
    instance = runtime.instance(task.instance_id)
    original = runtime.events(instance.id)
    engine = HistoryEngine()
    engine.history = ObservationResult((ObservationRecord(business_key=str(instance.id)),))
    activity = ObservationRecord(
        id="unaccounted", node_id="review", activity_type="userTask", task_id="unknown-task"
    )
    if problem == "excess_page":
        activity = replace(activity, node_id="f2", activity_type="sequenceFlow", task_id=None)
    engine.activities = ObservationResult((activity,), total=0 if problem == "excess_page" else 1)
    result = RuntimeObserver(
        runtime,
        scenario.actions.human.versions,
        PostgresRuntimeObservations(runtime_database),
        engine,
    ).synchronize(instance.id)
    assert result.error_code is not None and not result.applied
    assert runtime.instance(instance.id) == instance and runtime.events(instance.id) == original


def test_only_verified_history_completes_instance_once_without_business_inference(
    runtime_database: str,
) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    engine = HistoryEngine()
    observer = RuntimeObserver(
        runtime,
        scenario.actions.human.versions,
        PostgresRuntimeObservations(runtime_database),
        engine,
    )
    original = runtime.instance(task.instance_id)
    observer.synchronize(original.id)
    assert runtime.instance(original.id) == original  # Absence is not completion.
    engine.history = ObservationResult((ObservationRecord(business_key=str(original.id)),))
    engine.activities = ObservationResult(
        (
            ObservationRecord(id="flow-occurrence", node_id="f2", activity_type="sequenceFlow"),
            ObservationRecord(
                id="human-occurrence",
                node_id="review",
                activity_type="userTask",
                task_id=task.engine_task_id,
            ),
        ),
        total=2,
    )
    observer.synchronize(original.id)
    assert runtime.instance(original.id) == original  # An open platform task needs reconciliation.
    command = scenario.submit(task.id, scenario.humans[0])
    assert TaskDispatcher(scenario.actions, TaskEngine()).dispatch(command.id).state == "succeeded"
    observer.synchronize(original.id)
    completed = runtime.instance(original.id)
    assert completed.workflow_state == "completed"
    assert completed.business_status_id == original.business_status_id
    events = runtime.events(original.id)
    assert len([e for e in events if e.event_type == "instance.completed"]) == 1
    observer.synchronize(original.id)
    assert runtime.instance(original.id) == completed and runtime.events(original.id) == events
    assert {e.id for e in events} <= {e.id for e in runtime.outbox()}


def test_timer_occurrence_is_mapped_once_before_verified_process_completion(
    runtime_database: str,
) -> None:
    elapsed_id, final_id = uuid4(), uuid4()

    def configure(data: dict[str, Any], role: UUID) -> None:
        data["workflow"]["nodes"].append(
            {"id": "wait", "name": "Wait", "kind": "timer", "timer_duration_seconds": 2}
        )
        data["workflow"]["bpmn_xml"] = (
            data["workflow"]["bpmn_xml"]
            .replace('targetRef="end"', 'targetRef="wait"')
            .replace(
                "</process>",
                '<intermediateCatchEvent id="wait"><timerEventDefinition>'
                "<timeDuration>PT2S</timeDuration></timerEventDefinition></intermediateCatchEvent>"
                '<sequenceFlow id="finish" sourceRef="wait" targetRef="end"/></process>',
            )
        )
        data["statuses"].extend(
            [
                {"id": str(elapsed_id), "code": "elapsed", "label": "Elapsed"},
                {"id": str(final_id), "code": "finished", "label": "Finished", "terminal": True},
            ]
        )
        data["runtime_definition"]["status_mappings"] = [
            {
                "event": "timer.fired",
                "from_id": data["statuses"][0]["id"],
                "to_id": str(elapsed_id),
                "workflow_node_id": "wait",
            },
            {"event": "instance.completed", "from_id": str(elapsed_id), "to_id": str(final_id)},
        ]

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    command = scenario.submit(task.id, scenario.humans[0])
    assert TaskDispatcher(scenario.actions, TaskEngine()).dispatch(command.id).state == "succeeded"
    engine = HistoryEngine()
    engine.activities = ObservationResult(
        (
            ObservationRecord(
                id="timer-occurrence", node_id="wait", activity_type="intermediateTimer"
            ),
        ),
        total=1,
    )
    engine.history = ObservationResult(
        (ObservationRecord(business_key=str(task.instance_id), ended=False),)
    )
    observer = RuntimeObserver(
        runtime,
        scenario.actions.human.versions,
        PostgresRuntimeObservations(runtime_database),
        engine,
    )
    observer.synchronize(task.instance_id)
    elapsed = runtime.instance(task.instance_id)
    assert elapsed.business_status_id == elapsed_id and elapsed.workflow_state == "running"
    observer.synchronize(task.instance_id)
    assert runtime.instance(task.instance_id) == elapsed
    engine.history = replace(
        engine.history, records=(replace(engine.history.records[0], ended=True),)
    )
    observer.synchronize(task.instance_id)
    completed = runtime.instance(task.instance_id)
    assert completed.business_status_id == final_id and completed.workflow_state == "completed"
    events = runtime.events(task.instance_id)
    timers = [e for e in events if e.event_type == "timer.fired"]
    assert len(timers) == 1 and timers[0].engine_occurrence_id == "timer-occurrence"
    assert timers[0].node_id == "wait" and timers[0].version_id == scenario.version.id


def test_verified_timer_failure_is_intervention_not_business_failure(runtime_database: str) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    instance = runtime.instance(task.instance_id)
    engine = HistoryEngine()
    engine.history = ObservationResult(
        (ObservationRecord(business_key=str(instance.id), ended=False),)
    )
    engine.deadletters = ObservationResult((ObservationRecord(id="failed-timer"),), total=1)
    result = RuntimeObserver(
        runtime,
        scenario.actions.human.versions,
        PostgresRuntimeObservations(runtime_database),
        engine,
    ).synchronize(instance.id)
    assert result.error_code == "timer_execution_failed" and not result.applied
    assert runtime.instance(instance.id) == instance
