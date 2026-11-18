import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.business.plugin_qualification import (
    PluginQualificationPort,
    require_plugin_qualification,
)
from agent_platform_api.business.repository import BusinessRepository
from agent_platform_api.business.version import snapshot_hash

from .admission import DispatchAdmission, PluginRuntimeAdmission
from .compiler import DeploymentNotReady, compile_workflow
from .domain import (
    BusinessInstance,
    BusinessStart,
    CommandReceipt,
    RuntimeConflict,
    RuntimeValidationError,
    WorkflowDeployment,
)
from .environment import WorkflowEnvironment, WorkflowExecutionBinding
from .fields import start_required_ids, validate_fields
from .repository import RuntimeRepository


class RuntimeService:
    """Trusted application seam. Enqueues durable intents; never calls an external engine."""

    def __init__(
        self,
        repository: RuntimeRepository,
        versions: BusinessRepository,
        *,
        plugin_qualification: PluginQualificationPort | None = None,
        plugin_admission: PluginRuntimeAdmission | None = None,
        environment: WorkflowEnvironment = "TEST",
    ) -> None:
        self.repository, self.versions = repository, versions
        self.plugin_qualification, self.plugin_admission = plugin_qualification, plugin_admission
        self.binding = WorkflowExecutionBinding(environment)

    def deploy(
        self, business_id: UUID, version_id: UUID, *, actor_id: UUID, key: str, trace_id: UUID
    ) -> CommandReceipt:
        if not key or len(key) > 160 or any(ord(char) < 32 for char in key):
            raise ValueError("invalid idempotency key")
        request_hash = snapshot_hash(
            {
                "kind": "deploy",
                "business": str(business_id),
                "version": str(version_id),
                "environment": self.binding.environment,
            }
        )
        with self.repository.transaction():
            previous = self.repository.existing(actor_id, key)
            if previous is not None and previous.request_hash != request_hash:
                raise RuntimeConflict("idempotency_key_conflict")
            version = self.versions.version(business_id, version_id)
            try:
                require_plugin_qualification(version.blueprint, self.plugin_qualification)
            except ValueError as error:
                raise DeploymentNotReady("plugin_runtime_qualification_required") from error
            if previous is not None:
                return previous
            deployment_id = uuid4()
            compiled = compile_workflow(
                version.blueprint, "platform_" + deployment_id.hex, self.plugin_qualification
            )
            now = datetime.now(UTC)
            deployment = WorkflowDeployment(
                id=deployment_id,
                business_id=business_id,
                version_id=version_id,
                environment=self.binding.environment,
                snapshot_hash=version.integrity_hash,
                artifact_hash=hashlib.sha256(compiled.xml.encode()).hexdigest(),
                process_key=compiled.process_key,
                artifact=compiled.xml,
                created_at=now,
            )
            receipt = CommandReceipt(
                id=uuid4(),
                target_id=deployment_id,
                business_id=business_id,
                version_id=version_id,
                actor_id=actor_id,
                kind="deploy",
                key=key,
                request_hash=request_hash,
                state="pending",
                revision=1,
                trace_id=trace_id,
                created_at=now,
                updated_at=now,
            )
            self.repository.store_deployment(deployment, receipt)
            return receipt

    def start(self, request: BusinessStart, *, actor_id: UUID, trace_id: UUID) -> CommandReceipt:
        if request.source not in ("api", "admin_test"):
            raise RuntimeValidationError("start_source_not_enabled")
        return self._start(request, actor_id=actor_id, trace_id=trace_id)

    def start_from_conversation(
        self,
        request: BusinessStart,
        *,
        actor_id: UUID,
        trace_id: UUID,
        confirmation_ref: UUID,
        attach_files: Callable[[BusinessInstance], None] | None = None,
    ) -> CommandReceipt:
        """Trusted owning transaction only, never the public start route.

        The owning application must retain its exact stored Human confirmation association
        in this same transaction. The additive database guard rejects standalone/orphaned
        conversation starts; the dispatch binding supplies a second current-authority gate.
        """
        if request.source != "conversation":
            raise RuntimeValidationError("conversation_start_source_required")
        with self.repository.transaction():
            receipt = self._start(
                request, actor_id=actor_id, trace_id=trace_id, attach_files=attach_files
            )
            expected = DispatchAdmission(
                authority="conversation_action", reference_id=confirmation_ref
            )
            existing = self.repository.admission(receipt.id)
            if existing is None:
                self.repository.bind_admission(receipt.id, expected)
            elif existing != expected:
                raise RuntimeConflict("conversation_start_admission_conflict")
            return receipt

    def start_from_trigger(
        self, request: BusinessStart, *, actor_id: UUID, trace_id: UUID, occurrence_id: UUID
    ) -> CommandReceipt:
        """Owning trigger transaction only; deferred SQL requires the exact retained link."""
        if request.source not in ("event", "schedule"):
            raise RuntimeValidationError("trigger_start_source_required")
        with self.repository.transaction():
            receipt = self._start(request, actor_id=actor_id, trace_id=trace_id)
            expected = DispatchAdmission(authority="business_trigger", reference_id=occurrence_id)
            existing = self.repository.admission(receipt.id)
            if existing is None:
                self.repository.bind_admission(receipt.id, expected)
            elif existing != expected:
                raise RuntimeConflict("trigger_start_admission_conflict")
            return receipt

    def _start(
        self,
        request: BusinessStart,
        *,
        actor_id: UUID,
        trace_id: UUID,
        attach_files: Callable[[BusinessInstance], None] | None = None,
    ) -> CommandReceipt:
        if request.source not in ("api", "admin_test", "conversation", "event", "schedule"):
            raise RuntimeValidationError("start_source_not_enabled")
        request_hash = snapshot_hash({"kind": "start", "request": request.model_dump(mode="json")})
        with self.repository.transaction():
            deployment = self.repository.deployment(request.deployment_id)
            self.binding.require_deployment(deployment)
            version = self.versions.version(deployment.business_id, deployment.version_id)
            if deployment.id != request.deployment_id or (
                version.integrity_hash != deployment.snapshot_hash
            ):
                raise RuntimeConflict("workflow_snapshot_mismatch")
            if version.blueprint.schema_version == "5":
                if self.plugin_admission is None:
                    raise RuntimeConflict("plugin_runtime_activation_required")
                try:
                    self.plugin_admission.admit(deployment, start=True)
                except ValueError as error:
                    raise RuntimeConflict("plugin_runtime_activation_required") from error
            previous = self.repository.existing(actor_id, request.idempotency_key)
            if previous:
                if previous.request_hash != request_hash:
                    raise RuntimeConflict("idempotency_key_conflict")
                return previous
            deployment = self.repository.deployment(request.deployment_id)
            if not deployment.definition_id or not deployment.engine_deployment_id:
                raise RuntimeConflict("deployment_unavailable")
            version = self.versions.version(deployment.business_id, deployment.version_id)
            initial = [status.id for status in version.blueprint.statuses if status.initial]
            if len(initial) != 1:
                raise ValueError("initial_business_status_required")
            # With an attach callback (confirmed conversation action) file values are only
            # format-checked here; they are attached below and fully checked on the instance.
            validate_fields(
                version.blueprint.fields,
                request.fields,
                required_ids=start_required_ids(version.blueprint),
                attachments=(lambda _value: True) if attach_files is not None else None,
            )
            now = datetime.now(UTC)
            instance = BusinessInstance(
                id=uuid4(),
                business_id=deployment.business_id,
                version_id=deployment.version_id,
                deployment_id=deployment.id,
                definition_id=deployment.definition_id,
                applicant_id=actor_id,
                source=request.source,
                fields=request.fields,
                business_status_id=initial[0],
                workflow_state="starting",
                integration_status="pending",
                revision=1,
                created_at=now,
                updated_at=now,
            )
            receipt = CommandReceipt(
                id=uuid4(),
                target_id=instance.id,
                business_id=instance.business_id,
                version_id=instance.version_id,
                actor_id=actor_id,
                kind="start",
                key=request.idempotency_key,
                request_hash=request_hash,
                state="pending",
                revision=1,
                trace_id=trace_id,
                created_at=now,
                updated_at=now,
            )
            self.repository.store_instance(instance, receipt)
            if attach_files is not None:
                attach_files(instance)
                attached = getattr(self.repository, "instance_attachment_attached", None)
                validate_fields(
                    version.blueprint.fields,
                    request.fields,
                    required_ids=start_required_ids(version.blueprint),
                    attachments=lambda value: bool(attached and attached(instance.id, UUID(value))),
                )
            return receipt
