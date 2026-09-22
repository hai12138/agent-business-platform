from uuid import UUID, uuid4

from .diagnostics import RuntimeDiagnostic, RuntimeDiagnosticRepository
from .domain import RuntimeConflict, RuntimeValidationError
from .failures import classify_failure
from .observation import RuntimeObserver
from .task_observer import TaskObserver


class RuntimeMonitor:
    """Read-only engine observation with independent, retained platform diagnostics."""

    def __init__(
        self,
        tasks: TaskObserver,
        lifecycle: RuntimeObserver,
        diagnostics: RuntimeDiagnosticRepository,
    ) -> None:
        self.tasks, self.lifecycle, self.diagnostics = tasks, lifecycle, diagnostics

    def synchronize(self, instance_id: UUID) -> tuple[RuntimeDiagnostic, ...]:
        trace = uuid4()
        tasks_verified = True
        try:
            self.tasks.synchronize(instance_id)
        except (RuntimeConflict, RuntimeValidationError) as error:
            tasks_verified = False
            self.diagnostics.record(
                instance_id, "task_observation", classify_failure(str(error)), trace_id=trace
            )
        else:
            self.diagnostics.record(instance_id, "task_observation", None, trace_id=trace)
        summary = self.lifecycle.synchronize(instance_id, allow_effects=tasks_verified)
        if summary.error_code == "timer_execution_failed":
            self.diagnostics.record(
                instance_id, "timer_execution", classify_failure(summary.error_code), trace_id=trace
            )
            self.diagnostics.record(instance_id, "workflow_observation", None, trace_id=trace)
        elif summary.error_code:
            self.diagnostics.record(
                instance_id,
                "workflow_observation",
                classify_failure(summary.error_code),
                trace_id=trace,
            )
        else:
            self.diagnostics.record(instance_id, "workflow_observation", None, trace_id=trace)
            self.diagnostics.record(instance_id, "timer_execution", None, trace_id=trace)
        return self.diagnostics.current(instance_id)
