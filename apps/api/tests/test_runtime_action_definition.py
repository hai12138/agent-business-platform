from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.business.domain import HumanScope, TaskActionDefinition


def test_lifecycle_extensions_are_explicit_and_old_serialized_actions_stay_unchanged() -> None:
    old = TaskActionDefinition(action="complete", actor="assignee", outcome="accepted")
    assert set(old.model_dump()) == {"action", "actor", "outcome", "target_node_id", "confirmation"}
    scope = HumanScope(role_ids=(uuid4(),))
    action = TaskActionDefinition(
        action="add_participant", actor="assignee", target_scope=scope, placement="before"
    )
    assert TaskActionDefinition.model_validate_json(action.model_dump_json()) == action
    complete = TaskActionDefinition(
        action="complete",
        actor="assignee",
        outcome="accepted",
        additional_actors=("delegate", "participant"),
    )
    assert complete.actors == ("assignee", "delegate", "participant")
    for changes in (
        {"additional_actors": ["assignee"]},
        {"additional_actors": ["delegate", "delegate"]},
        {"placement": "majority"},
    ):
        with pytest.raises(ValidationError):
            TaskActionDefinition.model_validate({**old.model_dump(), **changes})
