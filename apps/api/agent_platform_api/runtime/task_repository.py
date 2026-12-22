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


class RuntimePeople(Protocol):
    def principals(self, assignment: TaskAssignment) -> tuple[PrincipalFacts, ...]: ...
