from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_analyst_autonomy import draft, interview_of, pool_interview, service

from agent_platform_api.business.domain import Blueprint


def base_dump() -> dict[str, Any]:
    modeling = service()
    candidate = modeling.propose(
        draft(modeling),
        1,
        interview_of(pool_interview()),
        actor_id=uuid4(),
        trace_id=uuid4(),
        normalize=False,
    ).proposed
    return candidate.model_dump(mode="json")


def test_a_blueprint_without_notifications_serializes_without_the_field() -> None:
    dump = base_dump()
    assert all(
        "completion_notification" not in task for task in dump["runtime_definition"]["human_tasks"]
    )
    assert Blueprint.model_validate(dump).model_dump(mode="json") == dump


def test_every_recipient_kind_validates_and_round_trips() -> None:
    dump = base_dump()
    task = dump["runtime_definition"]["human_tasks"][0]
    node = task["node_id"]
    task["completion_notification"] = {
        "enabled": True,
        "recipients": [
            {"kind": "applicant"},
            {"kind": "participants"},
            {"kind": "node_handlers", "node_ids": [node]},
            {"kind": "person", "user_ids": [str(uuid4())]},
            {"kind": "org_unit", "unit_ids": [str(uuid4())], "include_descendants": True},
        ],
    }
    assert Blueprint.model_validate(dump).model_dump(mode="json") == dump


@pytest.mark.parametrize(
    "recipient",
    [
        {"kind": "node_handlers", "node_ids": ["missing_node"]},
        {"kind": "node_handlers", "node_ids": []},
        {"kind": "person", "user_ids": []},
        {"kind": "org_unit", "unit_ids": [str(uuid4())]},
    ],
)
def test_unknown_nodes_unknown_kinds_and_empty_lists_are_rejected(
    recipient: dict[str, Any],
) -> None:
    dump = base_dump()
    dump["runtime_definition"]["human_tasks"][0]["completion_notification"] = {
        "enabled": True,
        "recipients": [recipient],
    }
    with pytest.raises(ValidationError):
        Blueprint.model_validate(dump)


def test_recipient_count_is_bounded() -> None:
    dump = base_dump()
    dump["runtime_definition"]["human_tasks"][0]["completion_notification"] = {
        "enabled": True,
        "recipients": [{"kind": "applicant"}] * 21,
    }
    with pytest.raises(ValidationError):
        Blueprint.model_validate(dump)
    dump["runtime_definition"]["human_tasks"][0]["completion_notification"]["recipients"] = []
    with pytest.raises(ValidationError):
        Blueprint.model_validate(dump)


def test_applicant_unit_leader_is_a_valid_recipient_kind() -> None:
    dump = base_dump()
    dump["runtime_definition"]["human_tasks"][0]["completion_notification"] = {
        "enabled": True,
        "recipients": [{"kind": "applicant_unit_leader"}],
    }
    assert Blueprint.model_validate(dump) is not None
