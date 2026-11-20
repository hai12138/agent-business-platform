from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import (
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.runtime.admission import DispatchAdmission, PluginRuntimeAdmission
from agent_platform_api.runtime.domain import (
    BusinessStart,
    CommandReceipt,
    RuntimeConflict,
    RuntimeValidationError,
)
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_action_service import TaskActionService
from agent_platform_api.runtime.tasks import TaskActionRequest

from .action_intents import ActionInput, ActionIntent, ActionIntentRepository, StartActionInput
from .authorization import BusinessCapabilityAuthorization
from .errors import PublicationError
from .publication import BusinessPublicationService, PublicationCandidate


def _action_request_code(error: ValueError) -> str:
    """Surface the named request-contract failure instead of a bare HTTP 422."""
    text = str(error)
    for code in ("action_target_mismatch", "reason_required", "invalid_comment_encoding"):
        if code in text:
            return code
    return "invalid_action_request"


class BusinessCapabilityActions:
    """Explicit candidate TEST commands; no Conversation or end-user invocation bypass."""

    def __init__(
        self,
        repository: ActionIntentRepository,
        publications: BusinessPublicationService,
        tasks: TaskActionService,
        authorization: BusinessCapabilityAuthorization,
        *,
        plugin_admission: PluginRuntimeAdmission | None = None,
    ) -> None:
        self.repository, self.publications, self.tasks, self.authorization = (
            repository,
            publications,
            tasks,
            authorization,
        )
        self.runtime = tasks.human.runtime
        self.plugin_admission = plugin_admission

    def enqueue_test(
        self,
        candidate_id: UUID,
        request: ActionInput,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> ActionIntent:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            previous = self.repository.find(subject.id, request.idempotency_key)
            receipt = self.runtime.receipt(previous.command_id) if previous else None
            candidate = self._validate(candidate_id, request, subject, trace_id, receipt=receipt)
            digest = snapshot_hash(
                {"candidate_id": str(candidate_id), "input": request.model_dump(mode="json")}
            )
            if previous:
                if previous.request_hash != digest:
                    raise RuntimeConflict("idempotency_key_conflict")
                self._s3_read(previous, subject, trace_id)
                return previous
            # Namespace internal S3 idempotency without allowing clients to nominate a command ID.
            key = "bc-test:" + snapshot_hash({"key": request.idempotency_key})
            if isinstance(request, StartActionInput):
                command = RuntimeService(
                    self.runtime, self.tasks.human.versions, plugin_admission=self.plugin_admission
                ).start(
                    BusinessStart(
                        deployment_id=request.deployment_id,
                        source="admin_test",
                        idempotency_key=key,
                        fields=request.fields,
                    ),
                    actor_id=subject.id,
                    trace_id=trace_id,
                )
            else:
                try:
                    action_request = TaskActionRequest.model_validate(
                        {**request.model_dump(exclude={"kind", "task_id"}), "idempotency_key": key}
                    )
                except ValueError as error:
                    raise RuntimeValidationError(_action_request_code(error)) from error
                command = self.tasks.submit(
                    request.task_id,
                    action_request,
                    subject=subject,
                    trace_id=trace_id,
                )
            intent = ActionIntent(
                id=uuid4(),
                candidate_id=candidate.id,
                digest=candidate.digest,
                actor_id=subject.id,
                command_id=command.id,
                input=request,
                request_hash=digest,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
            )
            self.runtime.bind_admission(
                command.id,
                DispatchAdmission(authority="business_capability", reference_id=intent.id),
            )
            self.repository.add(intent)
            return intent

    def read(self, intent_id: UUID, *, subject: Subject, trace_id: UUID) -> CommandReceipt:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            intent = self.repository.get(intent_id)
            if intent.actor_id != subject.id or subject.kind is not SubjectKind.HUMAN:
                raise AccessDeniedError()
            receipt = self.runtime.receipt(intent.command_id)
            self._validate(intent.candidate_id, intent.input, subject, trace_id, receipt=receipt)
            return self._s3_read(intent, subject, trace_id)

    def require(self, admission: DispatchAdmission, receipt: CommandReceipt) -> None:
        """Worker Port: resolve stored intent, never accept actor/authority from a tool payload."""
        try:
            if admission.authority != "business_capability":
                raise AccessDeniedError()
            intent = self.repository.get(admission.reference_id)
            if (intent.command_id, intent.actor_id) != (receipt.id, receipt.actor_id):
                raise AccessDeniedError()
            subject = Subject(intent.actor_id, SubjectKind.HUMAN)
            with event_context(actor_id=subject.id, actor_kind="human", trace_id=receipt.trace_id):
                candidate = self._validate(
                    intent.candidate_id, intent.input, subject, receipt.trace_id, receipt=receipt
                )
            if (
                candidate.digest,
                candidate.mapping.business_id,
                candidate.mapping.business_version_id,
            ) != (intent.digest, receipt.business_id, receipt.version_id):
                raise AccessDeniedError()
        except ValueError as error:
            # Invalid/stale persisted mapping is denial; infrastructure failures are not success.
            raise AccessDeniedError() from error

    def _s3_read(self, intent: ActionIntent, subject: Subject, trace_id: UUID) -> CommandReceipt:
        if isinstance(intent.input, StartActionInput):
            self.tasks.human.authorization.require_start(
                subject, self.runtime.deployment(intent.input.deployment_id), trace_id
            )
            return self.runtime.receipt(intent.command_id)
        return self.tasks.receipt(intent.command_id, subject=subject, trace_id=trace_id)

    def _validate(
        self,
        candidate_id: UUID,
        request: ActionInput,
        subject: Subject,
        trace_id: UUID,
        *,
        receipt: CommandReceipt | None = None,
    ) -> PublicationCandidate:
        service = self.publications
        candidate = service.repository.candidate(candidate_id)
        mapping = candidate.mapping
        service.authority.require_platform(
            subject, "business_publication", "test", mapping.business_version_id, trace_id
        )
        version = service.modeling.version(mapping.business_id, mapping.business_version_id)
        service.require_frozen(version)
        if version.integrity_hash != candidate.business_hash:
            raise PublicationError("authoritative_dependencies_required")
        if candidate.declaration.kind != "Action" or mapping.operation != request.kind:
            raise PublicationError("action_mapping_mismatch")
        if candidate.declaration.output_fields or not set(request.fields) <= {
            str(identifier) for identifier in candidate.declaration.input_fields
        }:
            raise PublicationError("action_field_mapping_required")
        if isinstance(request, StartActionInput):
            deployment = self.runtime.deployment(request.deployment_id)
            business_id, version_id = deployment.business_id, deployment.version_id
            self.tasks.human.authorization.require_start(subject, deployment, trace_id)
            owner: Subject | None = subject
        else:
            task = self.tasks.human.tasks.task(request.task_id)
            if receipt and receipt.kind == "task" and receipt.target_id == request.task_id:
                task = self.tasks.commands.command(receipt.id).before
            instance = self.runtime.instance(task.instance_id)
            business_id, version_id = instance.business_id, instance.version_id
            if task.node_id != mapping.node_id or request.action != mapping.task_action:
                raise PublicationError("action_target_mismatch")
            owners = [
                p.user_id
                for p in task.participants
                if p.placement == "original" and p.state not in ("completed", "closed")
            ]
            owner = Subject(owners[0], SubjectKind.HUMAN) if len(owners) == 1 else None
        if (business_id, version_id) != (mapping.business_id, mapping.business_version_id):
            raise PublicationError("action_target_mismatch")
        self.authorization.require(
            subject,
            candidate.declaration,
            ResourceFacts(
                "business_capability",
                PermissionDomain.BUSINESS,
                candidate.declaration.id,
                environment="TEST",
                business_id=business_id,
                business_version_id=version_id,
                owner=owner,
            ),
            trace_id,
        )
        return candidate
