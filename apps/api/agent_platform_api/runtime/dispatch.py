from uuid import UUID

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError

from .authorization import RuntimeAuthorization
from .domain import CommandReceipt
from .engine import WorkflowEnginePort
from .repository import RuntimeRepository


class RuntimeDispatcher:
    """Single-attempt durable dispatch, outside an HTTP request transaction.

    A committed dispatching receipt precedes any engine write. A crash leaves that evidence;
    another worker never repeats the write. The security latch orders revocation with dispatch.
    """

    def __init__(
        self,
        repository: RuntimeRepository,
        engine: WorkflowEnginePort,
        authorization: RuntimeAuthorization,
    ) -> None:
        self.repository, self.engine, self.authorization = repository, engine, authorization

    def dispatch(self, command_id: UUID) -> CommandReceipt:
        self.repository.require_dispatch_boundary()
        with self.repository.transaction():
            receipt = self.repository.receipt(command_id)
            if receipt.state != "pending":
                return receipt
            try:
                self._authorize(receipt)
            except AccessDeniedError:
                return self.repository.advance(receipt, "failed", error_code="access_denied")
            receipt = self.repository.advance(receipt, "dispatching")
        # Never move this REST operation inside the enqueue transaction.
        with self.repository.transaction():
            try:
                self._authorize(receipt)
            except AccessDeniedError:
                return self.repository.advance(receipt, "failed", error_code="access_denied")
            if receipt.kind == "start":
                return self._start(receipt)
            deployment = self.repository.deployment(receipt.target_id)
            result = self.engine.deploy(deployment.artifact, str(receipt.trace_id))
            if result.error:
                return self.repository.advance(
                    receipt,
                    "outcome_unknown" if result.error.outcome_unknown else "failed",
                    error_code=result.error.code,
                )
            if len(result.records) != 1:
                return self.repository.advance(
                    receipt, "outcome_unknown", error_code="deployment_mismatch"
                )
            external_id = result.records[0].id
            definitions = self.engine.definitions(external_id, str(receipt.trace_id))
            if definitions.error or len(definitions.records) != 1:
                return self.repository.advance(
                    receipt, "outcome_unknown", error_code="definition_unverified"
                )
            definition = definitions.records[0]
            if definition.deployment_id != external_id or definition.key != deployment.process_key:
                return self.repository.advance(
                    receipt, "outcome_unknown", error_code="deployment_mismatch"
                )
            return self.repository.advance(
                receipt, "succeeded", deployment_id=external_id, definition_id=definition.id
            )

    def _authorize(self, receipt: CommandReceipt) -> None:
        subject = Subject(receipt.actor_id, SubjectKind.HUMAN)
        if receipt.kind == "deploy":
            self.authorization.require_deployment(subject, receipt.business_id, receipt.trace_id)
        else:
            instance = self.repository.instance(receipt.target_id)
            self.authorization.require_start(
                subject, self.repository.deployment(instance.deployment_id), receipt.trace_id
            )

    def _start(self, receipt: CommandReceipt) -> CommandReceipt:
        instance = self.repository.instance(receipt.target_id)
        result = self.engine.start(instance.definition_id, str(instance.id), str(receipt.trace_id))
        if result.error:
            return self.repository.advance(
                receipt,
                "outcome_unknown" if result.error.outcome_unknown else "failed",
                error_code=result.error.code,
            )
        if len(result.records) != 1:
            return self.repository.advance(
                receipt, "outcome_unknown", error_code="instance_mismatch"
            )
        record = result.records[0]
        if record.definition_id != instance.definition_id or record.ended is None:
            return self.repository.advance(
                receipt, "outcome_unknown", error_code="instance_mismatch"
            )
        return self.repository.advance(
            receipt, "succeeded", process_instance_id=record.id, ended=record.ended
        )
