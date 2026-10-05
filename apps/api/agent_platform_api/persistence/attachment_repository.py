from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.agent.conversation_domain import Conversation
from agent_platform_api.content.attachments import AttachmentReceipt, AttachmentRecord
from agent_platform_api.content.domain import ContentError, FileRecord

from .connection import platform_connection
from .migrations import MIGRATION_ROOT


class AttachmentMigrationRunner:
    def __init__(self, dsn: str, root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, root

    def up(self) -> None:
        self._apply("up")

    def down(self) -> None:
        self._apply("down")

    def _apply(self, direction: Literal["up", "down"]) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / f"0056_conversation_attachments.{direction}.sql").read_text(
                    encoding="utf-8"
                )
            )


class PostgresAttachmentRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def get(self, conversation: UUID, identity: UUID) -> AttachmentRecord:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT a.id,a.conversation_id,a.owner_id,a.agent_version_id,a.agent_hash,"
                "a.file_id,a.file_sha256,a.purpose,a.created_at,r.removed_at,"
                "CASE WHEN r.attachment_id IS NULL THEN 1 ELSE 2 END AS revision,"
                "CASE WHEN r.attachment_id IS NULL THEN 'attached' ELSE 'removed' END AS state "
                "FROM platform_content.conversation_attachment a "
                "LEFT JOIN platform_content.attachment_removal r ON r.attachment_id=a.id "
                "WHERE a.conversation_id=%s AND a.id=%s",
                (conversation, identity),
            ).fetchone()
            if row is None:
                raise ContentError("attachment_not_found", 404)
            return AttachmentRecord.model_validate(row)

    def ids(self, conversation: UUID, limit: int, offset: int) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT id FROM platform_content.conversation_attachment "
                "WHERE conversation_id=%s ORDER BY created_at,id LIMIT %s OFFSET %s",
                (conversation, limit, offset),
            ).fetchall()
            return tuple(UUID(str(row[0])) for row in rows)

    def existing(self, conversation: UUID, file: UUID) -> AttachmentRecord | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT id FROM platform_content.conversation_attachment "
                "WHERE conversation_id=%s AND file_id=%s",
                (conversation, file),
            ).fetchone()
            return self.get(conversation, UUID(str(row[0]))) if row else None

    def receipt(
        self,
        actor: UUID,
        conversation: UUID,
        operation: str,
        key: UUID,
        request_digest: str | None = None,
    ) -> AttachmentReceipt | None:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT idempotency_key,operation,conversation_id,attachment_id,"
                "accepted_revision,event_id,created_at,request_digest "
                "FROM platform_content.attachment_receipt WHERE actor_id=%s "
                "AND conversation_id=%s AND operation=%s AND idempotency_key=%s",
                (actor, conversation, operation, key),
            ).fetchone()
            if row is None:
                return None
            if request_digest is not None and row["request_digest"] != request_digest:
                raise ContentError("attachment_idempotency_conflict")
            row.pop("request_digest")
            return AttachmentReceipt.model_validate(row)

    def event(
        self, conversation: UUID, attachment: UUID, actor: UUID, trace: UUID, operation: str
    ) -> UUID:
        identity = uuid4()
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.attachment_outbox(id,payload) VALUES (%s,%s)",
                (
                    identity,
                    Jsonb(
                        dict(
                            schema="attachment.v1",
                            id=str(identity),
                            conversation_id=str(conversation),
                            attachment_id=str(attachment),
                            actor_id=str(actor),
                            trace_id=str(trace),
                            operation=operation,
                        )
                    ),
                ),
            )
        return identity

    def attach(
        self, conversation: Conversation, file: FileRecord, purpose: str, trace: UUID
    ) -> tuple[AttachmentRecord, UUID]:
        identity = uuid4()
        event = self.event(conversation.id, identity, conversation.owner_id, trace, "attached")
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.conversation_attachment "
                "(id,conversation_id,owner_id,agent_version_id,agent_hash,file_id,file_sha256,"
                "purpose,event_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    identity,
                    conversation.id,
                    conversation.owner_id,
                    conversation.agent_version_id,
                    conversation.agent_hash,
                    file.id,
                    file.sha256,
                    purpose,
                    event,
                ),
            )
        return self.get(conversation.id, identity), event

    def remove(self, record: AttachmentRecord, trace: UUID) -> UUID:
        event = self.event(record.conversation_id, record.id, record.owner_id, trace, "removed")
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.attachment_removal "
                "(attachment_id,conversation_id,owner_id,event_id) VALUES (%s,%s,%s,%s)",
                (record.id, record.conversation_id, record.owner_id, event),
            )
        return event

    def save_receipt(
        self,
        actor: UUID,
        record: AttachmentRecord,
        operation: str,
        key: UUID,
        request_digest: str,
        event: UUID,
    ) -> AttachmentReceipt:
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.attachment_receipt "
                "(actor_id,conversation_id,operation,idempotency_key,attachment_id,"
                "accepted_revision,request_digest,event_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    actor,
                    record.conversation_id,
                    operation,
                    key,
                    record.id,
                    record.revision,
                    request_digest,
                    event,
                ),
            )
        saved = self.receipt(actor, record.conversation_id, operation, key)
        assert saved is not None
        return saved

    def creation_event(self, identity: UUID) -> UUID:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT event_id FROM platform_content.conversation_attachment WHERE id=%s",
                (identity,),
            ).fetchone()
            assert row is not None
            return UUID(str(row[0]))
