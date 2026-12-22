from typing import cast
from uuid import UUID

from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.instance_attachment_repository import (
    PostgresInstanceAttachmentRepository,
)
from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_repository import PostgresTaskRepository
from agent_platform_api.runtime.authorization import RuntimeAuthorization
from agent_platform_api.runtime.domain import BusinessInstance, RuntimeNotFound
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.tasks import HumanTask
from agent_platform_api.runtime.visibility import own_visibility

from .domain import ContentError, FileRecord, digest
from .instance_attachments import (
    AttachFile,
    AttachmentPage,
    AttachmentReceipt,
    AttachmentRecord,
    RemoveAttachment,
)
from .service import ContentService


class InstanceAttachmentService:
    def __init__(
        self,
        repository: PostgresInstanceAttachmentRepository,
        content: ContentService,
        runtime: RuntimeService,
    ) -> None:
        if (
            repository.dsn != content.repository.dsn
            or not isinstance(runtime.repository, PostgresRuntimeRepository)
            or runtime.repository._dsn != repository.dsn
            or not isinstance(runtime.versions, PostgresBusinessRepository)
            or runtime.versions._dsn != repository.dsn
        ):
            raise ValueError("attachment_cross_database_forbidden")
        self.repository, self.content, self.runtime = repository, content, runtime
        access = content.access
        self.authorization = RuntimeAuthorization(
            access.repository,
            access.directory,
            access.authorization,
            runtime=runtime.repository,
            environment=runtime.binding.environment,
        )

    def context(
        self,
        identity: UUID,
        actor: Subject,
        trace: UUID,
        expected: int | None = None,
        action: str = "read",
    ) -> BusinessInstance:
        if actor.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        try:
            value = self.runtime.repository.instance(identity)
            deployment = self.runtime.repository.deployment(value.deployment_id)
        except RuntimeNotFound as error:
            raise ContentError("attachment_context_not_found", 404) from error
        if (
            deployment.environment != "TEST"
            or deployment.business_id != value.business_id
            or deployment.version_id != value.version_id
        ):
            raise ContentError("attachment_source_conflict")
        self.authorization.require_instance_read(actor, value, trace)
        access = self.content.access
        snapshot = access.repository.policy_snapshot()
        repository = cast(PostgresRuntimeRepository, self.runtime.repository)
        handlers = repository.instance_participants(value.id)
        candidates_of = getattr(repository, "instance_open_candidates", None)
        extra = set(candidates_of(value.id)) if candidates_of is not None else set()
        readers = tuple(sorted(set(handlers) | extra))
        for required in dict.fromkeys(("read", action)):
            decision = access.authorization.authorize(
                AuthorizationContext(
                    access.directory.principal(actor),
                    required,
                    ResourceFacts(
                        "business_attachment",
                        PermissionDomain.BUSINESS,
                        value.id,
                        environment="TEST",
                        business_id=value.business_id,
                        business_version_id=value.version_id,
                        owner=Subject(value.applicant_id, SubjectKind.HUMAN),
                        participant_ids=readers if required == "read" else handlers,
                    ),
                ),
                snapshot.policies,
                policy_version=snapshot.version,
                trace_id=str(trace),
            )
            access.repository.append_audit(decision)
            if not snapshot.initialized or not decision.allowed:
                raise AccessDeniedError(decision)
        if expected is not None and (
            value.workflow_state in ("completed", "cancelled") or value.revision != expected
        ):
            raise ContentError("attachment_context_conflict")
        return value

    def _require_visible(
        self, instance: BusinessInstance, record: AttachmentRecord, actor: Subject
    ) -> None:
        """own_nodes callers see attachments they uploaded or on fields of nodes they handled."""
        if record.creator_id == actor.id or self.authorization.holds_all_tenants(actor):
            return
        people = PostgresRuntimePeople(self.repository.dsn)
        if people.field_scope(instance.business_id, actor.id, instance.version_id) != "own_nodes":
            return
        blueprint = self.runtime.versions.version(
            instance.business_id, instance.version_id
        ).blueprint
        task_store = PostgresTaskRepository(self.repository.dsn)
        found: list[HumanTask] = []
        while True:
            page = task_store.list_tasks(
                instance_id=instance.id, after_id=found[-1].id if found else None
            )
            found.extend(page)
            if len(page) < 100:
                break
        tasks = tuple(found)
        visible = own_visibility(
            blueprint, actor.id, applicant=instance.applicant_id == actor.id, tasks=tasks
        ).field_ids
        if record.purpose not in {f.name for f in blueprint.fields if f.id in visible}:
            raise AccessDeniedError()

    def file(self, identity: UUID, actor: Subject, trace: UUID) -> FileRecord:
        value = self.content.file(identity, actor, trace)
        if value.disabled or value.environment != "TEST":
            raise ContentError("attachment_file_unavailable")
        return value

    def get(self, instance: UUID, identity: UUID, actor: Subject, trace: UUID) -> AttachmentRecord:
        with self.content.repository.transaction():
            context = self.context(instance, actor, trace)
            record = self.repository.get(instance, identity)
            file = self.file(record.file_id, actor, trace)
            if (
                record.business_id != context.business_id
                or record.business_version_id != context.version_id
                or record.business_hash
                != self.runtime.repository.deployment(context.deployment_id).snapshot_hash
                or record.file_sha256 != file.sha256
            ):
                raise ContentError("attachment_source_conflict")
            self._require_visible(context, record, actor)
            return record.model_copy(
                update={
                    "file_name": file.name,
                    "media_type": file.media_type,
                    "byte_length": file.byte_length,
                }
            )

    def page(
        self, instance: UUID, actor: Subject, trace: UUID, limit: int, offset: int
    ) -> AttachmentPage:
        if not 1 <= limit <= 100 or offset < 0:
            raise ContentError("invalid_attachment_page", 422)
        with self.content.repository.transaction():
            self.context(instance, actor, trace)
            ids = self.repository.ids(instance, limit + 1, offset)
            records = []
            for identity in ids[:limit]:
                try:
                    records.append(self.get(instance, identity, actor, trace))
                except (ContentError, AccessDeniedError):
                    continue
            return AttachmentPage(
                items=tuple(records), next_offset=offset + limit if len(ids) > limit else None
            )

    def download(self, instance: UUID, identity: UUID, actor: Subject, trace: UUID) -> bytes:
        return self.download_file(instance, identity, actor, trace)[1]

    def download_file(
        self, instance: UUID, identity: UUID, actor: Subject, trace: UUID
    ) -> tuple[FileRecord, bytes]:
        with self.content.repository.transaction():
            record = self.get(instance, identity, actor, trace)
            if record.state != "attached":
                raise ContentError("attachment_removed")
            return self.content.download(record.file_id, actor, trace)

    def receipt(
        self, instance: UUID, operation: str, key: UUID, actor: Subject, trace: UUID
    ) -> AttachmentReceipt:
        with self.content.repository.transaction():
            self.context(
                instance, actor, trace, action="attach" if operation == "attach" else "detach"
            )
            value = self.repository.receipt(actor.id, instance, operation, key)
            if value is None:
                raise ContentError("attachment_receipt_not_found", 404)
            record = self.get(instance, value.attachment_id, actor, trace)
            if operation == "remove" and record.creator_id != actor.id:
                raise AccessDeniedError()
            return value

    def attach(
        self, instance: UUID, body: AttachFile, actor: Subject, trace: UUID
    ) -> AttachmentReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            context = self.context(
                instance, actor, trace, body.expected_instance_revision, "attach"
            )
            file = self.file(body.file_id, actor, trace)
            request_digest = digest(body.model_dump(mode="json"))
            old = self.repository.receipt(
                actor.id, instance, "attach", body.idempotency_key, request_digest
            )
            if old:
                self.get(instance, old.attachment_id, actor, trace)
                return old
            record = self.repository.existing(instance, file.id)
            if record:
                if record.state != "attached" or record.purpose != body.purpose:
                    raise ContentError("attachment_existing_conflict")
                event = self.repository.creation_event(record.id)
            else:
                if len(self.repository.ids(instance, 101, 0)) >= 100:
                    raise ContentError("attachment_context_capacity", 413)
                record, event = self.repository.attach(
                    context,
                    file,
                    body.purpose,
                    trace,
                    actor.id,
                    self.runtime.repository.deployment(context.deployment_id).snapshot_hash,
                )
            return self.repository.save_receipt(
                actor.id, record, "attach", body.idempotency_key, request_digest, event
            )

    def attach_for_action(
        self,
        instance: UUID,
        file_id: UUID,
        purpose: str,
        actor: Subject,
        trace: UUID,
        *,
        identity: UUID | None = None,
    ) -> AttachmentRecord:
        """Trusted attach inside a confirmed conversation action's transaction.

        Same instance-read and business_attachment read+attach decisions, audit and rules as
        `attach`; only the expected-revision check is skipped because the action owns it.
        """
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            context = self.context(instance, actor, trace, None, "attach")
            file = self.file(file_id, actor, trace)
            record = self.repository.existing(instance, file.id)
            if record:
                if record.state != "attached" or record.purpose != purpose:
                    raise ContentError("attachment_existing_conflict")
                return record
            if len(self.repository.ids(instance, 101, 0)) >= 100:
                raise ContentError("attachment_context_capacity", 413)
            record, _event = self.repository.attach(
                context,
                file,
                purpose,
                trace,
                actor.id,
                self.runtime.repository.deployment(context.deployment_id).snapshot_hash,
                identity,
            )
            return record

    def remove(
        self,
        instance: UUID,
        identity: UUID,
        body: RemoveAttachment,
        actor: Subject,
        trace: UUID,
    ) -> AttachmentReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            context = self.context(
                instance, actor, trace, body.expected_instance_revision, "detach"
            )
            record = self.get(instance, identity, actor, trace)
            if record.creator_id != actor.id:
                raise AccessDeniedError()
            blueprint = self.runtime.versions.version(
                context.business_id, context.version_id
            ).blueprint
            if any(
                field.field_type == "file" and context.fields.get(str(field.id)) == str(identity)
                for field in blueprint.fields
            ):
                raise ContentError("attachment_referenced_by_field")
            request_digest = digest(
                {"attachment_id": str(identity), **body.model_dump(mode="json")}
            )
            old = self.repository.receipt(
                actor.id, instance, "remove", body.idempotency_key, request_digest
            )
            if old:
                return old
            if record.revision != body.expected_revision or record.state != "attached":
                raise ContentError("attachment_revision_conflict")
            event = self.repository.remove(record, trace)
            removed = self.repository.get(instance, identity)
            return self.repository.save_receipt(
                actor.id, removed, "remove", body.idempotency_key, request_digest, event
            )
