"""Attachment access for conversation actions and the two fixed session tools."""

import json
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.extraction import extract_document
from agent_platform_api.content.instance_attachment_service import InstanceAttachmentService
from agent_platform_api.content.service import ContentService
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.instance_attachment_repository import (
    PostgresInstanceAttachmentRepository,
)
from agent_platform_api.runtime.service import RuntimeService

from .errors import AgentError
from .session_egress import WITHHELD, QueryResultEgress

READ_CHARS = 20000
READABLE_TYPES = (
    "text/plain",
    "text/markdown",
    "text/html",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
)


class AgentAttachments:
    def __init__(self, dsn: str, content: ContentService, runtime: RuntimeService) -> None:
        self.dsn, self.content, self.runtime = dsn, content, runtime
        self.instances = InstanceAttachmentService(
            PostgresInstanceAttachmentRepository(dsn), content, runtime
        )

    def conversation_file(self, conversation: UUID, owner: UUID, attachment: UUID) -> UUID | None:
        """File of an attached, not removed attachment of this conversation and owner."""
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT a.file_id FROM platform_content.conversation_attachment a "
                "LEFT JOIN platform_content.attachment_removal r ON r.attachment_id=a.id "
                "WHERE a.id=%s AND a.conversation_id=%s AND a.owner_id=%s "
                "AND r.attachment_id IS NULL",
                (attachment, conversation, owner),
            ).fetchone()
        return row[0] if row else None

    def instance_attachment_for_file(self, instance: UUID, file_id: UUID) -> UUID | None:
        """Id of the not removed instance attachment that already holds this file."""
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT a.id FROM platform_content.instance_attachment a "
                "LEFT JOIN platform_content.instance_attachment_removal r "
                "ON r.attachment_id=a.id WHERE a.instance_id=%s AND a.file_id=%s "
                "AND r.attachment_id IS NULL",
                (instance, file_id),
            ).fetchone()
        return row[0] if row else None

    def conversation_attached(self, conversation: UUID, owner: UUID, value: str) -> bool:
        try:
            return self.conversation_file(conversation, owner, UUID(value)) is not None
        except ValueError:
            return False

    def listing(self, conversation: UUID, owner: UUID) -> list[dict[str, Any]]:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                "SELECT a.id,f.name,f.media_type,f.byte_length "
                "FROM platform_content.conversation_attachment a "
                "JOIN platform_content.file f ON f.id=a.file_id "
                "LEFT JOIN platform_content.attachment_removal r ON r.attachment_id=a.id "
                "WHERE a.conversation_id=%s AND a.owner_id=%s AND r.attachment_id IS NULL "
                "AND NOT f.disabled ORDER BY a.created_at,a.id LIMIT 100",
                (conversation, owner),
            ).fetchall()
        return [
            {
                "attachment_id": str(row["id"]),
                "name": row["name"],
                "media_type": row["media_type"],
                "byte_length": row["byte_length"],
            }
            for row in rows
        ]

    def file_name(self, conversation: UUID, owner: UUID, value: str) -> str | None:
        """File name of a conversation attachment of this owner, else of an instance one."""
        try:
            identity = UUID(value)
        except ValueError:
            return None
        with platform_connection(self.dsn) as connection:
            row = (
                connection.execute(
                    "SELECT f.name FROM platform_content.conversation_attachment a "
                    "JOIN platform_content.file f ON f.id=a.file_id "
                    "WHERE a.id=%s AND a.conversation_id=%s AND a.owner_id=%s",
                    (identity, conversation, owner),
                ).fetchone()
                or connection.execute(
                    "SELECT f.name FROM platform_content.instance_attachment a "
                    "JOIN platform_content.file f ON f.id=a.file_id "
                    "WHERE a.id=%s AND a.creator_id=%s",
                    (identity, owner),
                ).fetchone()
            )
        return row[0] if row else None

    def attach_for_action(
        self,
        instance: UUID,
        file_id: UUID,
        purpose: str,
        actor: Subject,
        trace: UUID,
        identity: UUID,
    ) -> UUID:
        return self.instances.attach_for_action(
            instance, file_id, purpose, actor, trace, identity=identity
        ).id

    def read(
        self,
        conversation: UUID,
        subject: Subject,
        trace: UUID,
        policy: ResourceReference,
        egress: QueryResultEgress,
        attachment: str,
        offset: int,
    ) -> dict[str, Any]:
        try:
            identity = UUID(attachment)
        except ValueError:
            raise AgentError("attachment_not_found") from None
        file_id = self.conversation_file(conversation, subject.id, identity)
        try:
            if file_id is not None:
                record, data = self.content.download(file_id, subject, trace)
            else:
                record, data = self._instance_file(subject, trace, policy, egress, identity)
        except ContentError:
            raise AgentError("attachment_not_found") from None
        except _Withheld:
            return {"withheld": True, "reason": WITHHELD}
        if record.media_type not in READABLE_TYPES:
            return {"unsupported": True, "media_type": record.media_type}
        text = extract_document(record, data).text
        end = offset + READ_CHARS
        return {
            "text": text[offset:end],
            "offset": offset,
            "next_offset": end if end < len(text) else None,
            "truncated": end < len(text),
        }

    def _instance_file(
        self,
        subject: Subject,
        trace: UUID,
        policy: ResourceReference,
        egress: QueryResultEgress,
        identity: UUID,
    ) -> tuple[Any, bytes]:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT a.instance_id FROM platform_content.instance_attachment a "
                "LEFT JOIN platform_content.instance_attachment_removal r "
                "ON r.attachment_id=a.id WHERE a.id=%s AND r.attachment_id IS NULL",
                (identity,),
            ).fetchone()
        if row is None:
            raise ContentError("attachment_not_found", 404)
        instance_id = row[0]
        record = self.instances.get(instance_id, identity, subject, trace)
        instance = self.runtime.repository.instance(instance_id)
        blueprint = self.runtime.versions.version(
            instance.business_id, instance.version_id
        ).blueprint
        field = next(
            (
                item
                for item in blueprint.fields
                if item.field_type == "file" and instance.fields.get(str(item.id)) == str(identity)
            ),
            None,
        )
        if field is None or not egress.allows(field, instance.business_id, policy):
            raise _Withheld()
        return self.instances.download_file(instance_id, record.id, subject, trace)


class _Withheld(Exception):
    pass


def attachment_result(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)
