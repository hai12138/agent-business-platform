from contextlib import AbstractContextManager
from typing import Protocol
from uuid import UUID

from agent_platform_api.authorization.domain import PrincipalFacts
from agent_platform_api.business.domain import TaskAssignment

from .tasks import HumanTask


class TaskRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def find_engine_task(self, engine_task_id: str) -> HumanTask | None: ...
    def task(self, task_id: UUID) -> HumanTask: ...
    def list_tasks(
        self,
        *,
        business_id: UUID | None = None,
        instance_id: UUID | None = None,
        after_id: UUID | None = None,
        open_only: bool = False,
    ) -> tuple[HumanTask, ...]: ...
    def store_task(self, task: HumanTask, *, trace_id: UUID) -> None: ...
    def resolve_assignment(
        self, before: HumanTask, after: HumanTask, *, trace_id: UUID
    ) -> None: ...


def all_instance_tasks(tasks: TaskRepository, instance_id: UUID) -> tuple[HumanTask, ...]:
    """Every task of one instance, past the page size of `list_tasks`."""
    found: list[HumanTask] = []
    while True:
        page = tasks.list_tasks(instance_id=instance_id, after_id=found[-1].id if found else None)
        found.extend(page)
        if len(page) < 100:
            return tuple(found)


class RuntimePeople(Protocol):
    def principals(self, assignment: TaskAssignment) -> tuple[PrincipalFacts, ...]: ...
