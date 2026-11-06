from uuid import UUID

from agent_platform_api.authorization.errors import AccessDeniedError

from .admission import DispatchAdmissionPort, require_admission
from .domain import CommandReceipt, RuntimeConflict, RuntimeValidationError
from .engine import EngineActionRecord, EngineActionResult, TaskActionEnginePort
from .task_action_service import TaskActionService
from .task_commands import TaskCommand


class TaskDispatcher:
    """Durable single-attempt external actions and read-only recovery, never HTTP-side writes."""

    def __init__(
        self,
        service: TaskActionService,
        engine: TaskActionEnginePort,
        *,
        admission: DispatchAdmissionPort | None = None,
    ) -> None:
        self.service, self.engine = service, engine
        self.admission = admission
        self.commands, self.runtime = service.commands, service.human.runtime
        self._after_id: UUID | None = None

    def dispatch(self, command_id: UUID) -> CommandReceipt:
        self.runtime.require_dispatch_boundary()
        with self.commands.transaction():
            receipt = self.runtime.receipt(command_id)
            if receipt.kind != "task" or receipt.state != "pending":
                return receipt
            self.service.resolve_command(receipt)
            try:
                require_admission(self.runtime.admission(receipt.id), receipt, self.admission)
                self.service.revalidate(receipt)
            except (AccessDeniedError, RuntimeConflict, RuntimeValidationError):
                return self.commands.advance(receipt, "failed", error_code="current_action_denied")
            receipt = self.commands.advance(receipt, "dispatching")
        with self.commands.transaction():
            self.service.resolve_command(receipt)
            try:
                require_admission(self.runtime.admission(receipt.id), receipt, self.admission)
                self.service.revalidate(receipt)
            except (AccessDeniedError, RuntimeConflict, RuntimeValidationError):
                return self.commands.advance(receipt, "failed", error_code="current_action_denied")
            command = self.service.resolve_command(receipt)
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
            record = observed.records[0]
            if command.engine_action == "claim" and (
                record.assignee is not None or record.owner is not None
            ):
                return self.commands.advance(
                    receipt, "failed", error_code="engine_task_already_claimed"
                )
            if command.engine_action == "resolve":
                owner = next(
                    (
                        p.user_id
                        for p in command.before.participants
                        if p.state == "delegated" and p.delegate_id == receipt.actor_id
                    ),
                    None,
                )
                if (
                    record.delegation_state != "pending"
                    or record.assignee != str(receipt.actor_id)
                    or record.owner != str(owner)
                ):
                    return self.commands.advance(
                        receipt, "failed", error_code="engine_delegation_mismatch"
                    )
            if record.delegation_state == "pending" and command.engine_action not in (
                "resolve",
                "cancel",
            ):
                return self.commands.advance(
                    receipt, "failed", error_code="engine_delegation_pending"
                )
            if command.engine_action == "none":
                return self.commands.advance(receipt, "succeeded")
            result = self.execute(command, receipt)
            if result is None:
                return self.commands.advance(receipt, "failed", error_code="task_effect_not_ready")
            if result.error:
                return self.commands.advance(
                    receipt,
                    "outcome_unknown" if result.error.outcome_unknown else "failed",
                    error_code=result.error.code,
                )
            return self.commands.advance(receipt, "succeeded")

    def execute(self, command: TaskCommand, receipt: CommandReceipt) -> EngineActionResult | None:
        task, trace, identifier = (
            command.before.engine_task_id,
            str(receipt.trace_id),
            str(receipt.id),
        )
        target = str(command.engine_user_id) if command.engine_user_id is not None else None
        if command.engine_action == "complete" and command.outcome is not None:
            return self.engine.complete_task(
                task,
                command.outcome,
                "platform_command_" + command.before.id.hex,
                identifier,
                trace,
            )
        if command.engine_action == "claim" and target:
            return self.engine.claim_task(task, target, trace)
        if command.engine_action == "release":
            return self.engine.release_task(task, identifier, trace)
        if command.engine_action == "assign" and target:
            return self.engine.assign_task(task, target, identifier, trace)
        if command.engine_action == "delegate" and target:
            return self.engine.delegate_task(task, str(receipt.actor_id), target, identifier, trace)
        if command.engine_action == "resolve":
            return self.engine.resolve_task(task, trace)
        if command.engine_action == "cancel":
            instance = self.runtime.instance(command.instance_id)
            if instance.process_instance_id is not None:
                return self.engine.cancel_instance(instance.process_instance_id, identifier, trace)
        return None

    def reconcile(self, command_id: UUID) -> CommandReceipt:
        self.runtime.require_dispatch_boundary()
        with self.commands.transaction():
            receipt = self.runtime.receipt(command_id)
            if receipt.kind != "task" or receipt.state not in ("dispatching", "outcome_unknown"):
                return receipt
            command = self.service.resolve_command(receipt)
            if command.engine_action == "cancel":
                instance = self.runtime.instance(command.instance_id)
                if instance.process_instance_id is None:
                    return receipt
                observed = self.engine.instance(
                    instance.process_instance_id, str(receipt.trace_id), history=True
                )
                if observed.error or len(observed.records) != 1:
                    return receipt
                record = observed.records[0]
                if (
                    record.id != instance.process_instance_id
                    or record.definition_id != instance.definition_id
                    or record.business_key != str(instance.id)
                    or record.ended is not True
                    or record.delete_reason != "platform-command:" + str(receipt.id)
                ):
                    return receipt
                return self.commands.advance(receipt, "succeeded")
            if command.engine_action != "complete":
                return self.reconcile_management(receipt, command)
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

    def reconcile_management(self, receipt: CommandReceipt, command: TaskCommand) -> CommandReceipt:
        observed = self.engine.read_task(command.before.engine_task_id, str(receipt.trace_id))
        if observed.error or len(observed.records) != 1:
            return receipt
        record = observed.records[0]
        if not self.matches(command, record) or record.ended is True:
            return receipt
        target = str(command.engine_user_id) if command.engine_user_id is not None else None
        marker = record.command_id == str(receipt.id)
        verified = False
        if command.engine_action == "claim":
            verified = (
                target is not None
                and record.assignee == target
                and record.owner is None
                and record.delegation_state is None
            )
        elif command.engine_action == "release":
            verified = (
                marker
                and record.assignee is None
                and record.owner is None
                and record.delegation_state is None
            )
        elif command.engine_action == "assign":
            verified = (
                marker
                and target is not None
                and record.assignee == target
                and record.owner is None
                and record.delegation_state is None
            )
        elif command.engine_action == "delegate":
            verified = (
                marker
                and target is not None
                and record.assignee == target
                and record.owner == str(receipt.actor_id)
                and record.delegation_state == "pending"
            )
        elif command.engine_action == "resolve":
            owner = next(
                (
                    p.user_id
                    for p in command.before.participants
                    if p.state == "delegated" and p.delegate_id == receipt.actor_id
                ),
                None,
            )
            verified = (
                owner is not None
                and record.owner == str(owner)
                and record.assignee == str(owner)
                and record.delegation_state == "resolved"
            )
        elif command.engine_action == "none":
            if record.delegation_state == "pending":
                return receipt
            try:
                # This branch commits a local effect, unlike read-only external reconciliation.
                require_admission(self.runtime.admission(receipt.id), receipt, self.admission)
                self.service.revalidate(receipt)
            except (AccessDeniedError, RuntimeConflict, RuntimeValidationError):
                return (
                    self.commands.advance(receipt, "failed", error_code="current_action_denied")
                    if receipt.state == "dispatching"
                    else receipt
                )
            verified = True
        return self.commands.advance(receipt, "succeeded") if verified else receipt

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
        result: list[CommandReceipt] = []
        for receipt in pending:
            if receipt.kind != "task":
                continue
            try:
                result.append(
                    self.dispatch(receipt.id)
                    if receipt.state == "pending"
                    else self.reconcile(receipt.id)
                )
            except RuntimeConflict as error:
                if str(error) != "workflow_environment_mismatch":
                    raise
        self._after_id = pending[-1].id if len(pending) == 100 else None
        return tuple(result)
