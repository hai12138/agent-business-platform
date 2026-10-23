import json
from datetime import UTC, datetime
from typing import Any, get_args
from uuid import UUID

import pytest
from pydantic import ValidationError

from agent_platform_api.authorization.domain import DataScope
from agent_platform_api.business.domain import ResourceReference, TaskActionName
from agent_platform_api.business.policy_definition import (
    PolicyDefinition,
    PolicyHead,
    PolicyReference,
    PolicyVersion,
)

ROLE = {"resource_id": str(UUID(int=1)), "version": "role-revision-1"}
OPERATIONS = (
    "start", "complete", "submit", "approve", "reject", "return", "claim", "release",
    "transfer", "delegate", "add_participant", "withdraw", "cancel",
)
SCOPES = (
    "all", "organization", "organization_unit", "organization_subtree", "self_owned",
    "explicit_resources",
)


def definition(**changes: Any) -> dict[str, Any]:
    return dict(name="  采购约束（虚构）  ", resource_type="business_capability", action="query",
                any_of_roles=[dict(ROLE)], scope="all", resource_ids=[]) | changes


def test_query_roundtrip_and_nested_immutability() -> None:
    source = definition()
    policy = PolicyDefinition.model_validate_json(json.dumps(source))
    assert policy.name == "采购约束（虚构）"
    assert "workflow_operation" not in policy.model_dump(mode="json")
    assert PolicyDefinition.model_validate_json(policy.model_dump_json()) == policy
    assert policy.any_of_roles == (ResourceReference.model_validate(ROLE),)
    source["any_of_roles"][0]["version"] = "changed"
    assert policy.any_of_roles[0].version == "role-revision-1"
    for obj, field, value in [
        (policy, "name", "changed"), (policy.any_of_roles[0], "version", "2")
    ]:
        with pytest.raises(ValidationError, match="frozen_instance"):
            setattr(obj, field, value)


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("scope", SCOPES)
def test_approved_operation_scope_matrix(operation: str, scope: str) -> None:
    assert set(get_args(TaskActionName)) == set(OPERATIONS) - {"start"}
    assert {s.value for s in DataScope} == set(SCOPES)
    data = definition(action="action", workflow_operation=operation, scope=scope,
                      resource_ids=[str(UUID(int=2))] if scope == "explicit_resources" else [])
    policy = PolicyDefinition.model_validate_json(json.dumps(data))
    assert policy.workflow_operation == operation
    assert policy.scope.value == scope
    assert PolicyDefinition.model_validate_json(policy.model_dump_json()) == policy


