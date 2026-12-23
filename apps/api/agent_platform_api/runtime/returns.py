"""Why a task is back (CR-RETURN-REASON-20261223): the rejection or return that created it."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from agent_platform_api.business.domain import Blueprint

from .tasks import HumanTask

RETURNING_ACTIONS = ("reject", "return")


@dataclass(frozen=True)
class ReturnCommand:
    """One succeeded reject or return command of an instance."""

    task_id: UUID
    action: str
    event_type: str
    outcome: str | None
    comment: str
    actor_id: UUID
    at: datetime


@dataclass(frozen=True)
class Returned:
    """The task that sent the work back and its reject/return commands, oldest first."""

    source: HumanTask
    completing: ReturnCommand
    commands: tuple[ReturnCommand, ...]


def returned_from(
    blueprint: Blueprint,
    task: HumanTask,
    tasks: Iterable[HumanTask],
    commands: Iterable[ReturnCommand],
) -> Returned | None:
    """None unless `task` is the first task at its node created by a rejection or return: the
    action names its node, or names no human node and nothing else finished in between."""
    tasks = tuple(tasks)
    ordered = sorted(commands, key=lambda command: command.at)
    definitions = {
        definition.node_id: definition
        for definition in (
            blueprint.runtime_definition.human_tasks if blueprint.runtime_definition else ()
        )
    }
    completed = [
        other
        for other in tasks
        if other.id != task.id
        and other.state == "completed"
        and other.updated_at <= task.created_at
    ]
    latest = max(completed, key=lambda other: other.updated_at, default=None)
    found: Returned | None = None
    for source in sorted(completed, key=lambda other: other.updated_at):
        own = tuple(command for command in ordered if command.task_id == source.id)
        completing = next((c for c in reversed(own) if c.event_type == "task.completed"), None)
        if completing is None or completing.action not in RETURNING_ACTIONS:
            continue
        if any(
            other.id != task.id
            and other.node_id == task.node_id
            and source.updated_at <= other.created_at < task.created_at
            for other in tasks
        ):
            continue
        definition = definitions.get(source.node_id)
        target = next(
            (
                action.target_node_id
                for action in (definition.actions if definition else ())
                if action.action == completing.action
            ),
            None,
        )
        leads_here = target == task.node_id or (
            (target is None or target not in definitions) and source == latest
        )
        if leads_here:
            found = Returned(source, completing, own)
    return found
