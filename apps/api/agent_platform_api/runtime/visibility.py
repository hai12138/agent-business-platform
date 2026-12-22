"""Which fields and events of an instance a person sees (CR-APPROVER-VISIBILITY-20261222).

Pure functions over a blueprint and the instance's tasks. A node always shows what was filled
before it, read-only, unless the field is marked `restricted` to named nodes."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from uuid import UUID

from agent_platform_api.business.domain import Blueprint, UiField

from .domain import FieldValue
from .tasks import HumanTask

OPEN_STATES = frozenset({"unclaimed", "assigned", "in_progress", "intervention_required"})


@dataclass(frozen=True)
class OwnVisibility:
    """What an `own_nodes` reader sees of one instance."""

    field_ids: frozenset[UUID]
    node_ids: frozenset[str]


def editable_ids(blueprint: Blueprint, node_id: str) -> frozenset[UUID]:
    tasks = blueprint.runtime_definition.human_tasks if blueprint.runtime_definition else ()
    return frozenset(f for t in tasks if t.node_id == node_id for f in t.editable_field_ids)


def start_field_ids(blueprint: Blueprint) -> frozenset[UUID]:
    """Fields no human task edits: only the start form can have filled them."""
    tasks = blueprint.runtime_definition.human_tasks if blueprint.runtime_definition else ()
    anywhere = {f for t in tasks for f in t.editable_field_ids}
    return frozenset(f.id for f in blueprint.fields if f.id not in anywhere)


def upstream_nodes(task: HumanTask, tasks: Iterable[HumanTask]) -> frozenset[str]:
    """Nodes of tasks completed before this task was created."""
    return frozenset(other.node_id for other in tasks if _upstream(task, other))


def _upstream(task: HumanTask, other: HumanTask) -> bool:
    return (
        other.id != task.id and other.state == "completed" and other.updated_at <= task.created_at
    )


def _worked(task: HumanTask) -> bool:
    return task.state == "completed" or any(p.state == "completed" for p in task.participants)


def filled_ids(
    blueprint: Blueprint, values: Mapping[str, FieldValue], written_nodes: Iterable[str]
) -> frozenset[UUID]:
    """Fields holding a value that none of `written_nodes` may have written. The start form accepts
    every field, so such a value was filled at start or at an earlier node."""
    written: set[UUID] = set()
    for node in written_nodes:
        written |= editable_ids(blueprint, node)
    return frozenset(
        f.id
        for f in blueprint.fields
        if f.id not in written and values.get(str(f.id)) not in (None, "")
    )


def filled_before(
    blueprint: Blueprint,
    task: HumanTask,
    tasks: Iterable[HumanTask],
    values: Mapping[str, FieldValue],
) -> frozenset[UUID]:
    """What was filled before the task: the start fields, what upstream nodes edit, and every value
    no node outside the upstream can have written (a finished task cannot tell such a later value
    apart from a start value, so it stays hidden)."""
    tasks = tuple(tasks)
    fields = set(start_field_ids(blueprint))
    for node in upstream_nodes(task, tasks):
        fields |= editable_ids(blueprint, node)
    later = (
        other.node_id
        for other in tasks
        if other.id != task.id and not _upstream(task, other) and _worked(other)
    )
    return frozenset(fields) | filled_ids(blueprint, values, later)


def shown_at(
    blueprint: Blueprint,
    task: HumanTask,
    tasks: Iterable[HumanTask],
    values: Mapping[str, FieldValue],
) -> frozenset[UUID]:
    """The fields the task's node shows: its own, those named for it and what came before it."""
    tasks = tuple(tasks)
    own = editable_ids(blueprint, task.node_id)
    before = filled_before(blueprint, task, tasks, values)
    ui = {entry.field_id: entry for entry in blueprint.ui_fields}
    shown: set[UUID] = set()
    for field in blueprint.fields:
        entry: UiField | None = ui.get(field.id)
        if entry is not None and not entry.visible:
            continue
        named = entry is None or not entry.node_ids or task.node_id in entry.node_ids
        restricted = entry is not None and entry.restricted
        if named or field.id in own or (field.id in before and not restricted):
            shown.add(field.id)
    return frozenset(shown)


def related_tasks(user: UUID, tasks: Iterable[HumanTask]) -> tuple[HumanTask, ...]:
    """Tasks the user actually handled, plus open tasks they are a candidate of."""
    related: list[HumanTask] = []
    for task in tasks:
        handled = any(user in (p.user_id, p.delegate_id) for p in task.participants)
        candidate = task.state in OPEN_STATES and user in task.candidate_ids
        if handled or candidate:
            related.append(task)
    return tuple(related)


def own_visibility(
    blueprint: Blueprint,
    user: UUID,
    *,
    applicant: bool,
    tasks: Iterable[HumanTask],
    values: Mapping[str, FieldValue],
) -> OwnVisibility:
    tasks = tuple(tasks)
    fields: set[UUID] = set()
    if applicant:
        # What they filled at start, restricted fields included.
        hidden = {ui.field_id for ui in blueprint.ui_fields if not ui.visible}
        worked = (task.node_id for task in tasks if _worked(task))
        fields |= (start_field_ids(blueprint) | filled_ids(blueprint, values, worked)) - hidden
    nodes: set[str] = set()
    for task in related_tasks(user, tasks):
        fields |= shown_at(blueprint, task, tasks, values)
        nodes.add(task.node_id)
        nodes |= upstream_nodes(task, tasks)
    return OwnVisibility(frozenset(fields), frozenset(nodes))
