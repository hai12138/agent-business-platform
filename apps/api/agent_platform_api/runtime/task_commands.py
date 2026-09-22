from contextlib import AbstractContextManager
from typing import Protocol
from uuid import UUID

from agent_platform_api.business.domain import Definition

from .domain import CommandReceipt, FieldValue
from .task_lifecycle import EngineTaskAction
from .tasks import HumanTask, TaskActionRequest


class TaskCommand(Definition):
    id: UUID
    instance_id: UUID
    instance_revision: int
    before: HumanTask
    after: HumanTask
    request: TaskActionRequest
    engine_action: EngineTaskAction
    event_type: str
    outcome: str | None = None
    engine_user_id: UUID | None = None
    fields: dict[str, FieldValue]


class TaskCommandRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def command(self, command_id: UUID) -> TaskCommand: ...
    def participant_origin(self, task_id: UUID, participant_id: UUID) -> str | None: ...
    def reserve(self, receipt: CommandReceipt, command: TaskCommand) -> None: ...
    def advance(
        self, receipt: CommandReceipt, state: str, *, error_code: str | None = None
    ) -> CommandReceipt: ...
