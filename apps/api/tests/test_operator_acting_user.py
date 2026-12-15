# ruff: noqa: E501
"""A publication-test operator acts as the node's current handler in the projection and on submit."""

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from test_runtime_task_lifecycle import command, definition, task

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.runtime.domain import RuntimeConflict
from agent_platform_api.runtime.task_action_service import TaskActionService
from agent_platform_api.runtime.task_lifecycle import operator_acting_user, plan_action

OPERATOR, APPLICANT = uuid4(), uuid4()


def test_a_pool_task_with_candidates_is_acted_on_as_its_first_sorted_candidate() -> None:
    first, second = sorted([uuid4(), uuid4()], key=str)
    node, pool = definition("pool", ()), task((second, first), pool=True)
    assert operator_acting_user(pool, node, APPLICANT, OPERATOR) == first
    # the raw operator is not a candidate: claim is refused; as the candidate it plans
    with pytest.raises(RuntimeConflict, match="task_action_not_available"):
        plan_action(pool, node, command("claim"), OPERATOR, APPLICANT)
    claimed = plan_action(pool, node, command("claim"), first, APPLICANT)
    assert claimed.task.state == "assigned" and claimed.task.participants[-1].user_id == first


def test_after_the_claim_approve_style_actions_run_as_the_new_holder() -> None:
    holder = uuid4()
    node = definition("pool", ())
    claimed = plan_action(
        task((holder,), pool=True), node, command("claim"), holder, APPLICANT
    ).task
    assert operator_acting_user(claimed, node, APPLICANT, OPERATOR) == holder
    done = plan_action(
        claimed, node, command("complete", revision=claimed.revision), holder, APPLICANT
    )
    assert done.task.participants[-1].state == "completed"


def test_an_open_participant_comes_first_then_applicant_nodes_then_the_operator() -> None:
    holder = uuid4()
    assigned = task((holder,))
    assert (
        operator_acting_user(assigned, definition("designated", (holder,)), APPLICANT, OPERATOR)
        == holder
    )
    applicant_node = definition("designated", (holder,)).model_copy(
        update={
            "assignment": definition("designated", (holder,)).assignment.model_copy(
                update={"applicant": True}
            )
        }
    )
    unheld = assigned.model_copy(
        update={"participants": (), "state": "unclaimed", "candidate_ids": ()}
    )
    assert operator_acting_user(unheld, applicant_node, APPLICANT, OPERATOR) == APPLICANT
    assert (
        operator_acting_user(unheld, definition("designated", (holder,)), APPLICANT, OPERATOR)
        == OPERATOR
    )


def service(*, operator: bool | None) -> TaskActionService:
    people: Any = (
        SimpleNamespace()
        if operator is None
        else SimpleNamespace(
            test_operator=lambda business, source, user: operator and source == "admin_test"
        )
    )
    return TaskActionService(SimpleNamespace(people=people), None)  # type: ignore[arg-type]


def instance(source: str) -> Any:
    return SimpleNamespace(business_id=uuid4(), source=source, applicant_id=APPLICANT)


@pytest.mark.parametrize(
    ("operator", "source", "acts_as_candidate"),
    [
        (True, "admin_test", True),
        (True, "api", False),  # a real instance is never substituted
        (False, "admin_test", False),  # neither the owner nor an admin
        (None, "admin_test", False),  # a people port without the operator rule
    ],
)
def test_only_the_test_operator_of_a_test_instance_is_substituted(
    operator: bool | None, source: str, acts_as_candidate: bool
) -> None:
    candidate = uuid4()
    node, pool = definition("pool", ()), task((candidate,), pool=True)
    subject = Subject(OPERATOR, SubjectKind.HUMAN)
    acting = service(operator=operator).acting_user(pool, node, instance(source), subject)
    assert acting == (candidate if acts_as_candidate else OPERATOR)
