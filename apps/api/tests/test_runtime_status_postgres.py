from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from runtime_aggregation_fixtures import aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import TaskEngine

from agent_platform_api.runtime.domain import RuntimeConflict
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.tasks import TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_event_reads_preserve_causality_when_timestamp_and_uuid_order_disagree(
    runtime_database: str,
) -> None:
    from agent_platform_api.persistence.runtime_events import PostgresRuntimeEvents
    from agent_platform_api.runtime.domain import RuntimeEvent

    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    cause = RuntimeEvent(
        id=UUID(int=100),
        aggregate_id=task.id,
        instance_id=task.instance_id,
        business_id=scenario.version.business_id,
        version_id=scenario.version.id,
        actor_id=scenario.humans[0],
        event_type="task.action_executed",
        revision=3,
        command_id=None,
        trace_id=uuid4(),
        occurred_at=datetime.now(UTC),
    )
    effect = cause.model_copy(
        update={
            "id": UUID(int=1),
            "event_type": "task.completed",
            "cause_event_id": cause.id,
        }
    )
    writer = PostgresRuntimeEvents(runtime_database)
    writer.append(cause, apply_mapping=False)
    writer.append(effect, apply_mapping=False)
    assert runtime.events(task.instance_id)[-2:] == (cause, effect)
    selected = tuple(e for e in runtime.outbox() if e.id in {cause.id, effect.id})
    assert selected == (cause, effect)


def test_completed_task_applies_pinned_mapping_and_atomic_evidence(runtime_database: str) -> None:
    final_id = uuid4()

    def configure(data: dict[str, Any], role: UUID) -> None:
        data["statuses"].append(
            {"id": str(final_id), "code": "accepted", "label": "Accepted", "terminal": True}
        )
        data["runtime_definition"]["status_mappings"] = [
            {
                "event": "task.completed",
                "from_id": data["statuses"][0]["id"],
                "to_id": str(final_id),
                "workflow_node_id": "review",
                "outcome": "accepted",
            }
        ]

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    assert runtime.instance(task.instance_id).business_status_id != final_id
    command = scenario.submit(task.id, scenario.humans[0])
    worker = TaskDispatcher(scenario.actions, TaskEngine())
    assert worker.dispatch(command.id).state == "succeeded"
    assert runtime.instance(task.instance_id).business_status_id == final_id
    events = runtime.events(task.instance_id)
    completed = next(e for e in events if e.event_type == "task.completed")
    changed = next(e for e in events if e.event_type == "business.status_changed")
    assert completed.node_id == "review" and completed.outcome == "accepted"
    assert changed.cause_event_id == completed.id and changed.to_status_id == final_id
    assert changed.from_status_id == scenario.version.blueprint.statuses[0].id
    assert set(e.id for e in events) <= set(e.id for e in runtime.outbox())
    assert worker.dispatch(command.id).state == "succeeded"
    assert runtime.events(task.instance_id) == events


def test_mapping_ambiguity_retains_completed_fact_without_inventing_business_result(
    runtime_database: str,
) -> None:
    def configure(data: dict[str, Any], role: UUID) -> None:
        final_id = str(uuid4())
        data["statuses"].append({"id": final_id, "code": "done", "label": "Done"})
        data["runtime_definition"]["status_mappings"] = [
            {
                "event": "task.completed",
                "from_id": data["statuses"][0]["id"],
                "to_id": final_id,
                "workflow_node_id": "review",
            }
        ] * 2

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    initial = runtime.instance(task.instance_id).business_status_id
    command = scenario.submit(task.id, scenario.humans[0])
    assert TaskDispatcher(scenario.actions, TaskEngine()).dispatch(command.id).state == "succeeded"
    assert scenario.actions.human.tasks.task(task.id).state == "completed"
    assert runtime.instance(task.instance_id).business_status_id == initial
    events = runtime.events(task.instance_id)
    completed = next(e for e in events if e.event_type == "task.completed")
    intervention = next(e for e in events if e.event_type == "intervention.required")
    assert intervention.cause_event_id == completed.id
    assert intervention.error_code == "ambiguous_status_mapping"
    assert not any(e.event_type == "business.status_changed" for e in events)
    assert {completed.id, intervention.id} <= {e.id for e in runtime.outbox()}


