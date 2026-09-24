from contextlib import AbstractContextManager
from datetime import datetime
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition
from agent_platform_api.runtime.domain import FieldValue
from agent_platform_api.runtime.tasks import TaskActionRequest


class StartActionInput(Definition):
    kind: Literal["start"] = "start"
    deployment_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    confirmed: Literal[True]
    fields: dict[str, FieldValue] = Field(default_factory=dict, max_length=200)


class TaskActionInput(TaskActionRequest):
    kind: Literal["task_action"] = "task_action"
    task_id: UUID


type ActionInput = Annotated[StartActionInput | TaskActionInput, Field(discriminator="kind")]


class ActionIntent(Definition):
    id: UUID
    candidate_id: UUID
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    actor_id: UUID
    command_id: UUID
    mode: Literal["candidate_test"] = "candidate_test"
    input: ActionInput
    request_hash: str = Field(pattern="^[a-f0-9]{64}$")
    trace_id: UUID
    created_at: datetime


class ActionIntentRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, identifier: UUID) -> ActionIntent: ...
    def find(self, actor_id: UUID, key: str) -> ActionIntent | None: ...
    def add(self, intent: ActionIntent) -> None: ...
