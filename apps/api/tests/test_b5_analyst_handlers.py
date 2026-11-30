"""Stage B5: people / department / leader handlers need no Business Role binding."""

from typing import Any
from uuid import uuid4

import pytest
from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.business.domain import Blueprint, ResourceKind
from agent_platform_api.business.proposals import DeterministicProposalProvider, Interview


def propose(assignment: dict[str, Any]) -> set[tuple[str, str]]:
    data = runtime_blueprint_payload()
    for node in data["workflow"]["nodes"]:
        if node["id"] == "review":
            node["role_need"] = "部门负责人审核"
    data["runtime_definition"]["human_tasks"][0]["assignment"] = assignment
    base = Blueprint.model_validate(data)
    interview = Interview.model_validate(
        {
            "statement": "handlers",
            "operations": [
                {"kind": "set_workflow", "value": data["workflow"]},
                {"kind": "set_runtime_definition", "value": data["runtime_definition"]},
            ],
        }
    )
    result = DeterministicProposalProvider().propose(base, interview)
    return {(r.kind.value, r.description) for r in result.requirements}


ROLE = (ResourceKind.ROLE.value, "部门负责人审核")


@pytest.mark.parametrize(
    "assignment",
    [
        {"mode": "designated", "user_ids": [], "applicant": True},
        {
            "mode": "pool",
            "user_ids": [],
            "scope": {
                "organization_unit_ids": [],
                "subjects": [
                    {"kind": "org_unit", "unit_ids": [str(uuid4())], "include_descendants": True}
                ],
            },
        },
        {
            "mode": "pool",
            "user_ids": [],
            "scope": {
                "organization_unit_ids": [],
                "subjects": [{"kind": "unit_leader", "of": "applicant", "levels": 0}],
            },
        },
    ],
)
def test_subject_or_applicant_handlers_create_no_role_requirement(
    assignment: dict[str, Any],
) -> None:
    assert ROLE not in propose(assignment)


def test_legacy_role_scoped_or_unhandled_tasks_keep_their_role_requirement() -> None:
    role_scoped = {"mode": "pool", "user_ids": [], "scope": {"role_ids": [str(uuid4())]}}
    assert ROLE in propose(role_scoped)
    assert ROLE in propose({"mode": "designated", "user_ids": [str(uuid4())]})
