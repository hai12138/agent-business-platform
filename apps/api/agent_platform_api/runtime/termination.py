"""Administrator termination of a stuck TEST instance (CR-PLATFORM-SIMPLIFY-001 5e)."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import Field

from agent_platform_api.agent.authorization import AgentAuthorization
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository

from .domain import CommandReceipt, RuntimeConflict
from .engine import TaskActionEnginePort


class TerminateRequest(Definition):
    expected_revision: int = Field(strict=True, ge=1)
    reason: str = Field(min_length=1, max_length=500)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")


class InstanceTermination:
    def __init__(
        self,
        repository: PostgresRuntimeRepository,
        commands: PostgresTaskCommandRepository,
        authority: AgentAuthorization,
    ) -> None:
        self.repository, self.commands, self.authority = repository, commands, authority

    def request(
        self, instance_id: UUID, body: TerminateRequest, *, subject: Subject, trace_id: UUID
    ) -> CommandReceipt:
        request_hash = snapshot_hash(
            {"kind": "terminate", "instance": str(instance_id), "request": body.model_dump()}
        )
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            self.authority.require_platform(
                subject, "runtime_test_instance", "terminate", instance_id, trace_id
            )
            previous = self.repository.existing(subject.id, body.idempotency_key)
            if previous is not None:
                if previous.request_hash != request_hash:
                    raise RuntimeConflict("idempotency_key_conflict")
                return previous
            instance = self.repository.instance(instance_id)
            deployment = self.repository.deployment(instance.deployment_id)
            if deployment.environment != "TEST":
                raise RuntimeConflict("instance_not_test_environment")
            if instance.workflow_state in ("completed", "cancelled"):
                raise RuntimeConflict("instance_already_ended")
            if instance.workflow_state not in ("running", "intervention_required") or (
                not instance.process_instance_id
            ):
                raise RuntimeConflict("instance_not_terminable")
            if instance.revision != body.expected_revision:
                raise RuntimeConflict("instance_revision_conflict")
            if self.repository.has_pending_instance_command(instance.id):
                raise RuntimeConflict("instance_command_pending")
            now = datetime.now(UTC)
            receipt = CommandReceipt(
                id=uuid4(),
                target_id=instance.id,
                business_id=instance.business_id,
                version_id=instance.version_id,
                actor_id=subject.id,
                kind="terminate",
                key=body.idempotency_key,
                request_hash=request_hash,
                state="pending",
                revision=1,
                trace_id=trace_id,
                created_at=now,
                updated_at=now,
            )
            self.repository.store_receipt(receipt)
            self.repository.append_event(receipt, "instance.terminate_requested")
            return receipt


class InstanceTerminationDispatcher:
    """Same engine cancel and ended-record reconciliation as the task `cancel` action."""

    def __init__(
        self,
        repository: PostgresRuntimeRepository,
        commands: PostgresTaskCommandRepository,
        engine: TaskActionEnginePort,
    ) -> None:
        self.repository, self.commands, self.engine = repository, commands, engine

    def dispatch(self, command_id: UUID) -> CommandReceipt:
        self.repository.require_dispatch_boundary()
        with self.repository.transaction():
            receipt = self.repository.receipt(command_id)
            if receipt.kind != "terminate" or receipt.state != "pending":
                return receipt
            instance = self.repository.instance(receipt.target_id)
            if instance.workflow_state in ("completed", "cancelled") or not (
                instance.process_instance_id
            ):
                return self.repository.advance(
                    receipt, "failed", error_code="instance_already_ended"
                )
            receipt = self.repository.advance(receipt, "dispatching")
        result = self.engine.cancel_instance(
            instance.process_instance_id, str(receipt.id), str(receipt.trace_id)
        )
        with self.repository.transaction():
            if result.error:
                return self.repository.advance(
                    receipt,
                    "outcome_unknown" if result.error.outcome_unknown else "failed",
                    error_code=result.error.code,
                )
            return self.commands.terminate_instance(receipt)

    def reconcile(self, command_id: UUID) -> CommandReceipt:
        self.repository.require_dispatch_boundary()
        with self.repository.transaction():
            receipt = self.repository.receipt(command_id)
            if receipt.kind != "terminate" or receipt.state not in (
                "dispatching",
                "outcome_unknown",
            ):
                return receipt
            instance = self.repository.instance(receipt.target_id)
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
            return self.commands.terminate_instance(receipt)
