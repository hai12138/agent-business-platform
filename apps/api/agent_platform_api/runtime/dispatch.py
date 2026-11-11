from uuid import UUID

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError

from .admission import DispatchAdmissionPort, PluginRuntimeAdmission, require_admission
from .authorization import RuntimeAuthorization
from .domain import CommandReceipt, RuntimeConflict
from .engine import WorkflowEnginePort
from .environment import WorkflowEnvironment, WorkflowExecutionBinding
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
        *,
        admission: DispatchAdmissionPort | None = None,
        plugin_admission: PluginRuntimeAdmission | None = None,
        environment: WorkflowEnvironment = "TEST",
    ) -> None:
        self.repository, self.engine, self.authorization = repository, engine, authorization
        self.admission = admission
        self.plugin_admission = plugin_admission
        self.binding = WorkflowExecutionBinding(environment)
        self._after_id: UUID | None = None

    def dispatch(self, command_id: UUID) -> CommandReceipt:
        self.repository.require_dispatch_boundary()
        with self.repository.transaction():
            receipt = self.repository.receipt(command_id)
            if receipt.kind in ("task", "terminate") or receipt.state != "pending":
                return receipt
            self.binding.command(receipt, self.repository)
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

    def run_once(self) -> tuple[CommandReceipt, ...]:
        self.repository.require_dispatch_boundary()
        commands = self.repository.pending_commands(after_id=self._after_id)
        result: list[CommandReceipt] = []
        for command in commands:
            try:
                result.append(
                    self.dispatch(command.id)
                    if command.state == "pending"
                    else self.reconcile(command.id)
                )
            except RuntimeConflict as error:
                if str(error) != "workflow_environment_mismatch":
                    raise
                # Another environment's worker owns this command; retain it untouched.
        self._after_id = commands[-1].id if len(commands) == 100 else None
        return tuple(result)

    def _authorize(self, receipt: CommandReceipt) -> None:
        deployment = self.binding.command(receipt, self.repository)
        require_admission(self.repository.admission(receipt.id), receipt, self.admission)
        version = self.repository.version(receipt.business_id, receipt.version_id)
        if version.blueprint.schema_version == "5":
            if self.plugin_admission is None:
                raise AccessDeniedError()
            target = (
                receipt.target_id
                if receipt.kind == "deploy"
                else self.repository.instance(receipt.target_id).deployment_id
            )
            try:
                self.plugin_admission.admit(
                    self.repository.deployment(target), start=receipt.kind == "start"
                )
            except ValueError as error:
                raise AccessDeniedError() from error
        subject = Subject(receipt.actor_id, SubjectKind.HUMAN)
        if receipt.kind == "deploy":
            self.authorization.require_deployment(
                subject, deployment.business_id, receipt.trace_id,
                environment=deployment.environment,
            )
        else:
            instance = self.repository.instance(receipt.target_id)
            self.authorization.require_start(
                subject, self.repository.deployment(instance.deployment_id), receipt.trace_id
            )

    def reconcile(self, command_id: UUID) -> CommandReceipt:
        """Worker-only fact observation. No external writes or replay of revoked actions."""
        self.repository.require_dispatch_boundary()
        with self.repository.transaction():
            receipt = self.repository.receipt(command_id)
            if receipt.kind in ("task", "terminate") or receipt.state not in (
                "dispatching",
                "outcome_unknown",
            ):
                return receipt
            self.binding.command(receipt, self.repository)
            if receipt.kind == "start":
                instance = self.repository.instance(receipt.target_id)
                observed = self.engine.find_instances(
                    instance.definition_id, str(instance.id), str(receipt.trace_id)
                )
                if observed.error or len(observed.records) != 1:
                    return receipt
                match = observed.records[0]
                if (
                    not match.id
                    or match.definition_id != instance.definition_id
                    or match.business_key != str(instance.id)
                    or match.ended is None
                ):
                    return receipt
                return self.repository.advance(
                    receipt, "succeeded", process_instance_id=match.id, ended=match.ended
                )
            deployment = self.repository.deployment(receipt.target_id)
            observed = self.engine.find_definitions(deployment.process_key, str(receipt.trace_id))
            if observed.error or len(observed.records) != 1:
                return receipt
            record = observed.records[0]
            if record.key != deployment.process_key or not record.deployment_id:
                return receipt
            return self.repository.advance(
                receipt, "succeeded", deployment_id=record.deployment_id, definition_id=record.id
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
        if (
            not record.id
            or record.definition_id != instance.definition_id
            or record.business_key != str(instance.id)
            or record.ended is None
        ):
            return self.repository.advance(
                receipt, "outcome_unknown", error_code="instance_mismatch"
            )
        return self.repository.advance(
            receipt, "succeeded", process_instance_id=record.id, ended=record.ended
        )
