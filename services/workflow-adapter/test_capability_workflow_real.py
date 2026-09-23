"""Explicit owned TEST engine acceptance through the public Workflow Port."""

import os
from uuid import uuid4

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.runtime.compiler import compile_workflow
from test_capability_workflow_definition import capability_blueprint_payload
from workflow_adapter import WorkflowEngineAdapter


def engine() -> WorkflowEngineAdapter:
    return WorkflowEngineAdapter(
        os.environ["S3_FLOWABLE_URL"],
        os.environ["S3_FLOWABLE_USER"],
        os.environ["S3_FLOWABLE_PASSWORD"],
    )


def test_real_v3_wait_and_atomic_resume_marker_survive_process_completion() -> None:
    adapter = engine()
    trace = str(uuid4())
    xml = compile_workflow(
        Blueprint.model_validate(capability_blueprint_payload()), "s4_" + uuid4().hex
    ).xml
    deployed = adapter.deploy(xml, trace)
    assert deployed.error is None and len(deployed.records) == 1
    definitions = adapter.definitions(deployed.records[0].id, trace)
    assert definitions.error is None and len(definitions.records) == 1
    definition = definitions.records[0].id
    started = adapter.start(definition, "s4:" + uuid4().hex, trace)
    assert started.error is None and len(started.records) == 1
    instance = started.records[0].id
    waits = adapter.waiting_activities(instance, trace)
    assert waits.error is None and waits.total == 1
    wait = waits.records[0]
    assert wait.node_id == "effect" and wait.instance_id == instance
    assert wait.definition_id == definition and wait.ended is False
    assert wait.execution_id is not None
    execution = adapter.execution(wait.execution_id, trace)
    assert execution.error is None and len(execution.records) == 1
    assert execution.records[0].instance_id == instance
    assert execution.records[0].node_id == "effect"
    marker, command = "platform_capability_" + uuid4().hex, str(uuid4())
    assert adapter.resume_execution(wait.execution_id, marker, command, trace).error is None
    history = adapter.finished_activities(instance, trace)
    assert history.error is None
    assert any(record.id == wait.id and record.ended for record in history.records)
    proof = adapter.completion_marker(instance, marker, trace)
    assert proof.error is None and len(proof.records) == 1
    assert proof.records[0].command_id == command
    completed = adapter.instance(instance, trace, history=True)
    assert completed.error is None and completed.records[0].ended
    assert adapter.waiting_activities(instance, trace).records == ()


def test_real_loop_uses_distinct_activity_occurrences_not_reused_execution_identity() -> None:
    adapter, trace = engine(), str(uuid4())
    key = "s4_loop_" + uuid4().hex
    # Engine-boundary fixture, not an alternate product Blueprint/expression authoring API.
    xml = (
        '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" targetNamespace="urn:s4:test">'
        f'<process id="{key}" isExecutable="true"><startEvent id="start"/>'
        '<receiveTask id="effect"/><userTask id="review"/><exclusiveGateway id="route" '
        'default="done"/><endEvent id="end"/>'
        '<sequenceFlow id="a" sourceRef="start" targetRef="effect"/>'
        '<sequenceFlow id="b" sourceRef="effect" targetRef="review"/>'
        '<sequenceFlow id="c" sourceRef="review" targetRef="route"/>'
        '<sequenceFlow id="again" sourceRef="route" targetRef="effect">'
        '<conditionExpression xsi:type="tFormalExpression">'
        "${platform_outcome == 'repeat'}</conditionExpression></sequenceFlow>"
        '<sequenceFlow id="done" sourceRef="route" targetRef="end"/>'
        "</process></definitions>"
    )
    deployed = adapter.deploy(xml, trace)
    assert deployed.error is None
    definitions = adapter.definitions(deployed.records[0].id, trace)
    assert definitions.error is None
    started = adapter.start(definitions.records[0].id, "s4:" + uuid4().hex, trace)
    assert started.error is None
    instance = started.records[0].id
    occurrences: list[str] = []
    for outcome in ("repeat", "finish"):
        waiting = adapter.waiting_activities(instance, trace)
        assert waiting.error is None and waiting.total == 1
        wait = waiting.records[0]
        assert wait.node_id == "effect" and wait.id not in occurrences
        occurrences.append(wait.id)
        assert wait.execution_id is not None
        marker, command = "platform_capability_" + uuid4().hex, str(uuid4())
        assert adapter.resume_execution(wait.execution_id, marker, command, trace).error is None
        proof = adapter.completion_marker(instance, marker, trace)
        assert proof.error is None and proof.records[0].command_id == command
        tasks = adapter.tasks(instance, trace)
        assert tasks.error is None and len(tasks.records) == 1
        assert (
            adapter.complete_task(
                tasks.records[0].id,
                outcome,
                "platform_task_" + uuid4().hex,
                str(uuid4()),
                trace,
            ).error
            is None
        )
    finished = adapter.finished_activities(instance, trace)
    assert finished.error is None
    assert {record.id for record in finished.records if record.node_id == "effect"} == set(
        occurrences
    )
    assert adapter.instance(instance, trace, history=True).records[0].ended
