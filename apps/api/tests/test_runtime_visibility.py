"""CR-APPROVER-VISIBILITY-20261222: what a node, an applicant and a candidate see of an instance."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.business.domain import UiField
from agent_platform_api.runtime.tasks import HumanTask, TaskParticipant
from agent_platform_api.runtime.visibility import (
    own_visibility,
    related_tasks,
    shown_at,
    start_field_ids,
    upstream_nodes,
)

T0 = datetime(2026, 12, 22, 8, tzinfo=UTC)
START, SUBMITTED, SECRET, A1, A2, PROCURE = (uuid4() for _ in range(6))


def blueprint() -> Any:
    """start field (nobody edits it), submit/approve1/approve2 fields, a restricted field, a field
    edited at approve1 but listed for submit only (the procurement-like case)."""
    tasks = (
        SimpleNamespace(node_id="submit", editable_field_ids=(SUBMITTED, SECRET)),
        SimpleNamespace(node_id="approve1", editable_field_ids=(A1, PROCURE)),
        SimpleNamespace(node_id="approve2", editable_field_ids=(A2,)),
    )
    ui = (
        SimpleNamespace(field_id=START, visible=True, node_ids=(), restricted=False),
        SimpleNamespace(field_id=SUBMITTED, visible=True, node_ids=("submit",), restricted=False),
        SimpleNamespace(field_id=SECRET, visible=True, node_ids=("submit",), restricted=True),
        SimpleNamespace(field_id=A1, visible=True, node_ids=("approve1",), restricted=False),
        SimpleNamespace(field_id=A2, visible=True, node_ids=("approve2",), restricted=False),
        SimpleNamespace(field_id=PROCURE, visible=True, node_ids=("submit",), restricted=False),
    )
    return SimpleNamespace(
        runtime_definition=SimpleNamespace(human_tasks=tasks),
        fields=tuple(SimpleNamespace(id=i) for i in (START, SUBMITTED, SECRET, A1, A2, PROCURE)),
        ui_fields=ui,
    )


def task(node: str, state: str, minute: int, done: int | None = None, **kwargs: Any) -> HumanTask:
    return HumanTask(
        id=uuid4(),
        instance_id=INSTANCE,
        engine_task_id=node + str(minute),
        node_id=node,
        state=state,  # type: ignore[arg-type]
        revision=1,
        created_at=T0 + timedelta(minutes=minute),
        updated_at=T0 + timedelta(minutes=done if done is not None else minute),
        **kwargs,
    )


INSTANCE = uuid4()
APPLICANT, APPROVER1, APPROVER2, OUTSIDER = (uuid4() for _ in range(4))


def participant(user: UUID, state: str = "completed") -> TaskParticipant:
    return TaskParticipant(id=uuid4(), user_id=user, state=state)  # type: ignore[arg-type]


def vals(*ids: UUID) -> dict[str, Any]:
    return {str(i): "x" for i in ids}


ALL = vals(START, SUBMITTED, SECRET, A1, A2, PROCURE)


def flow() -> tuple[HumanTask, HumanTask, HumanTask]:
    submit = task("submit", "completed", 0, done=5, participants=(participant(APPLICANT),))
    approve1 = task("approve1", "completed", 5, done=10, participants=(participant(APPROVER1),))
    approve2 = task("approve2", "unclaimed", 10, candidate_ids=(APPROVER2,))
    return submit, approve1, approve2


def test_a_node_shows_what_came_before_it_read_only_and_never_a_restricted_field() -> None:
    b, (submit, approve1, approve2) = blueprint(), flow()
    tasks = (submit, approve1, approve2)
    assert shown_at(b, submit, tasks, {}) == {START, SUBMITTED, SECRET, PROCURE}
    # approve1: submit content (not the restricted field), its own fields, the edited-here field
    assert shown_at(b, approve1, tasks, {}) == {START, SUBMITTED, A1, PROCURE}
    # approve2: submit + approve1 content and its own; A1 is named for approve1 but came before
    assert shown_at(b, approve2, tasks, {}) == {START, SUBMITTED, A1, PROCURE, A2}
    assert SECRET not in shown_at(b, approve1, tasks, {}) | shown_at(b, approve2, tasks, {})


def test_a_field_edited_at_a_node_shows_there_even_when_it_is_listed_for_other_nodes() -> None:
    b = blueprint()
    submit, approve1, _ = flow()
    assert PROCURE in shown_at(
        b, approve1, (submit, approve1), {}
    )  # edited at approve1, listed for submit
    only_start = task("approve1", "unclaimed", 1)
    assert PROCURE in shown_at(b, only_start, (only_start,), {})


def test_hidden_fields_stay_hidden_and_upstream_needs_a_completed_earlier_task() -> None:
    b = blueprint()
    b.ui_fields[3].visible = False  # A1
    submit, approve1, approve2 = flow()
    assert A1 not in shown_at(b, approve1, (submit, approve1), {}) | shown_at(
        b, approve2, flow(), {}
    )
    # a task completed after this one was created, or not completed, is not upstream
    late = task("approve1", "completed", 20, done=25)
    early = task("approve2", "unclaimed", 10)
    assert upstream_nodes(early, (late, early)) == frozenset()
    assert upstream_nodes(early, (task("approve1", "in_progress", 1), early)) == frozenset()
    assert upstream_nodes(early, (early,)) == frozenset()
    assert start_field_ids(blueprint()) == {START}


def test_the_applicant_does_not_see_later_content_until_they_handle_a_later_task() -> None:
    b, (submit, approve1, approve2) = blueprint(), flow()
    seen = own_visibility(
        b, APPLICANT, applicant=True, tasks=(submit, approve1, approve2), values={}
    )
    assert seen.field_ids == {START, SUBMITTED, SECRET, PROCURE}
    assert A1 not in seen.field_ids and A2 not in seen.field_ids
    assert seen.node_ids == {"submit"}
    # the request came back: the applicant handles a rework task and sees the approver content
    rework = task("submit", "in_progress", 12, participants=(participant(APPLICANT, "active"),))
    again = own_visibility(
        b, APPLICANT, applicant=True, tasks=(submit, approve1, rework), values={}
    )
    assert A1 in again.field_ids and SECRET in again.field_ids  # own submit fields still shown
    assert again.node_ids == {"submit", "approve1"}


def test_a_candidate_of_an_open_task_sees_that_nodes_set_and_the_earlier_timeline() -> None:
    b, (submit, approve1, approve2) = blueprint(), flow()
    tasks = (submit, approve1, approve2)
    seen = own_visibility(b, APPROVER2, applicant=False, tasks=tasks, values={})
    assert seen.field_ids == shown_at(b, approve2, tasks, {})
    assert seen.node_ids == {"approve2", "submit", "approve1"}
    assert (
        own_visibility(b, OUTSIDER, applicant=False, tasks=tasks, values={}).field_ids
        == frozenset()
    )
    assert (
        own_visibility(b, OUTSIDER, applicant=False, tasks=tasks, values={}).node_ids == frozenset()
    )
    # the task is completed by someone else: the former candidate is no longer related
    done = approve2.model_copy(
        update={"state": "completed", "participants": (participant(uuid4()),)}
    )
    assert related_tasks(APPROVER2, (submit, approve1, done)) == ()
    cancelled = approve2.model_copy(update={"state": "cancelled"})
    assert (
        own_visibility(
            b, APPROVER2, applicant=False, tasks=(submit, approve1, cancelled), values={}
        ).node_ids
        == frozenset()
    )


def test_an_approver_who_handled_a_task_keeps_seeing_it_after_it_finished() -> None:
    b, (submit, approve1, approve2) = blueprint(), flow()
    seen = own_visibility(
        b, APPROVER1, applicant=False, tasks=(submit, approve1, approve2), values={}
    )
    assert seen.field_ids == {START, SUBMITTED, A1, PROCURE}  # the submit content too, read-only
    delegate = approve1.model_copy(
        update={
            "participants": (TaskParticipant(id=uuid4(), user_id=uuid4(), delegate_id=OUTSIDER),)
        }
    )
    assert related_tasks(OUTSIDER, (delegate,)) == (delegate,)


@pytest.mark.parametrize(
    "restricted,nodes,valid", [(False, (), True), (True, ("submit",), True), (True, (), False)]
)
def test_a_restricted_field_must_name_nodes_and_is_not_serialized_when_off(
    restricted: bool, nodes: tuple[str, ...], valid: bool
) -> None:
    if not valid:
        with pytest.raises(ValueError, match="restricted_field_requires_nodes"):
            UiField(field_id=uuid4(), label="x", node_ids=nodes, restricted=restricted)
        return
    dumped = UiField(field_id=uuid4(), label="x", node_ids=nodes, restricted=restricted).model_dump(
        mode="json"
    )
    assert ("restricted" in dumped) is restricted  # absent while False: stored hashes are unchanged


def test_stored_blueprints_and_their_integrity_hashes_are_unchanged_by_the_new_flag() -> None:
    from business_fixtures import structurally_ready_blueprint

    from agent_platform_api.business.domain import Blueprint
    from agent_platform_api.business.version import snapshot_hash

    blueprint = structurally_ready_blueprint()
    dumped = blueprint.model_dump(mode="json")
    assert set(dumped["ui_fields"][0]) == {
        "field_id", "label", "section", "order", "visible", "editable", "node_ids",
    }  # fmt: skip
    assert "summary_field_ids" not in dumped
    again = Blueprint.model_validate(dumped)
    assert again.model_dump(mode="json") == dumped
    assert snapshot_hash(again.model_dump(mode="json")) == snapshot_hash(dumped)


AMOUNT, COST, VERDICT = (uuid4() for _ in range(3))


def late_edited() -> Any:
    """submit → approve → boss: the amounts are filled on the start form (it accepts every field)
    but only the later boss/rework nodes may edit them; COST is also restricted to boss."""
    tasks = (
        SimpleNamespace(node_id="submit", editable_field_ids=()),
        SimpleNamespace(node_id="approve", editable_field_ids=(VERDICT,)),
        SimpleNamespace(node_id="boss", editable_field_ids=(AMOUNT, COST)),
    )
    ui = (
        SimpleNamespace(field_id=AMOUNT, visible=True, node_ids=("boss",), restricted=False),
        SimpleNamespace(field_id=COST, visible=True, node_ids=("boss",), restricted=True),
        SimpleNamespace(field_id=VERDICT, visible=True, node_ids=("approve",), restricted=False),
    )
    return SimpleNamespace(
        runtime_definition=SimpleNamespace(human_tasks=tasks),
        fields=tuple(SimpleNamespace(id=i) for i in (AMOUNT, COST, VERDICT)),
        ui_fields=ui,
    )


AT_START = {str(AMOUNT): 1_000_000, str(COST): 700_000}


def test_a_value_filled_at_start_shows_before_the_node_that_may_edit_it_is_reached() -> None:
    b = late_edited()
    submit = task("submit", "completed", 0, done=5, participants=(participant(APPLICANT),))
    approve = task("approve", "unclaimed", 5, candidate_ids=(APPROVER1,))
    tasks = (submit, approve)
    assert shown_at(b, approve, tasks, AT_START) == {AMOUNT, VERDICT}  # COST stays restricted
    assert shown_at(b, approve, tasks, {}) == {VERDICT}  # nothing filled, nothing to show
    assert shown_at(b, approve, tasks, {str(AMOUNT): ""}) == {VERDICT}
    assert own_visibility(
        b, APPROVER1, applicant=False, tasks=tasks, values=AT_START
    ).field_ids == {AMOUNT, VERDICT}


def test_a_finished_task_hides_a_value_a_later_node_may_have_written() -> None:
    b = late_edited()
    approve = task("approve", "completed", 5, done=10, participants=(participant(APPROVER1),))
    open_boss = task("boss", "unclaimed", 10)
    assert AMOUNT in shown_at(b, approve, (approve, open_boss), AT_START)
    worked = task("boss", "in_progress", 10, participants=(participant(APPROVER2, "completed"),))
    assert AMOUNT not in shown_at(b, approve, (approve, worked), AT_START)
    done = task("boss", "completed", 10, done=15, participants=(participant(APPROVER2),))
    assert AMOUNT not in shown_at(b, approve, (approve, done), AT_START)
    assert (
        AMOUNT
        not in own_visibility(
            b, APPROVER1, applicant=False, tasks=(approve, done), values=AT_START
        ).field_ids
    )


def test_apply_then_approve_with_an_editable_rework_shows_the_approver_the_application() -> None:
    b = late_edited()
    b.runtime_definition.human_tasks = (
        SimpleNamespace(node_id="approve", editable_field_ids=()),
        SimpleNamespace(node_id="rework", editable_field_ids=(AMOUNT, COST)),
    )
    b.ui_fields[0].node_ids = ("rework",)
    approve = task("approve", "assigned", 0, participants=(participant(APPROVER1, "active"),))
    assert AMOUNT in shown_at(b, approve, (approve,), AT_START)
    assert (
        AMOUNT
        in own_visibility(
            b, APPROVER1, applicant=False, tasks=(approve,), values=AT_START
        ).field_ids
    )


def test_the_applicant_keeps_what_they_filled_at_start_until_a_node_may_have_rewritten_it() -> None:
    b = late_edited()
    submit = task("submit", "completed", 0, done=5, participants=(participant(APPLICANT),))
    approve = task("approve", "unclaimed", 5)
    before = own_visibility(b, APPLICANT, applicant=True, tasks=(submit, approve), values=AT_START)
    assert {AMOUNT, COST} <= before.field_ids  # restricted fields they filled themselves included
    boss = task("boss", "completed", 10, done=15, participants=(participant(APPROVER2),))
    after = own_visibility(
        b, APPLICANT, applicant=True, tasks=(submit, approve, boss), values=AT_START
    )
    assert not {AMOUNT, COST} & after.field_ids
    b.ui_fields[0].visible = False
    hidden = own_visibility(b, APPLICANT, applicant=True, tasks=(submit, approve), values=AT_START)
    assert AMOUNT not in hidden.field_ids
    # a stranger gets nothing from the start values
    assert not own_visibility(
        b, OUTSIDER, applicant=False, tasks=(submit, approve), values=AT_START
    ).field_ids