def test_instance_start_and_task_assignment_use_the_same_explicit_mapping_boundary(
    runtime_database: str,
) -> None:
    started, assigned = uuid4(), uuid4()

    def configure(data: dict[str, Any], role: UUID) -> None:
        initial = data["statuses"][0]["id"]
        data["statuses"].extend(
            [
                {"id": str(started), "code": "started", "label": "Started"},
                {"id": str(assigned), "code": "assigned", "label": "Assigned"},
            ]
        )
        data["runtime_definition"]["status_mappings"] = [
            {"event": "instance.started", "from_id": initial, "to_id": str(started)},
            {
                "event": "task.assigned",
                "from_id": str(started),
                "to_id": str(assigned),
                "workflow_node_id": "review",
            },
        ]

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    assert runtime.instance(task.instance_id).business_status_id == assigned
    transitions = [
        e for e in runtime.events(task.instance_id) if e.event_type == "business.status_changed"
    ]
    assert {e.to_status_id for e in transitions} == {started, assigned}
    assert len(transitions) == 2


def test_task_result_status_and_outbox_roll_back_together(runtime_database: str) -> None:
    final_id = uuid4()

    def configure(data: dict[str, Any], role: UUID) -> None:
        data["statuses"].append({"id": str(final_id), "code": "done", "label": "Done"})
        data["runtime_definition"]["status_mappings"] = [
            {
                "event": "task.completed",
                "from_id": data["statuses"][0]["id"],
                "to_id": str(final_id),
            }
        ]

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(scenario)
    receipt = scenario.submit(task.id, scenario.humans[0])
    commands = scenario.actions.commands
    dispatching = commands.advance(receipt, "dispatching")
    runtime = scenario.actions.human.runtime
    instance = runtime.instance(task.instance_id)
    reserved = scenario.actions.human.tasks.task(task.id)
    outbox = runtime.outbox()
    with pytest.raises(RuntimeError, match="synthetic transaction abort"):
        with commands.transaction():
            commands.advance(dispatching, "succeeded")
            assert runtime.instance(task.instance_id).business_status_id == final_id
            raise RuntimeError("synthetic transaction abort")
    assert runtime.receipt(receipt.id) == dispatching
    assert runtime.instance(task.instance_id) == instance
    assert scenario.actions.human.tasks.task(task.id) == reserved
    assert runtime.outbox() == outbox


def test_new_task_observation_cannot_overtake_an_unresolved_action(runtime_database: str) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    receipt = scenario.submit(task.id, scenario.humans[0])
    events = scenario.actions.human.runtime.events(task.instance_id)
    with pytest.raises(RuntimeConflict, match="instance_command_pending"):
        scenario.actions.human.observe(
            task.instance_id,
            TaskObservation(
                engine_task_id="following-task",
                process_instance_id="process",
                definition_id="definition",
                node_id="review",
            ),
            trace_id=uuid4(),
        )
    assert scenario.actions.human.tasks.find_engine_task("following-task") is None
    assert scenario.actions.human.runtime.events(task.instance_id) == events
    assert scenario.actions.human.runtime.receipt(receipt.id).state == "pending"


def test_action_executed_is_a_causal_fact_before_aggregate_completion(
    runtime_database: str,
) -> None:
    acted, final_id = uuid4(), uuid4()

    def configure(data: dict[str, Any], role: UUID) -> None:
        data["statuses"].extend(
            [
                {"id": str(acted), "code": "acted", "label": "Action applied"},
                {"id": str(final_id), "code": "done", "label": "Done", "terminal": True},
            ]
        )
        data["runtime_definition"]["status_mappings"] = [
            {
                "event": "task.action_executed",
                "from_id": data["statuses"][0]["id"],
                "to_id": str(acted),
                "outcome": "accepted",
            },
            {"event": "task.completed", "from_id": str(acted), "to_id": str(final_id)},
        ]

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    command = scenario.submit(task.id, scenario.humans[0])
    assert TaskDispatcher(scenario.actions, TaskEngine()).dispatch(command.id).state == "succeeded"
    assert runtime.instance(task.instance_id).business_status_id == final_id
    events = runtime.events(task.instance_id)
    action = next(e for e in events if e.event_type == "task.action_executed")
    completed = next(e for e in events if e.event_type == "task.completed")
    assert action.actor_id == scenario.humans[0] and action.command_id == command.id
    assert completed.cause_event_id == action.id
    assert {e.to_status_id for e in events if e.event_type == "business.status_changed"} == {
        acted,
        final_id,
    }
