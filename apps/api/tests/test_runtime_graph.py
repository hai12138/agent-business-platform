from xml.etree import ElementTree as ET

import pytest
from pydantic import ValidationError
from runtime_graph_fixtures import return_timer_blueprint
from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.runtime.compiler import DeploymentNotReady, compile_workflow

NS = {"b": "http://www.omg.org/spec/BPMN/20100524/MODEL"}


def test_return_cycle_and_real_timer_compile_owned_graph_without_mutating_version() -> None:
    blueprint = Blueprint.model_validate(return_timer_blueprint())
    original = blueprint.model_dump_json()
    result = compile_workflow(blueprint, "owned_graph")
    root = ET.fromstring(result.xml)
    duration = root.find(".//b:timeDuration", NS)
    assert duration is not None and duration.text == "PT2S"
    conditions = root.findall(".//b:conditionExpression", NS)
    assert len(conditions) == 2
    assert all("platform_route" in (c.text or "") for c in conditions)
    assert all(
        c.get("{http://www.w3.org/2001/XMLSchema-instance}type") == "bpmn:tFormalExpression"
        for c in conditions
    )
    assert 'xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"' in result.xml
    assert blueprint.model_dump_json() == original


@pytest.mark.parametrize(
    "problem",
    [
        "timer_mismatch",
        "timer_missing",
        "timer_zero",
        "incoming",
        "hidden_timer",
        "gateway_ambiguous",
        "target_missing",
        "return_to_end",
        "mixed_applicant",
        "legacy_timer",
    ],
)
def test_graph_rejects_ambiguous_or_unowned_runtime_declarations(problem: str) -> None:
    data = return_timer_blueprint()
    workflow = data["workflow"]
    actions = data["runtime_definition"]["human_tasks"][0]["actions"]
    if problem == "timer_mismatch":
        workflow["bpmn_xml"] = workflow["bpmn_xml"].replace("PT2S", "PT3S")
    elif problem == "timer_missing":
        del workflow["nodes"][-1]["timer_duration_seconds"]
    elif problem == "timer_zero":
        workflow["nodes"][-1]["timer_duration_seconds"] = 0
    elif problem == "incoming":
        workflow["bpmn_xml"] = workflow["bpmn_xml"].replace("<incoming>entry", "<incoming>finish")
    elif problem == "hidden_timer":
        workflow["bpmn_xml"] = workflow["bpmn_xml"].replace("PT2S", "${unsafe()}")
    elif problem == "gateway_ambiguous":
        actions[1]["outcome"] = "accepted"
    elif problem == "target_missing":
        actions[0]["target_node_id"] = None
    elif problem == "return_to_end":
        actions[1]["target_node_id"] = "end"
        workflow["bpmn_xml"] = workflow["bpmn_xml"].replace(
            'targetRef="supplement"', 'targetRef="end"'
        )
    elif problem == "mixed_applicant":
        assignment = data["runtime_definition"]["human_tasks"][1]["assignment"]
        assignment["user_ids"] = data["runtime_definition"]["human_tasks"][0]["assignment"][
            "user_ids"
        ]
    else:
        data["schema_version"] = "1"
        del data["runtime_definition"]
    with pytest.raises((ValidationError, DeploymentNotReady)):
        compile_workflow(Blueprint.model_validate(data), "owned_graph")


def test_absent_optional_graph_fields_preserve_old_v2_shape() -> None:
    blueprint = Blueprint.model_validate(runtime_blueprint_payload())
    serialized = blueprint.model_dump(mode="json")
    assert all("timer_duration_seconds" not in n for n in serialized["workflow"]["nodes"])
    assert "applicant" not in serialized["runtime_definition"]["human_tasks"][0]["assignment"]
