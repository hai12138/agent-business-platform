from xml.etree import ElementTree

import pytest
from pydantic import ValidationError
from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.runtime.compiler import DeploymentNotReady, compile_workflow


def test_explicit_single_task_compiles_without_mutating_frozen_definition() -> None:
    blueprint = Blueprint.model_validate(runtime_blueprint_payload())
    before = blueprint.model_dump_json()
    result = compile_workflow(blueprint, "version_001")
    root = ElementTree.fromstring(result.xml)
    ns = {"b": "http://www.omg.org/spec/BPMN/20100524/MODEL"}
    process = root.find("b:process", ns)
    assert process is not None and process.get("id") == "version_001"
    assert process.find("b:userTask", ns).get("id") == "review"  # type: ignore[union-attr]
    assert blueprint.model_dump_json() == before


@pytest.mark.parametrize("mutation", ["listener", "expression", "service", "unknown", "legacy"])
def test_deployment_rejects_unowned_execution_instead_of_forwarding_xml(mutation: str) -> None:
    data = runtime_blueprint_payload()
    xml = data["workflow"]["bpmn_xml"]
    if mutation == "listener":
        xml = xml.replace(
            '<userTask id="review"/>', '<userTask id="review"><extensionElements/></userTask>'
        )
    elif mutation == "expression":
        xml = xml.replace('<userTask id="review"/>', '<userTask id="review" name="${unsafe()}"/>')
    elif mutation == "service":
        xml = xml.replace("userTask", "serviceTask")
        data["workflow"]["nodes"][-1]["kind"] = "capability"
        data["runtime_definition"]["human_tasks"] = []
    elif mutation == "unknown":
        xml = xml.replace("</process>", '<callActivity id="hidden"/></process>')
    else:
        data["schema_version"] = "1"
        del data["runtime_definition"]
    data["workflow"]["bpmn_xml"] = xml
    with pytest.raises(DeploymentNotReady):
        compile_workflow(Blueprint.model_validate(data), "version_001")


@pytest.mark.parametrize("action", ["transfer", "delegate", "add_participant", "return"])
def test_incomplete_historical_action_is_readable_but_not_deployable(action: str) -> None:
    data = runtime_blueprint_payload()
    data["runtime_definition"]["human_tasks"][0]["actions"].append(
        {
            "action": action,
            "actor": "assignee",
            **({"outcome": "supplement"} if action == "return" else {}),
        }
    )
    if action != "return":
        # e9d5133: a parameterized action without a target scope is rejected when validated.
        with pytest.raises(ValidationError, match="target scope required"):
            Blueprint.model_validate(data)
        return
    version = Blueprint.model_validate(data)
    with pytest.raises(DeploymentNotReady):
        compile_workflow(version, "explicit_version")