@pytest.mark.parametrize("changes", [
    {"name": " "}, {"name": "x" * 161}, {"name": 1}, {"resource_type": "role"},
    {"action": "allow"}, {"action": "action"}, {"scope": "admin"},
    {"workflow_operation": None}, {"workflow_operation": "start"},
    {"action": "action", "workflow_operation": "execute_anything"},
    {"any_of_roles": []}, {"any_of_roles": [ROLE, dict(ROLE, version="2")]},
    {"any_of_roles": [dict(ROLE, resource_id=str(UUID(int=i))) for i in range(101)]},
    {"any_of_roles": [dict(ROLE, actor_id=str(UUID(int=2)))]},
    {"any_of_roles": [dict(ROLE, resource_id="role-name")]},
    {"any_of_roles": [dict(ROLE, version=" ")]},
    {"scope": "explicit_resources"}, {"resource_ids": [str(UUID(int=2))]},
    {"scope": "explicit_resources", "resource_ids": [str(UUID(int=2))] * 2},
    {"scope": "explicit_resources", "resource_ids": [str(UUID(int=i)) for i in range(201)]},
    {"scope": "explicit_resources", "resource_ids": ["resource-name"]},
    {"allow": True}, {"expression": "true"}, {"sql": "SELECT 1"}, {"actor_id": str(UUID(int=2))},
])
def test_closed_definition_rejects_invalid_constraints(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        PolicyDefinition.model_validate_json(json.dumps(definition(**changes)))


@pytest.mark.parametrize(
    "field", ["name", "resource_type", "action", "any_of_roles", "scope", "resource_ids"]
)
def test_definition_has_no_implicit_authorization_defaults(field: str) -> None:
    data = definition()
    del data[field]
    with pytest.raises(ValidationError):
        PolicyDefinition.model_validate(data)


def test_definition_collection_bounds() -> None:
    policy = PolicyDefinition.model_validate(definition(
        name="x" * 160, scope="explicit_resources",
        any_of_roles=[dict(ROLE, resource_id=str(UUID(int=i))) for i in range(100)],
        resource_ids=[str(UUID(int=i)) for i in range(200)],
    ))
    assert len(policy.any_of_roles) == 100 and len(policy.resource_ids) == 200


@pytest.mark.parametrize("version", [
    "0", "01", "-1", "+1", "1.0", " 1", "1 ", "1\n", "１", "latest", "current", "*", 1, True, None,
])
def test_policy_reference_requires_canonical_decimal(version: object) -> None:
    with pytest.raises(ValidationError):
        PolicyReference.model_validate_json(json.dumps(dict(ROLE, version=version)))


def test_policy_reference_does_not_change_role_version_format() -> None:
    assert ResourceReference.model_validate(ROLE).version == "role-revision-1"
    ref = PolicyReference.model_validate(dict(ROLE, version="123"))
    assert ref.model_dump(mode="json") == dict(ROLE, version="123")
    with pytest.raises(ValidationError, match="frozen_instance"):
        ref.version = "124"


def version_record(**changes: Any) -> dict[str, Any]:
    return dict(policy_id=str(UUID(int=3)), business_id=str(UUID(int=4)), version=1,
                definition=definition(), created_by=str(UUID(int=5)),
                created_at="2026-10-23T08:00:00+08:00") | changes


@pytest.mark.parametrize("value", [0, -1, True, 1.0, "1", None])
def test_strict_positive_revisions(value: object) -> None:
    head = dict(id=str(UUID(int=3)), business_id=str(UUID(int=4)), current_version=1,
                enabled=False, etag=1)
    for field in ("current_version", "etag"):
        with pytest.raises(ValidationError):
            PolicyHead.model_validate_json(json.dumps(head | {field: value}))
    with pytest.raises(ValidationError):
        PolicyVersion.model_validate_json(json.dumps(version_record(version=value)))


@pytest.mark.parametrize("value", [0, 1, "false", "true", None])
def test_head_does_not_coerce_enabled(value: object) -> None:
    with pytest.raises(ValidationError):
        PolicyHead.model_validate(dict(
            id=str(UUID(int=3)), business_id=str(UUID(int=4)),
            current_version=1, enabled=value, etag=1,
        ))


def test_retained_version_and_head_are_immutable_closed_values() -> None:
    version = PolicyVersion.model_validate_json(json.dumps(version_record()))
    assert version.created_at == datetime(2026, 10, 23, tzinfo=UTC)
    assert version.created_at.tzinfo is UTC
    assert PolicyVersion.model_validate_json(version.model_dump_json()) == version
    head = PolicyHead(
        id=UUID(int=3), business_id=UUID(int=4), current_version=2, enabled=False, etag=3
    )
    assert head.current_version == 2 and version.version == 1
    for obj, field, value in [(head, "enabled", True), (version, "version", 2)]:
        with pytest.raises(ValidationError, match="frozen_instance"):
            setattr(obj, field, value)
        with pytest.raises(ValidationError):
            type(obj).model_validate(obj.model_dump() | {"grant": True})
    for stamp in ("2026-10-23T00:00:00", 1792713600):
        with pytest.raises(ValidationError):
            PolicyVersion.model_validate_json(json.dumps(version_record(created_at=stamp)))
