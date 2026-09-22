from typing import Any
from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from pydantic import ValidationError

from agent_platform_api.business.domain import Blueprint, Metadata
from agent_platform_api.business.version import snapshot_hash


def test_v1_serialized_definition_retains_pre_s3_hash_and_rejects_runtime_fields() -> None:
    # Captured from the unchanged v1 public serializer at 67ecf63, before adding v2.
    legacy = Blueprint(metadata=Metadata(name="Legacy", purpose="Frozen v1"))
    assert snapshot_hash({"blueprint": legacy.model_dump(mode="json")}) == (
        "982496c59596ad9543e69af29628214c94252b3faecf8ab5930c77c590e41cdf"
    )
    with pytest.raises(ValidationError):
        Blueprint.model_validate({**legacy.model_dump(), "runtime_definition": {}})


def runtime_blueprint_payload() -> dict[str, Any]:
    data = structurally_ready_blueprint().model_dump(mode="json")
    data["schema_version"] = "2"
    data["workflow"]["bpmn_xml"] = (
        data["workflow"]["bpmn_xml"]
        .replace('<endEvent id="end"/>', '<userTask id="review"/><endEvent id="end"/>')
        .replace('targetRef="end"', 'targetRef="review"')
        .replace(
            "</process>", '<sequenceFlow id="f2" sourceRef="review" targetRef="end"/></process>'
        )
    )
    data["workflow"]["nodes"].append({"id": "review", "name": "Review", "kind": "human_task"})
    data["runtime_definition"] = {
        "human_tasks": [
            {
                "node_id": "review",
                "assignment": {"mode": "designated", "user_ids": [str(uuid4())]},
                "actions": [{"action": "complete", "actor": "assignee", "outcome": "accepted"}],
                "forbid_self_approval": True,
                "editable_field_ids": [data["fields"][0]["id"]],
            }
        ],
        "status_mappings": [],
    }
    return data


def test_v2_human_node_config_is_typed_and_round_trips_without_changing_v1() -> None:
    data = runtime_blueprint_payload()
    restored = Blueprint.model_validate(data)
    assert restored.schema_version == "2"
    assert Blueprint.model_validate_json(restored.model_dump_json()) == restored
    assert restored.runtime_definition is not None
    assert restored.runtime_definition.human_tasks[0].actions[0].action == "complete"


@pytest.mark.parametrize(
    "problem",
    [
        "unknown_node",
        "duplicate_node",
        "missing_node",
        "unknown_field",
        "unknown_target",
        "duplicate_action",
        "duplicate_user",
        "multiple_designated",
        "missing_outcome",
        "unconfirmed_action",
    ],
)
def test_v2_rejects_ambiguous_or_dangling_task_configuration(problem: str) -> None:
    data = runtime_blueprint_payload()
    nodes = data["runtime_definition"]["human_tasks"]
    node = nodes[0]
    if problem == "unknown_node":
        node["node_id"] = "missing"
    elif problem == "duplicate_node":
        nodes.append(node.copy())
    elif problem == "missing_node":
        nodes.clear()
    elif problem == "unknown_field":
        node["editable_field_ids"] = [str(uuid4())]
    elif problem == "unknown_target":
        node["actions"][0]["target_node_id"] = "missing"
    elif problem == "duplicate_action":
        node["actions"].append(node["actions"][0].copy())
    elif problem == "duplicate_user":
        node["assignment"]["user_ids"] *= 2
    elif problem == "multiple_designated":
        node["assignment"]["user_ids"].append(str(uuid4()))
    elif problem == "unconfirmed_action":
        node["actions"][0]["confirmation"] = False
    else:
        node["actions"][0]["outcome"] = None
    with pytest.raises(ValidationError):
        Blueprint.model_validate(data)


def test_runtime_status_mapping_requires_explicit_event_and_valid_references() -> None:
    data = runtime_blueprint_payload()
    initial = data["statuses"][0]["id"]
    terminal = str(uuid4())
    data["statuses"].append({"id": terminal, "code": "done", "label": "Done", "terminal": True})
    mapping = {
        "event": "task.completed",
        "from_id": initial,
        "to_id": terminal,
        "workflow_node_id": "review",
        "outcome": "accepted",
    }
    data["runtime_definition"]["status_mappings"] = [mapping]
    assert Blueprint.model_validate(data).runtime_definition is not None
    for key, value in (
        ("to_id", str(uuid4())),
        ("workflow_node_id", "missing"),
        ("rule_id", str(uuid4())),
        ("event", "arbitrary_execution"),
    ):
        data["runtime_definition"]["status_mappings"] = [{**mapping, key: value}]
        with pytest.raises(ValidationError):
            Blueprint.model_validate(data)
