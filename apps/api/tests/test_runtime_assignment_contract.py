from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.business.domain import Blueprint


@pytest.mark.parametrize("mode", ["pool", "multi_person", "any_one", "rule_based"])
def test_version_explicitly_declares_each_approved_assignment(mode: str) -> None:
    data = runtime_blueprint_payload()
    assignment: dict[str, Any] = {"mode": mode, "user_ids": []}
    if mode == "pool":
        assignment["scope"] = {"role_ids": [str(uuid4())]}
    elif mode == "rule_based":
        rule_id = str(uuid4())
        data["rules"] = [
            {
                "id": rule_id,
                "name": "Pick",
                "group": "routing",
                "conditions": [{"field_id": data["fields"][0]["id"], "operator": "present"}],
                "decision": "reviewer",
            }
        ]
        assignment["selections"] = [{"rule_id": rule_id, "user_id": str(uuid4())}]
    else:
        assignment["user_ids"] = [str(uuid4()), str(uuid4())]
    data["runtime_definition"]["human_tasks"][0]["assignment"] = assignment
    restored = Blueprint.model_validate(data)
    assert restored.runtime_definition is not None
    assert restored.runtime_definition.human_tasks[0].assignment.mode == mode
    assert Blueprint.model_validate_json(restored.model_dump_json()) == restored


def test_previous_v2_task_serialization_remains_byte_compatible() -> None:
    data = runtime_blueprint_payload()
    task = Blueprint.model_validate(data).model_dump(mode="json")["runtime_definition"][
        "human_tasks"
    ][0]
    # The complete CP1 shape; new absent configuration must not appear in Frozen payloads.
    assert task == {
        **data["runtime_definition"]["human_tasks"][0],
        "actions": [
            {
                "action": "complete",
                "actor": "assignee",
                "outcome": "accepted",
                "target_node_id": None,
                "confirmation": True,
            }
        ],
    }


@pytest.mark.parametrize(
    "assignment",
    [
        {"mode": "pool", "user_ids": []},
        {"mode": "multi_person", "user_ids": []},
        {"mode": "rule_based", "user_ids": []},
        {"mode": "designated", "user_ids": [str(uuid4())], "scope": {"role_ids": [str(uuid4())]}},
    ],
)
def test_assignment_shape_cannot_implicitly_choose_participants(assignment: dict[str, Any]) -> None:
    data = runtime_blueprint_payload()
    data["runtime_definition"]["human_tasks"][0]["assignment"] = assignment
    with pytest.raises(ValidationError):
        Blueprint.model_validate(data)
