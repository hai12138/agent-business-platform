from typing import Any

from test_runtime_blueprint_contract import runtime_blueprint_payload


def return_timer_blueprint() -> dict[str, Any]:
    data = runtime_blueprint_payload()
    data["workflow"][
        "bpmn_xml"
    ] = """<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">
    <process id="declared">
      <startEvent id="start"/>
      <userTask id="review"><incoming>entry</incoming><incoming>again</incoming>
        <outgoing>decision</outgoing></userTask>
      <exclusiveGateway id="route"/>
      <userTask id="supplement"/>
      <intermediateCatchEvent id="wait"><timerEventDefinition>
        <timeDuration>PT2S</timeDuration></timerEventDefinition></intermediateCatchEvent>
      <endEvent id="end"/>
      <sequenceFlow id="entry" sourceRef="start" targetRef="review"/>
      <sequenceFlow id="decision" sourceRef="review" targetRef="route"/>
      <sequenceFlow id="accept" sourceRef="route" targetRef="wait"/>
      <sequenceFlow id="return" sourceRef="route" targetRef="supplement"/>
      <sequenceFlow id="again" sourceRef="supplement" targetRef="review"/>
      <sequenceFlow id="finish" sourceRef="wait" targetRef="end"/>
    </process></definitions>"""
    data["workflow"]["nodes"].extend(
        [
            {"id": "route", "name": "Declared outcome", "kind": "gateway"},
            {"id": "supplement", "name": "Applicant supplement", "kind": "human_task"},
            {"id": "wait", "name": "Engine wait", "kind": "timer", "timer_duration_seconds": 2},
        ]
    )
    task = data["runtime_definition"]["human_tasks"][0]
    task["actions"] = [
        {"action": "approve", "actor": "assignee", "outcome": "accepted", "target_node_id": "wait"},
        {
            "action": "return",
            "actor": "assignee",
            "outcome": "supplement",
            "target_node_id": "supplement",
        },
    ]
    data["runtime_definition"]["human_tasks"].append(
        {
            "node_id": "supplement",
            "assignment": {"mode": "designated", "user_ids": [], "applicant": True},
            "actions": [{"action": "submit", "actor": "applicant", "outcome": "resubmitted"}],
            "forbid_self_approval": True,
            "editable_field_ids": task["editable_field_ids"],
        }
    )
    return data
