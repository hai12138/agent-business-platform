from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from agent_platform_api.business.domain import Definition

from .failures import RuntimeFailure

DiagnosticScope = Literal["workflow_observation", "task_observation", "timer_execution"]


class RuntimeDiagnostic(Definition):
    id: UUID
    instance_id: UUID
    scope: DiagnosticScope
    revision: int
    failure: RuntimeFailure | None
    event_id: UUID
    created_at: datetime


class RuntimeDiagnosticRepository(Protocol):
    def current(self, instance_id: UUID) -> tuple[RuntimeDiagnostic, ...]: ...
    def history(self, instance_id: UUID) -> tuple[RuntimeDiagnostic, ...]: ...
    def record(
        self,
        instance_id: UUID,
        scope: DiagnosticScope,
        failure: RuntimeFailure | None,
        *,
        trace_id: UUID,
    ) -> RuntimeDiagnostic | None: ...
