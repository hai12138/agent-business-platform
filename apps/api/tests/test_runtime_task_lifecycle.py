from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from agent_platform_api.business.domain import HumanTaskDefinition
from agent_platform_api.runtime.domain import RuntimeConflict
from agent_platform_api.runtime.task_lifecycle import plan_action
from agent_platform_api.runtime.tasks import HumanTask, TaskActionRequest, TaskParticipant


def definition(
    mode: str, users: tuple[UUID, ...], *, placement: str = "parallel"
) -> HumanTaskDefinition:
    scope = {"role_ids": [str(uuid4())]}
    actor = "participant" if mode in ("multi_person", "any_one") else "assignee"
    assignment: dict[str, object] = {"mode": mode, "user_ids": users}
    if mode == "pool":
        assignment = {"mode": mode, "user_ids": [], "scope": scope}
    return HumanTaskDefinition.model_validate(
        {
            "node_id": "review",
            "assignment": assignment,
            "forbid_self_approval": True,
            "actions": [
                {
                    "action": "complete",
                    "actor": actor,
                    "additional_actors": ["delegate", "participant"]
                    if actor == "assignee"
                    else ["delegate"],
                    "outcome": "accepted",
                },
                {
                    "action": "reject",
                    "actor": actor,
                    "additional_actors": ["delegate", "participant"]
                    if actor == "assignee"
                    else ["delegate"],
                    "outcome": "rejected",
                },
                {
                    "action": "return",
                    "actor": actor,
                    "outcome": "supplement",
                    "target_node_id": "supplement",
                },
                {"action": "claim", "actor": "candidate"},
                {"action": "release", "actor": "assignee"},
                {"action": "transfer", "actor": actor, "target_scope": scope},
                {"action": "delegate", "actor": actor, "target_scope": scope},
                {
                    "action": "add_participant",
                    "actor": actor,
                    "target_scope": scope,
                    "placement": placement,
                },
                {"action": "withdraw", "actor": "applicant"},
                {"action": "cancel", "actor": actor},
            ],
        }
    )


def task(users: tuple[UUID, ...], *, pool: bool = False) -> HumanTask:
    now = datetime.now(UTC)
    return HumanTask(
        id=uuid4(),
        instance_id=uuid4(),
        engine_task_id="engine-task",
        node_id="review",
        state="unclaimed" if pool else "assigned",
        revision=1,
        created_at=now,
        updated_at=now,
        candidate_ids=users if pool else (),
        participants=()
        if pool
        else tuple(
            TaskParticipant(id=uuid4(), user_id=user, order=index)
            for index, user in enumerate(users)
        ),
    )


def command(action: str, revision: int = 1, target: UUID | None = None) -> TaskActionRequest:
    return TaskActionRequest.model_validate(
        {
            "action": action,
            "expected_revision": revision,
            "idempotency_key": str(uuid4()),
            "confirmed": True,
            "target_user_id": target,
            "comment": "Explicit test reason",
        }
    )


def test_designated_completion_is_a_single_versioned_transition_and_terminal_cannot_reopen() -> (
    None
):
    user, applicant = uuid4(), uuid4()
    node, current = definition("designated", (user,)), task((user,))
    result = plan_action(current, node, command("complete"), user, applicant)
    assert result.task.state == "completed" and result.task.revision == 2
    assert result.engine_action == "complete" and result.outcome == "accepted"
    assert current.state == "assigned"
    with pytest.raises(RuntimeConflict):
        plan_action(result.task, node, command("complete", 2), user, applicant)
    with pytest.raises(RuntimeConflict):
        plan_action(current, node, command("complete", 2), user, applicant)


def test_pool_requires_claim_and_release_preserves_old_participation() -> None:
    first, second, applicant = uuid4(), uuid4(), uuid4()
    node, current = definition("pool", ()), task((first, second), pool=True)
    with pytest.raises(RuntimeConflict):
        plan_action(current, node, command("complete"), first, applicant)
    claim = plan_action(current, node, command("claim"), first, applicant)
    assert claim.engine_action == "claim" and claim.task.participants[0].user_id == first
    with pytest.raises(RuntimeConflict):
        plan_action(claim.task, node, command("claim", 2), second, applicant)
    released = plan_action(claim.task, node, command("release", 2), first, applicant)
    assert released.task.state == "unclaimed" and released.task.participants[0].state == "closed"
    assert released.engine_action == "release"


@pytest.mark.parametrize("mode", ["multi_person", "any_one"])
def test_explicit_aggregation_and_rejection_retain_completed_work(mode: str) -> None:
    first, second, applicant = uuid4(), uuid4(), uuid4()
    node, current = definition(mode, (first, second)), task((first, second))
    result = plan_action(current, node, command("complete"), first, applicant)
    assert result.task.participants[0].state == "completed"
    if mode == "any_one":
        assert result.task.state == "completed" and result.task.participants[1].state == "closed"
        assert result.engine_action == "complete"
    else:
        assert result.task.state == "in_progress" and result.engine_action == "none"
        rejected = plan_action(result.task, node, command("reject", 2), second, applicant)
        assert rejected.task.state == "completed" and rejected.outcome == "rejected"
        assert rejected.task.participants[0] == result.task.participants[0]


