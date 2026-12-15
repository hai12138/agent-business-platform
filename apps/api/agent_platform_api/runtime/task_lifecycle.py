"""Approved Human work aggregation only. Flowable, not this module, traverses workflow paths."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.business.domain import HumanTaskDefinition, TaskActor

from .domain import RuntimeConflict
from .tasks import HumanTask, TaskActionRequest, TaskParticipant

EngineTaskAction = Literal[
    "none", "claim", "release", "assign", "delegate", "resolve", "complete", "cancel"
]
OPEN = frozenset({"active", "waiting", "delegated", "awaiting_confirmation"})


@dataclass(frozen=True)
class TaskTransition:
    task: HumanTask
    engine_action: EngineTaskAction
    event_type: str
    outcome: str | None = None
    engine_user_id: UUID | None = None


def actor_relations(
    task: HumanTask, definition: HumanTaskDefinition, actor: UUID, applicant: UUID
) -> tuple[TaskActor, ...]:
    relations: list[TaskActor] = []
    if actor == applicant:
        relations.append("applicant")
    if task.state == "unclaimed" and actor in task.candidate_ids:
        relations.append("candidate")
    for work in task.participants:
        if work.state not in OPEN:
            continue
        if work.user_id == actor:
            relations.append(
                "participant"
                if definition.assignment.mode in ("multi_person", "any_one")
                or work.placement != "original"
                else "assignee"
            )
        if work.state == "delegated" and work.delegate_id == actor:
            relations.append("delegate")
    return tuple(dict.fromkeys(relations))


def operator_acting_user(
    task: HumanTask, definition: HumanTaskDefinition, applicant: UUID, operator: UUID
) -> UUID:
    """The user a publication-test operator acts as: the node's current handler.

    An open participant first; else, for a task nobody holds yet, the first designated candidate in
    a fixed (sorted) order; else the applicant of an applicant-assigned node; else the operator.
    The command and its audit stay the operator's; only the relation checks use this user."""
    holder = next((p.user_id for p in task.participants if p.state in OPEN), None)
    if holder is not None:
        return holder
    if task.state == "unclaimed" and task.candidate_ids:
        return sorted(task.candidate_ids, key=str)[0]
    if definition.assignment.applicant:
        return applicant
    return operator


