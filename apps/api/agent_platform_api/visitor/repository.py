"""Visitor records, the per-tenant system visitor user and the visitor/conversation mapping."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from agent_platform_api.persistence.connection import platform_connection


class PostgresVisitorRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def system_user(self, tenant: UUID) -> UUID:
        """The tenant's system visitor platform user, created on first use. It has no identity
        binding (it cannot authenticate), no grant and no profile; listings exclude it."""
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT platform_user_id FROM platform_visitor.system_users WHERE tenant_id = %s",
                (tenant,),
            ).fetchone()
            if row is not None:
                user: UUID = row[0]
                return user
            created = uuid4()
            now = datetime.now(UTC)
            connection.execute(
                "INSERT INTO platform_identity.platform_users (id, status, created_at, updated_at) "
                "VALUES (%s, 'enabled', %s, %s)",
                (created, now, now),
            )
            inserted = connection.execute(
                "INSERT INTO platform_visitor.system_users (tenant_id, platform_user_id) "
                "VALUES (%s, %s) ON CONFLICT (tenant_id) DO NOTHING RETURNING platform_user_id",
                (tenant, created),
            ).fetchone()
            if inserted is not None:
                return created
            connection.execute(
                "DELETE FROM platform_identity.platform_users WHERE id = %s", (created,)
            )
            winner = connection.execute(
                "SELECT platform_user_id FROM platform_visitor.system_users WHERE tenant_id = %s",
                (tenant,),
            ).fetchone()
            assert winner is not None
            existing: UUID = winner[0]
            return existing

    def system_user_tenant(self, user: UUID) -> UUID | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT tenant_id FROM platform_visitor.system_users WHERE platform_user_id = %s",
                (user,),
            ).fetchone()
        return None if row is None else row[0]

    def touch(self, visitor: UUID, tenant: UUID, ip_hash: str) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_visitor.visitors (id, tenant_id, ip_hash) "
                "VALUES (%s, %s, %s) "
                "ON CONFLICT (id) DO UPDATE SET last_seen_at = now(), ip_hash = EXCLUDED.ip_hash "
                "WHERE platform_visitor.visitors.tenant_id = EXCLUDED.tenant_id",
                (visitor, tenant, ip_hash),
            )

    def link_conversation(self, visitor: UUID, conversation: UUID, link: UUID) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_visitor.conversations (visitor_id, conversation_id, link_id) "
                "VALUES (%s, %s, %s)",
                (visitor, conversation, link),
            )

    def link_for_turn(self, turn: UUID) -> UUID | None:
        """The public link a stored turn's conversation was opened through; None for people."""
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT m.link_id FROM platform_visitor.conversations m "
                "JOIN platform_conversation.turns t ON t.conversation_id = m.conversation_id "
                "WHERE t.id = %s",
                (turn,),
            ).fetchone()
        return None if row is None else row[0]

    def owns(self, visitor: UUID, conversation: UUID, link: UUID) -> bool:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT 1 FROM platform_visitor.conversations "
                "WHERE visitor_id = %s AND conversation_id = %s AND link_id = %s",
                (visitor, conversation, link),
            ).fetchone()
        return row is not None

    def purge(self, now: datetime | None = None) -> dict[str, int]:
        """Deletes visitor conversations and records older than the retention period."""
        from .retention import RETENTION_DAYS, purge_expired

        cutoff = (now or datetime.now(UTC)) - timedelta(days=RETENTION_DAYS)
        with platform_connection(self._dsn) as connection:
            return purge_expired(connection, cutoff)
