from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.content.domain import ContentError, FileRecord
from agent_platform_api.content.instance_attachments import AttachmentReceipt, AttachmentRecord
from agent_platform_api.runtime.domain import BusinessInstance

from .connection import platform_connection
from .migrations import MIGRATION_ROOT


class InstanceAttachmentMigrationRunner:
    def __init__(self, dsn: str, root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, root

    def up(self) -> None:
        self._apply("up")

    def down(self) -> None:
        self._apply("down")

    def _apply(self, direction: Literal["up", "down"]) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / f"0057_instance_attachments.{direction}.sql").read_text(
                    encoding="utf-8"
                )
            )


class PostgresInstanceAttachmentRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def get(self, instance: UUID, identity: UUID) -> AttachmentRecord:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT a.id,a.instance_id,a.creator_id,a.business_id,"
                "a.business_version_id,a.business_hash,"
                "a.file_id,a.file_sha256,a.purpose,a.created_at,r.removed_at,"
                "CASE WHEN r.attachment_id IS NULL THEN 1 ELSE 2 END AS revision,"
                "CASE WHEN r.attachment_id IS NULL THEN 'attached' ELSE 'removed' END AS state "
                "FROM platform_content.instance_attachment a "
                "LEFT JOIN platform_content.instance_attachment_removal r ON r.attachment_id=a.id "
                "WHERE a.instance_id=%s AND a.id=%s",
                (instance, identity),
            ).fetchone()
            if row is None:
                raise ContentError("attachment_not_found", 404)
            return AttachmentRecord.model_validate(row)

    def ids(self, instance: UUID, limit: int, offset: int) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT id FROM platform_content.instance_attachment "
                "WHERE instance_id=%s ORDER BY created_at,id LIMIT %s OFFSET %s",
                (instance, limit, offset),
            ).fetchall()
            return tuple(UUID(str(row[0])) for row in rows)

    def existing(self, instance: UUID, file: UUID) -> AttachmentRecord | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT id FROM platform_content.instance_attachment "
                "WHERE instance_id=%s AND file_id=%s",
                (instance, file),
            ).fetchone()
            return self.get(instance, UUID(str(row[0]))) if row else None

    def receipt(
        self,
        actor: UUID,
        instance: UUID,
        operation: str,
        key: UUID,
        request_digest: str | None = None,
    ) -> AttachmentReceipt | None:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT idempotency_key,operation,instance_id,attachment_id,"
                "accepted_revision,event_id,created_at,request_digest "
                "FROM platform_content.instance_attachment_receipt WHERE actor_id=%s "
                "AND instance_id=%s AND operation=%s AND idempotency_key=%s",
                (actor, instance, operation, key),
            ).fetchone()
            if row is None:
                return None
            if request_digest is not None and row["request_digest"] != request_digest:
                raise ContentError("attachment_idempotency_conflict")
            row.pop("request_digest")
            return AttachmentReceipt.model_validate(row)

    def event(
        self, instance: UUID, attachment: UUID, actor: UUID, trace: UUID, operation: str
    ) -> UUID:
        identity = uuid4()
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.instance_attachment_outbox(id,payload) "
                "VALUES (%s,%s)",
                (
                    identity,
                    Jsonb(
                        dict(
                            schema="instance_attachment.v1",
                            id=str(identity),
                            instance_id=str(instance),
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
        self,
        instance: BusinessInstance,
        file: FileRecord,
        purpose: str,
        trace: UUID,
        actor: UUID,
        business_hash: str,
        identity: UUID | None = None,
    ) -> tuple[AttachmentRecord, UUID]:
        identity = identity or uuid4()
        event = self.event(instance.id, identity, actor, trace, "attached")
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.instance_attachment "
                "(id,instance_id,creator_id,business_id,business_version_id,business_hash,file_id,file_sha256,"
                "purpose,event_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    identity,
                    instance.id,
                    actor,
                    instance.business_id,
                    instance.version_id,
                    business_hash,
                    file.id,
                    file.sha256,
                    purpose,
                    event,
                ),
            )
        return self.get(instance.id, identity), event

    def remove(self, record: AttachmentRecord, trace: UUID) -> UUID:
        event = self.event(record.instance_id, record.id, record.creator_id, trace, "removed")
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.instance_attachment_removal "
                "(attachment_id,instance_id,creator_id,event_id) VALUES (%s,%s,%s,%s)",
                (record.id, record.instance_id, record.creator_id, event),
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
                "INSERT INTO platform_content.instance_attachment_receipt "
                "(actor_id,instance_id,operation,idempotency_key,attachment_id,"
                "accepted_revision,request_digest,event_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    actor,
                    record.instance_id,
                    operation,
                    key,
                    record.id,
                    record.revision,
                    request_digest,
                    event,
                ),
            )
        saved = self.receipt(actor, record.instance_id, operation, key)
        assert saved is not None
        return saved

    def creation_event(self, identity: UUID) -> UUID:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT event_id FROM platform_content.instance_attachment WHERE id=%s",
                (identity,),
            ).fetchone()
            assert row is not None
            return UUID(str(row[0]))
