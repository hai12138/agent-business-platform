import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.business.repository import BusinessRepository
from agent_platform_api.business.version import snapshot_hash

from .admission import DispatchAdmission
from .compiler import compile_workflow
from .domain import (
    BusinessInstance,
    BusinessStart,
    CommandReceipt,
    RuntimeConflict,
    RuntimeValidationError,
    WorkflowDeployment,
)
from .fields import validate_fields
from .repository import RuntimeRepository


class RuntimeService:
    """Trusted application seam. Enqueues durable intents; never calls an external engine."""

    def __init__(self, repository: RuntimeRepository, versions: BusinessRepository) -> None:
        self.repository, self.versions = repository, versions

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
                "environment": "TEST",
            }
        )
        with self.repository.transaction():
            previous = self.repository.existing(actor_id, key)
            if previous is not None:
                if previous.request_hash != request_hash:
                    raise RuntimeConflict("idempotency_key_conflict")
                return previous
            version = self.versions.version(business_id, version_id)
            deployment_id = uuid4()
            compiled = compile_workflow(version.blueprint, "platform_" + deployment_id.hex)
            now = datetime.now(UTC)
            deployment = WorkflowDeployment(
                id=deployment_id,
                business_id=business_id,
                version_id=version_id,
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
    ) -> CommandReceipt:
        """Trusted owning transaction only, never the public start route.

        The owning application must retain its exact stored Human confirmation association
        in this same transaction. The additive database guard rejects standalone/orphaned
        conversation starts; the dispatch binding supplies a second current-authority gate.
        """
        if request.source != "conversation":
            raise RuntimeValidationError("conversation_start_source_required")
        with self.repository.transaction():
            receipt = self._start(request, actor_id=actor_id, trace_id=trace_id)
            expected = DispatchAdmission(
                authority="conversation_action", reference_id=confirmation_ref
            )
            existing = self.repository.admission(receipt.id)
            if existing is None:
                self.repository.bind_admission(receipt.id, expected)
            elif existing != expected:
                raise RuntimeConflict("conversation_start_admission_conflict")
            return receipt

    def _start(self, request: BusinessStart, *, actor_id: UUID, trace_id: UUID) -> CommandReceipt:
        if request.source not in ("api", "admin_test", "conversation"):
            raise RuntimeValidationError("start_source_not_enabled")
        request_hash = snapshot_hash({"kind": "start", "request": request.model_dump(mode="json")})
        with self.repository.transaction():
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
            validate_fields(version.blueprint.fields, request.fields)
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
            return receipt
