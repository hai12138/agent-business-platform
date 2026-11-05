from typing import Any
from uuid import uuid4
from xml.etree import ElementTree as ET

import pytest
from capability_fixtures import query_contract
from pydantic import ValidationError

from agent_platform_api.business.domain import Blueprint, Metadata, RuntimeDefinition
from agent_platform_api.business.plugin_qualification import PluginQualificationFact
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.runtime.compiler import compile_workflow
from agent_platform_api.runtime.graph import DeploymentNotReady


def capability_blueprint_payload() -> dict[str, Any]:
    requirement, capability, owner = uuid4(), uuid4(), uuid4()
    return {
        "schema_version": "3",
        "metadata": {"name": "Dynamic", "purpose": "Controlled capability"},
        "requirements": [
            {
                "id": str(requirement),
                "kind": "enterprise_capability",
                "description": "Read controlled fact",
                "source_node_id": "effect",
                "confirmed": True,
            }
        ],
        "bindings": [
            {
                "requirement_id": str(requirement),
                "reference": {"resource_id": str(capability), "version": "1"},
                "confirmed_by": str(owner),
                "confirmed_at": "2026-09-23T00:00:00Z",
            }
        ],
        "workflow": {
            "id": str(uuid4()),
            "revision": 1,
            "bpmn_xml": (
                '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" '
                'targetNamespace="urn:test">'
                '<process id="draft"><startEvent id="start"/><serviceTask id="effect"/>'
                '<endEvent id="end"/><sequenceFlow id="f1" sourceRef="start" targetRef="effect"/>'
                '<sequenceFlow id="f2" sourceRef="effect" targetRef="end"/></process></definitions>'
            ),
            "nodes": [
                {"id": "start", "name": "Start", "kind": "start"},
                {
                    "id": "effect",
                    "name": "Read",
                    "kind": "capability",
                    "capability_requirement_id": str(requirement),
                },
                {"id": "end", "name": "End", "kind": "end"},
            ],
        },
        "runtime_definition": {
            "capability_nodes": [
                {
                    "node_id": "effect",
                    "capability": {"capability_id": str(capability), "version": 1},
                    "contract": query_contract(uuid4()).model_dump(mode="json"),
                    "service_identity_id": str(uuid4()),
                    "input_mapping": None,
                    "result_mapping": None,
                }
            ]
        },
    }


def test_v3_capability_compiles_platform_wait_without_changing_legacy_snapshots() -> None:
    old = Blueprint(
        schema_version="2",
        metadata=Metadata(name="Legacy", purpose="Frozen v2"),
        runtime_definition=RuntimeDefinition(),
    )
    assert snapshot_hash({"blueprint": old.model_dump(mode="json")}) == (
        "a56ce40367b9586e04637955ed3887aa693d8e05b5a1088b8669530ee9eee301"
    )
    payload = capability_blueprint_payload()
    blueprint = Blueprint.model_validate(payload)
    assert Blueprint.model_validate_json(blueprint.model_dump_json()) == blueprint
    compiled = compile_workflow(blueprint, "platform_v3_fixture")
    root = ET.fromstring(compiled.xml)
    namespace = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
    assert root.find(f"{namespace}process/{namespace}receiveTask[@id='effect']") is not None
    assert root.find(f".//{namespace}serviceTask") is None
    assert root.find(f".//{namespace}userTask") is None
    payload["schema_version"] = "2"
    with pytest.raises(ValidationError):
        Blueprint.model_validate(payload)


def test_v3_unbound_or_wrong_version_cannot_compile_as_ready() -> None:
    payload = capability_blueprint_payload()
    payload["bindings"][0]["reference"]["version"] = "2"
    with pytest.raises(DeploymentNotReady):
        compile_workflow(Blueprint.model_validate(payload), "platform_v3_fixture")


def test_v5_keeps_capability_waits_and_still_requires_plugin_qualification() -> None:
    payload = capability_blueprint_payload()
    payload.update(schema_version="5", plugin_runtime={"bindings": []})
    blueprint = Blueprint.model_validate(payload)
    with pytest.raises(DeploymentNotReady, match="plugin_runtime_qualification_required"):
        compile_workflow(blueprint, "platform_v5_fixture")

    class Qualification:
        def facts(self, value: Blueprint) -> tuple[PluginQualificationFact, ...]:
            assert value == blueprint
            return (PluginQualificationFact("synthetic", True, "unit test"),)

    compiled = compile_workflow(blueprint, "platform_v5_fixture", Qualification())
    root = ET.fromstring(compiled.xml)
    assert root.find(".//{http://www.omg.org/spec/BPMN/20100524/MODEL}receiveTask") is not None
