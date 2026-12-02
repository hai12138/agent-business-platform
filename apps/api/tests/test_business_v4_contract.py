from copy import deepcopy
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_capability_workflow_definition import capability_blueprint_payload

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.capability.workflow_plan import WorkflowCapabilityPlan
from agent_platform_api.runtime.compiler import compile_workflow


def declaration() -> dict[str, Any]:
    return {
        "id": "00000000-0000-0000-0000-000000000010",
        "version": "1",
        "name": "Read",
        "kind": "Query",
        "semantics": "Read",
        "side_effects": "None",
        "intent": "sync",
        "authorization": {"resource_id": "00000000-0000-0000-0000-000000000020", "version": "1"},
    }


@pytest.mark.parametrize(
    "version,expected",
    [
        ("1", "a834c140824a6dd3fd9cb64b4b86e9bd9d546dac304ab6280b8ef776be83d275"),
        ("2", "40433ca564e59ae02e13b98d77bb682bd8ce3243c3e9af61b9ddc884f16a0d50"),
        ("3", "be009ff7f29b2a20bfb24b8acbb5ef1ccf2f4fdaa2b9ffa3deff2b6b3c9e74b4"),
    ],
)
def test_legacy_capability_hash_from_6591e9b_is_unchanged(version: str, expected: str) -> None:
    # Golden values captured from 6591e9b's unmodified serializer, not the v4 implementation.
    payload = {
        "metadata": {"name": "Legacy", "purpose": "Compatibility"},
        "schema_version": version,
        "capabilities": [declaration()],
        **({"runtime_definition": {}} if version != "1" else {}),
    }
    restored = Blueprint.model_validate(payload)
    assert snapshot_hash(restored.model_dump(mode="json")) == expected
    assert Blueprint.model_validate_json(restored.model_dump_json()) == restored


def requirement_payload() -> dict[str, Any]:
    cap = declaration()
    role = cap.pop("authorization")
    cap["authorization_requirement"] = {
        "resource_type": "business_capability",
        "action": "query",
        "scope": "all",
        "any_of_roles": [role],
    }
    return {
        "schema_version": "4",
        "metadata": {"name": "New", "purpose": "Requirements"},
        "runtime_definition": {},
        "capabilities": [cap],
    }


@pytest.mark.parametrize(
    "problem",
    [
        "both",
        "neither",
        "legacy_version",
        "duplicate_roles",
        "unknown_action",
        "kind_mismatch",
        "unknown_scope",
        "unscoped_ids",
        "empty_explicit",
        "query_effect",
        "unknown_field",
        "duplicate_capability",
    ],
)
def test_v4_closed_contract_rejects_ambiguous_requirement(problem: str) -> None:
    data = requirement_payload()
    cap = data["capabilities"][0]
    requirement = cap["authorization_requirement"]
    if problem == "both":
        cap["authorization"] = declaration()["authorization"]
    elif problem == "neither":
        del cap["authorization_requirement"]
    elif problem == "legacy_version":
        data["schema_version"] = "3"
    elif problem == "duplicate_roles":
        requirement["any_of_roles"] *= 2
    elif problem == "unknown_action":
        requirement["action"] = "execute_anything"
    elif problem == "kind_mismatch":
        cap["kind"] = "Action"
    elif problem == "unknown_scope":
        requirement["scope"] = "admin"
    elif problem == "unscoped_ids":
        requirement["resource_ids"] = [str(uuid4())]
    elif problem == "empty_explicit":
        requirement["scope"] = "explicit_resources"
    elif problem == "query_effect":
        requirement["workflow_operation"] = "start"
    elif problem == "unknown_field":
        requirement["grant"] = True
    else:
        data["capabilities"].append(deepcopy(cap))
    with pytest.raises(ValidationError):
        Blueprint.model_validate(data)


def test_v4_preserves_existing_capability_workflow_compilation() -> None:
    payload = capability_blueprint_payload()
    payload["schema_version"] = "4"
    compiled = compile_workflow(Blueprint.model_validate(payload), "platform_v4_fixture")
    assert "receiveTask" in compiled.xml
    assert "serviceTask" not in compiled.xml
    declaration = WorkflowCapabilityPlan().declaration(Blueprint.model_validate(payload), "effect")
    assert declaration.node_id == "effect"


def test_v4_requirement_without_roles_or_subjects_is_default_rules() -> None:
    data = requirement_payload()
    data["capabilities"][0]["authorization_requirement"]["any_of_roles"] = []
    blueprint = Blueprint.model_validate(data)
    assert blueprint.capabilities[0].authorization_requirement.any_of_roles == ()  # type: ignore[union-attr]
