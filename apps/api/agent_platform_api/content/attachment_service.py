from uuid import UUID

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.attachment_repository import PostgresAttachmentRepository
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository

from .attachments import (
    AttachFile,
    AttachmentPage,
    AttachmentReceipt,
    AttachmentRecord,
    RemoveAttachment,
)
from .domain import ContentError, FileRecord, digest
from .service import ContentService


class AttachmentService:
    def __init__(
        self,
        repository: PostgresAttachmentRepository,
        content: ContentService,
        conversations: ConversationService,
    ) -> None:
        if (
            repository.dsn != content.repository.dsn
            or not isinstance(conversations.repository, PostgresConversationRepository)
            or conversations.repository._dsn != repository.dsn
        ):
            raise ValueError("attachment_cross_database_forbidden")
        self.repository, self.content, self.conversations = repository, content, conversations

    def context(
        self, identity: UUID, actor: Subject, trace: UUID, expected: int | None = None
    ) -> Conversation:
        value = self.conversations.get(identity, subject=actor, trace_id=trace)
        if expected is not None and (value.status != "active" or value.revision != expected):
            raise ContentError("attachment_context_conflict")
        return value

    def file(self, identity: UUID, actor: Subject, trace: UUID) -> FileRecord:
        value = self.content.file(identity, actor, trace)
        if value.disabled or value.environment != "TEST":
            raise ContentError("attachment_file_unavailable")
        return value

    def get(
        self, conversation: UUID, identity: UUID, actor: Subject, trace: UUID
    ) -> AttachmentRecord:
        with self.content.repository.transaction():
            context = self.context(conversation, actor, trace)
            record = self.repository.get(conversation, identity)
            file = self.file(record.file_id, actor, trace)
            if (
                record.owner_id != actor.id
                or record.agent_version_id != context.agent_version_id
                or record.agent_hash != context.agent_hash
                or record.file_sha256 != file.sha256
            ):
                raise ContentError("attachment_source_conflict")
            return record.model_copy(
                update={
                    "file_name": file.name,
                    "media_type": file.media_type,
                    "byte_length": file.byte_length,
                }
            )

    def page(
        self, conversation: UUID, actor: Subject, trace: UUID, limit: int, offset: int
    ) -> AttachmentPage:
        if not 1 <= limit <= 100 or offset < 0:
            raise ContentError("invalid_attachment_page", 422)
        with self.content.repository.transaction():
            self.context(conversation, actor, trace)
            ids = self.repository.ids(conversation, limit + 1, offset)
            records = []
            for identity in ids[:limit]:
                try:
                    records.append(self.get(conversation, identity, actor, trace))
                except (ContentError, AccessDeniedError):
                    continue
            return AttachmentPage(
                items=tuple(records), next_offset=offset + limit if len(ids) > limit else None
            )

    def download(self, conversation: UUID, identity: UUID, actor: Subject, trace: UUID) -> bytes:
        return self.download_file(conversation, identity, actor, trace)[1]

    def download_file(
        self, conversation: UUID, identity: UUID, actor: Subject, trace: UUID
    ) -> tuple[FileRecord, bytes]:
        with self.content.repository.transaction():
            record = self.get(conversation, identity, actor, trace)
            if record.state != "attached":
                raise ContentError("attachment_removed")
            return self.content.download(record.file_id, actor, trace)

    def receipt(
        self, conversation: UUID, operation: str, key: UUID, actor: Subject, trace: UUID
    ) -> AttachmentReceipt:
        with self.content.repository.transaction():
            self.context(conversation, actor, trace)
            value = self.repository.receipt(actor.id, conversation, operation, key)
            if value is None:
                raise ContentError("attachment_receipt_not_found", 404)
            self.get(conversation, value.attachment_id, actor, trace)
            return value

    def attach(
        self, conversation: UUID, body: AttachFile, actor: Subject, trace: UUID
    ) -> AttachmentReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            context = self.context(conversation, actor, trace, body.expected_conversation_revision)
            file = self.file(body.file_id, actor, trace)
            request_digest = digest(body.model_dump(mode="json"))
            old = self.repository.receipt(
                actor.id, conversation, "attach", body.idempotency_key, request_digest
            )
            if old:
                self.get(conversation, old.attachment_id, actor, trace)
                return old
            record = self.repository.existing(conversation, file.id)
            if record:
                if record.state != "attached" or record.purpose != body.purpose:
                    raise ContentError("attachment_existing_conflict")
                event = self.repository.creation_event(record.id)
            else:
                if len(self.repository.ids(conversation, 101, 0)) >= 100:
                    raise ContentError("attachment_context_capacity", 413)
                record, event = self.repository.attach(context, file, body.purpose, trace)
            return self.repository.save_receipt(
                actor.id, record, "attach", body.idempotency_key, request_digest, event
            )

    def remove(
        self,
        conversation: UUID,
        identity: UUID,
        body: RemoveAttachment,
        actor: Subject,
        trace: UUID,
    ) -> AttachmentReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            self.context(conversation, actor, trace, body.expected_conversation_revision)
            record = self.get(conversation, identity, actor, trace)
            request_digest = digest(
                {"attachment_id": str(identity), **body.model_dump(mode="json")}
            )
            old = self.repository.receipt(
                actor.id, conversation, "remove", body.idempotency_key, request_digest
            )
            if old:
                return old
            if record.revision != body.expected_revision or record.state != "attached":
                raise ContentError("attachment_revision_conflict")
            event = self.repository.remove(record, trace)
            removed = self.repository.get(conversation, identity)
            return self.repository.save_receipt(
                actor.id, removed, "remove", body.idempotency_key, request_digest, event
            )
