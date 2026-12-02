"""Files the browser may upload: only attachments of the same conversation and owner."""

from __future__ import annotations

from uuid import UUID

import psycopg


class AttachmentFiles:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def fetch(
        self, conversation: UUID, owner: UUID, attachment: str
    ) -> tuple[str, str, bytes] | None:
        try:
            identity = UUID(attachment)
        except ValueError:
            return None
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT f.name, f.media_type, f.content"
                " FROM platform_content.conversation_attachment a"
                " JOIN platform_content.file f ON f.id = a.file_id"
                " LEFT JOIN platform_content.attachment_removal r ON r.attachment_id = a.id"
                " WHERE a.id = %s AND a.conversation_id = %s AND a.owner_id = %s"
                " AND r.attachment_id IS NULL AND NOT f.disabled",
                (identity, conversation, owner),
            ).fetchone()
        return None if row is None else (str(row[0]), str(row[1]), bytes(row[2]))

    def exists(self, conversation: UUID, owner: UUID, attachment: str) -> bool:
        return self.fetch(conversation, owner, attachment) is not None
