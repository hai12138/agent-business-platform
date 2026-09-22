from uuid import UUID

from agent_platform_api.authorization.errors import AccessDeniedError

from .domain import CommandReceipt, RuntimeConflict, RuntimeValidationError
from .engine import EngineActionRecord, TaskActionEnginePort
from .task_action_service import TaskActionService
from .task_commands import TaskCommand


class TaskDispatcher:
    """Durable single-attempt external actions and read-only recovery, never HTTP-side writes."""

    def __init__(self, service: TaskActionService, engine: TaskActionEnginePort) -> None:
        self.service, self.engine = service, engine
        self.commands, self.runtime = service.commands, service.human.runtime
        self._after_id: UUID | None = None

    def dispatch(self, command_id: UUID) -> CommandReceipt:
        self.runtime.require_dispatch_boundary()
        with self.commands.transaction():
            receipt = self.runtime.receipt(command_id)
            if receipt.kind != "task" or receipt.state != "pending":
                return receipt
            try:
                self.service.revalidate(receipt)
            except (AccessDeniedError, RuntimeConflict, RuntimeValidationError):
                return self.commands.advance(receipt, "failed", error_code="current_action_denied")
            receipt = self.commands.advance(receipt, "dispatching")
        with self.commands.transaction():
            try:
                self.service.revalidate(receipt)
            except (AccessDeniedError, RuntimeConflict, RuntimeValidationError):
                return self.commands.advance(receipt, "failed", error_code="current_action_denied")
            command = self.commands.command(receipt.id)
            observed = self.engine.read_task(command.before.engine_task_id, str(receipt.trace_id))
            if (
                observed.error
                or len(observed.records) != 1
                or not self.matches(command, observed.records[0])
            ):
                return self.commands.advance(
                    receipt, "failed", error_code="task_engine_fact_unverified"
                )
            if observed.records[0].ended is True:
                return self.commands.advance(receipt, "failed", error_code="task_already_ended")
            if command.engine_action == "none":
                return self.commands.advance(receipt, "succeeded")
            if command.engine_action != "complete" or command.outcome is None:
                return self.commands.advance(receipt, "failed", error_code="task_effect_not_ready")
            result = self.engine.complete_task(
                command.before.engine_task_id,
                command.outcome,
                "platform_command_" + command.before.id.hex,
                str(receipt.id),
                str(receipt.trace_id),
            )
            if result.error:
                return self.commands.advance(
                    receipt,
                    "outcome_unknown" if result.error.outcome_unknown else "failed",
                    error_code=result.error.code,
                )
            return self.commands.advance(receipt, "succeeded")

    def reconcile(self, command_id: UUID) -> CommandReceipt:
        self.runtime.require_dispatch_boundary()
        with self.commands.transaction():
            receipt = self.runtime.receipt(command_id)
            if receipt.kind != "task" or receipt.state not in ("dispatching", "outcome_unknown"):
                return receipt
            command = self.commands.command(receipt.id)
            if command.engine_action != "complete":
                return receipt
            history = self.engine.read_task(
                command.before.engine_task_id, str(receipt.trace_id), history=True
            )
            if (
                history.error
                or len(history.records) != 1
                or not self.matches(command, history.records[0])
                or history.records[0].ended is not True
            ):
                return receipt
            instance = self.runtime.instance(command.instance_id)
            if instance.process_instance_id is None:
                return receipt
            evidence = self.engine.completion_marker(
                instance.process_instance_id,
                "platform_command_" + command.before.id.hex,
                str(receipt.trace_id),
            )
            if evidence.error or len(evidence.records) != 1:
                return receipt
            marker = evidence.records[0]
            if marker.instance_id != instance.process_instance_id or marker.command_id != str(
                receipt.id
            ):
                return receipt
            return self.commands.advance(receipt, "succeeded")

    def matches(self, command: TaskCommand, record: EngineActionRecord) -> bool:
        instance = self.runtime.instance(command.instance_id)
        return (
            record.id == command.before.engine_task_id
            and record.definition_id == instance.definition_id
            and record.instance_id == instance.process_instance_id
            and record.node_id == command.before.node_id
        )

    def run_once(self) -> tuple[CommandReceipt, ...]:
        self.runtime.require_dispatch_boundary()
        pending = self.runtime.pending_commands(after_id=self._after_id)
        result = tuple(
            self.dispatch(r.id) if r.state == "pending" else self.reconcile(r.id)
            for r in pending
            if r.kind == "task"
        )
        self._after_id = pending[-1].id if len(pending) == 100 else None
        return result
