from typing import Any
from uuid import uuid4

from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.runtime.status import resolve_business_status


def status_blueprint() -> dict[str, Any]:
    data = runtime_blueprint_payload()
    final = str(uuid4())
    data["statuses"].append(
        {"id": final, "code": "accepted", "label": "Accepted", "terminal": True}
    )
    data["runtime_definition"]["status_mappings"] = [
        {
            "event": "task.completed",
            "from_id": data["statuses"][0]["id"],
            "to_id": final,
            "workflow_node_id": "review",
            "outcome": "accepted",
        }
    ]
    return data


def test_only_explicit_matching_event_changes_business_status() -> None:
    blueprint = Blueprint.model_validate(status_blueprint())
    initial, final = (s.id for s in blueprint.statuses)
    for event, node, outcome in (
        ("instance.completed", None, None),
        ("timer.fired", "wait", None),
        ("task.completed", "another", "accepted"),
        ("task.completed", "review", "rejected"),
    ):
        result = resolve_business_status(blueprint, initial, event, node, outcome, {})
        assert result.status_id == initial and result.error_code is None
    result = resolve_business_status(blueprint, initial, "task.completed", "review", "accepted", {})
    assert result.status_id == final and result.error_code is None


def test_rule_unknown_or_multiple_matching_mappings_require_intervention() -> None:
    data = status_blueprint()
    rule_id = str(uuid4())
    field_id = data["fields"][0]["id"]
    data["rules"] = [
        {
            "id": rule_id,
            "name": "Explicit evidence",
            "group": "validation",
            "revision": 1,
            "match": "all",
            "decision": "accepted",
            "conditions": [{"field_id": field_id, "operator": "eq", "value": "verified"}],
        }
    ]
    data["runtime_definition"]["status_mappings"][0]["rule_id"] = rule_id
    blueprint = Blueprint.model_validate(data)
    initial, final = (s.id for s in blueprint.statuses)
    unknown = resolve_business_status(
        blueprint, initial, "task.completed", "review", "accepted", {}
    )
    assert unknown.status_id == initial and unknown.error_code == "status_rule_unresolved"
    denied = resolve_business_status(
        blueprint, initial, "task.completed", "review", "accepted", {field_id: "unverified"}
    )
    assert denied.status_id == initial and denied.error_code is None
    accepted = resolve_business_status(
        blueprint, initial, "task.completed", "review", "accepted", {field_id: "verified"}
    )
    assert accepted.status_id == final and accepted.error_code is None
    data["runtime_definition"]["status_mappings"] *= 2
    ambiguous = resolve_business_status(
        Blueprint.model_validate(data),
        initial,
        "task.completed",
        "review",
        "accepted",
        {field_id: "verified"},
    )
    assert ambiguous.status_id == initial and ambiguous.error_code == "ambiguous_status_mapping"


def test_terminal_business_status_is_not_reopened_by_an_observation() -> None:
    data = status_blueprint()
    initial_id, final_id = (s["id"] for s in data["statuses"])
    data["runtime_definition"]["status_mappings"] = [
        {
            "event": "instance.started",
            "from_id": final_id,
            "to_id": initial_id,
        }
    ]
    blueprint = Blueprint.model_validate(data)
    final = blueprint.statuses[-1].id
    result = resolve_business_status(blueprint, final, "instance.started", None, None, {})
    assert result.status_id == final and result.error_code == "terminal_business_status"
