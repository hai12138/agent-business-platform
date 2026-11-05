"""Mixed v5 profiles require the explicit installed capability bridge, never a UI flag."""

from xml.etree import ElementTree as ET

import pytest
from test_capability_workflow_definition import capability_blueprint_payload
from test_notification_runtime_service import Scenario
from test_sla_runtime_service import Fixture as SlaFixture
from test_trigger_runtime_service import Fixture as TriggerFixture

from agent_platform_api.automation.qualification import LocalAutomationQualification
from agent_platform_api.automation.trigger_qualification import LocalTriggerQualification
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.plugin_runtime.qualification import (
    NotificationQualification,
    NotificationQualificationError,
)


def mixed(base: Blueprint) -> Blueprint:
    value = base.model_dump(mode="json")
    capability = capability_blueprint_payload()
    value["requirements"] += capability["requirements"]
    value["bindings"] += capability["bindings"]
    value["runtime_definition"]["capability_nodes"] = capability["runtime_definition"][
        "capability_nodes"
    ]
    value["workflow"]["nodes"].append(capability["workflow"]["nodes"][1])
    root = ET.fromstring(value["workflow"]["bpmn_xml"])
    namespace = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
    process = root.find(namespace + "process")
    assert process is not None
    start = process.find(namespace + "startEvent")
    assert start is not None
    flow = next(
        f
        for f in process.findall(namespace + "sequenceFlow")
        if f.get("sourceRef") == start.get("id")
    )
    target = flow.attrib["targetRef"]
    flow.set("targetRef", "effect")
    ET.SubElement(process, namespace + "serviceTask", id="effect")
    ET.SubElement(
        process, namespace + "sequenceFlow", id="effect_next", sourceRef="effect", targetRef=target
    )
    value["workflow"]["bpmn_xml"] = ET.tostring(root, encoding="unicode")
    return Blueprint.model_validate(value)


@pytest.mark.parametrize(
    "factory,qualifier",
    [
        (Scenario, NotificationQualification),
        (SlaFixture, LocalAutomationQualification),
        (TriggerFixture, LocalTriggerQualification),
    ],
)
def test_existing_profile_still_rejects_mixed_execution_until_bridge_is_composed(
    factory, qualifier
):
    blueprint = mixed(factory().blueprint)
    with pytest.raises(NotificationQualificationError):
        qualifier.structural(blueprint)
    qualifier.structural(blueprint, capabilities=True)
    assert blueprint.runtime_definition.capability_nodes
    assert blueprint.plugin_runtime.bindings


@pytest.mark.parametrize(
    "factory,qualifier",
    [
        (Scenario, NotificationQualification),
        (SlaFixture, LocalAutomationQualification),
        (TriggerFixture, LocalTriggerQualification),
    ],
)
def test_bridge_composition_does_not_admit_legacy_notifications(factory, qualifier):
    blueprint = mixed(factory().blueprint)
    data = blueprint.model_dump(mode="json")
    ref = data["plugin_runtime"]["bindings"][0]["manifest"]
    data["configuration"]["notifications"] = [
        {"event_name": "task.completed", "channel": ref, "message": "legacy"}
    ]
    with pytest.raises(NotificationQualificationError):
        qualifier.structural(Blueprint.model_validate(data), capabilities=True)