def test_delegate_result_returns_to_owner_without_advancing_and_transfer_is_permanent() -> None:
    owner, delegate, applicant = uuid4(), uuid4(), uuid4()
    node, current = definition("designated", (owner,)), task((owner,))
    delegated = plan_action(
        current,
        node,
        command("delegate", target=delegate),
        owner,
        applicant,
        eligible_targets=frozenset({delegate}),
    )
    assert delegated.engine_action == "delegate"
    with pytest.raises(RuntimeConflict):
        plan_action(delegated.task, node, command("delegate", 2, uuid4()), delegate, applicant)
    resolved = plan_action(delegated.task, node, command("complete", 2), delegate, applicant)
    assert resolved.engine_action == "resolve" and resolved.task.state == "in_progress"
    assert resolved.task.participants[0].state == "awaiting_confirmation"
    final = plan_action(resolved.task, node, command("complete", 3), owner, applicant)
    assert final.engine_action == "complete" and final.task.state == "completed"
    transfer = plan_action(
        current,
        node,
        command("transfer", target=delegate),
        owner,
        applicant,
        eligible_targets=frozenset({delegate}),
    )
    assert transfer.task.participants[0].state == "closed"
    assert transfer.task.participants[1].user_id == delegate
    with pytest.raises(RuntimeConflict):
        plan_action(transfer.task, node, command("complete", 2), owner, applicant)


@pytest.mark.parametrize("placement", ["before", "after", "parallel"])
def test_added_required_work_blocks_node_until_explicit_order_is_satisfied(placement: str) -> None:
    owner, added, applicant = uuid4(), uuid4(), uuid4()
    node, current = definition("designated", (owner,), placement=placement), task((owner,))
    result = plan_action(
        current,
        node,
        command("add_participant", target=added),
        owner,
        applicant,
        eligible_targets=frozenset({added}),
    )
    first, second = (added, owner) if placement == "before" else (owner, added)
    if placement != "parallel":
        with pytest.raises(RuntimeConflict):
            plan_action(result.task, node, command("complete", 2), second, applicant)
    intermediate = plan_action(result.task, node, command("complete", 2), first, applicant)
    assert intermediate.engine_action == "none" and intermediate.task.state == "in_progress"
    completed = plan_action(intermediate.task, node, command("complete", 3), second, applicant)
    assert completed.engine_action == "complete" and completed.task.state == "completed"


def test_withdraw_is_applicant_only_and_cancel_does_not_erase_completed_participants() -> None:
    first, second, applicant = uuid4(), uuid4(), uuid4()
    node, current = definition("multi_person", (first, second)), task((first, second))
    partial = plan_action(current, node, command("complete"), first, applicant)
    with pytest.raises(RuntimeConflict):
        plan_action(partial.task, node, command("withdraw", 2), second, applicant)
    withdrawn = plan_action(partial.task, node, command("withdraw", 2), applicant, applicant)
    assert withdrawn.engine_action == "cancel" and withdrawn.task.state == "cancelled"
    assert withdrawn.task.participants[0] == partial.task.participants[0]
    cancelled = plan_action(partial.task, node, command("cancel", 2), second, applicant)
    assert cancelled.engine_action == "cancel" and cancelled.task.state == "cancelled"


@pytest.mark.parametrize(
    "termination,outcome", [("withdraw", "request withdrawn"), ("cancel", "work cancelled")]
)
def test_termination_retains_the_pinned_outcome(termination: str, outcome: str) -> None:
    owner, applicant = uuid4(), uuid4()
    original = definition("designated", (owner,))
    node = original.model_copy(update={"actions": tuple(
        action.model_copy(update={"outcome": outcome}) if action.action == termination else action
        for action in original.actions
    )})
    result = plan_action(
        task((owner,)), node, command(termination),
        applicant if termination == "withdraw" else owner, applicant,
    )
    assert result.engine_action == "cancel"
    assert result.event_type == "task.cancelled"
    assert result.outcome == outcome
    assert original.actions[-2].outcome is None and original.actions[-1].outcome is None


def test_target_must_be_explicitly_eligible_and_return_keeps_the_pinned_instance() -> None:
    owner, applicant = uuid4(), uuid4()
    node, current = definition("designated", (owner,)), task((owner,))
    with pytest.raises(RuntimeConflict):
        plan_action(current, node, command("transfer", target=uuid4()), owner, applicant)
    returned = plan_action(current, node, command("return"), owner, applicant)
    assert returned.engine_action == "complete" and returned.outcome == "supplement"
    assert returned.task.instance_id == current.instance_id
