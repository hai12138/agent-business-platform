import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.business.repository import BusinessRepository
from agent_platform_api.business.version import snapshot_hash

from .compiler import compile_workflow
from .domain import (
    BusinessInstance,
    BusinessStart,
    CommandReceipt,
    RuntimeConflict,
    WorkflowDeployment,
)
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
            raise ValueError("start_source_not_enabled")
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
            known = {str(field.id) for field in version.blueprint.fields}
            if not set(request.fields) <= known:
                raise ValueError("unknown_business_field")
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