def plan_action(
    task: HumanTask,
    definition: HumanTaskDefinition,
    request: TaskActionRequest,
    actor: UUID,
    applicant: UUID,
    *,
    eligible_targets: frozenset[UUID] = frozenset(),
) -> TaskTransition:
    """After current S1/field/rule checks, independently enforce state and relationship."""
    if (
        task.revision != request.expected_revision
        or task.pending_command_id is not None
        or task.state in ("completed", "cancelled", "intervention_required")
        or task.node_id != definition.node_id
    ):
        raise RuntimeConflict("task_revision_or_state_conflict")
    action = next(
        (action for action in definition.actions if action.action == request.action), None
    )
    if action is None or not set(action.actors) & set(
        actor_relations(task, definition, actor, applicant)
    ):
        raise RuntimeConflict("task_action_not_available")
    if action.action == "approve" and definition.forbid_self_approval and actor == applicant:
        raise RuntimeConflict("self_approval_denied")
    if action.action == "return" and not action.target_node_id:
        raise RuntimeConflict("return_path_not_declared")
    participants = list(task.participants)
    delegated = next((work for work in participants if work.state == "delegated"), None)
    if delegated and action.action not in ("withdraw", "cancel") and actor != delegated.delegate_id:
        raise RuntimeConflict("delegation_pending")
    active = next(
        (
            work
            for work in participants
            if work.state in OPEN
            and (work.user_id == actor or work.state == "delegated" and work.delegate_id == actor)
        ),
        None,
    )

    def transition(
        state: str,
        engine: EngineTaskAction,
        event: str,
        outcome: str | None = None,
        target: UUID | None = None,
    ) -> TaskTransition:
        changed = task.model_copy(
            update={
                "state": state,
                "participants": tuple(participants),
                "revision": task.revision + 1,
                "updated_at": datetime.now(UTC),
            }
        )
        return TaskTransition(changed, engine, event, outcome, target)

    def replace_work(work: TaskParticipant, **changes: object) -> None:
        participants[participants.index(work)] = work.model_copy(update=changes)

    if action.action in ("withdraw", "cancel"):
        if action.action == "withdraw" and actor != applicant:
            raise RuntimeConflict("applicant_required")
        participants = [
            work.model_copy(update={"state": "closed"}) if work.state in OPEN else work
            for work in participants
        ]
        return transition("cancelled", "cancel", "task.cancelled", action.outcome)
    if action.action == "claim":
        if task.state != "unclaimed" or definition.assignment.mode != "pool":
            raise RuntimeConflict("task_not_claimable")
        participants.append(TaskParticipant(id=uuid4(), user_id=actor, order=len(participants)))
        return transition("assigned", "claim", "task.claimed", target=actor)
    if active is None:
        raise RuntimeConflict("active_participant_required")
    if action.action in ("complete", "submit", "approve", "reject", "return"):
        if active.state == "delegated":
            if active.delegate_id != actor:
                raise RuntimeConflict("delegate_result_pending")
            replace_work(active, state="awaiting_confirmation", delegated_outcome=action.outcome)
            return transition("in_progress", "resolve", "task.delegation_resolved", action.outcome)
        if active.state not in ("active", "awaiting_confirmation") or active.user_id != actor:
            raise RuntimeConflict("participant_not_ready")
        replace_work(active, state="completed", outcome=action.outcome)
        if action.action in ("reject", "return"):
            participants = [
                work.model_copy(update={"state": "closed"}) if work.state in OPEN else work
                for work in participants
            ]
            return transition("completed", "complete", "task.completed", action.outcome)
        if definition.assignment.mode == "any_one" and active.placement == "original":
            participants = [
                work.model_copy(update={"state": "closed"})
                if work.placement == "original" and work.state in OPEN
                else work
                for work in participants
            ]
        if not any(work.placement == "before" and work.state in OPEN for work in participants):
            participants = [
                work.model_copy(update={"state": "active"})
                if work.placement == "original" and work.state == "waiting"
                else work
                for work in participants
            ]
        if not any(work.placement == "original" and work.state in OPEN for work in participants):
            participants = [
                work.model_copy(update={"state": "active"})
                if work.placement == "after" and work.state == "waiting"
                else work
                for work in participants
            ]
        if any(work.state in OPEN for work in participants):
            return transition("in_progress", "none", "task.action_executed", action.outcome)
        outcomes = {work.outcome for work in participants if work.state == "completed"}
        if len(outcomes) != 1:
            raise RuntimeConflict("ambiguous_participant_outcomes")
        return transition("completed", "complete", "task.completed", action.outcome)
    if active.user_id != actor or active.state not in ("active", "awaiting_confirmation"):
        raise RuntimeConflict("participant_not_ready")
    if action.action == "release":
        if definition.assignment.mode != "pool" or any(
            work.placement != "original" and work.state in OPEN for work in participants
        ):
            raise RuntimeConflict("task_not_releasable")
        replace_work(active, state="closed")
        return transition("unclaimed", "release", "task.released")
    target = request.target_user_id
    if (
        action.target_scope is None
        or target is None
        or target not in eligible_targets
        or target == actor
        or any(
            work.state in OPEN and (work.user_id == target or work.delegate_id == target)
            for work in participants
        )
    ):
        raise RuntimeConflict("target_human_not_eligible")
    if action.action == "delegate":
        if active.state != "active" or active.delegate_id is not None:
            raise RuntimeConflict("nested_delegation_prohibited")
        replace_work(active, state="delegated", delegate_id=target)
        return transition("in_progress", "delegate", "task.delegated", target=target)
    if action.action == "transfer":
        replace_work(active, state="closed")
        participants.append(
            TaskParticipant(
                id=uuid4(), user_id=target, placement=active.placement, order=len(participants)
            )
        )
        return transition("assigned", "assign", "task.transferred", target=target)
    if action.action == "add_participant":
        if action.placement is None:
            raise RuntimeConflict("participant_placement_required")
        if action.placement == "before":
            if any(
                work.placement == "original" and work.state == "completed" for work in participants
            ):
                raise RuntimeConflict("cannot_insert_before_completed_work")
            participants = [
                work.model_copy(update={"state": "waiting"})
                if work.placement == "original" and work.state == "active"
                else work
                for work in participants
            ]
        participants.append(
            TaskParticipant(
                id=uuid4(),
                user_id=target,
                placement=action.placement,
                state="waiting" if action.placement == "after" else "active",
                order=len(participants),
            )
        )
        return transition("in_progress", "none", "task.participant_added", target=target)
    raise RuntimeConflict("task_action_not_available")
