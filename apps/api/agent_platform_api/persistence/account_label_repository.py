from uuid import UUID

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind

from .connection import platform_connection


class PostgresAccountLabelRepository:
    """Read platform-owned bindings on the authenticated transaction and security latch."""

    def __init__(self, dsn: str, access: AccessApplication) -> None:
        self._dsn, self._access = dsn, access

    def profile_name(self, user_id: UUID) -> str | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """SELECT profile.name
                   FROM platform_identity.human_profiles profile
                   JOIN platform_identity.platform_users human ON human.id = profile.platform_user_id
                   WHERE profile.platform_user_id = %s AND human.status = 'deleted'""",
                (user_id,),
            ).fetchone()
        return row[0] if row is not None and isinstance(row[0], str) else None

    def subject(self, user_id: UUID) -> str | None:
        if not isinstance(user_id, UUID):
            raise ValueError("invalid_account_label_target")
        with platform_connection(self._dsn) as connection:
            environment, issuer = self._access.repository.trust_configuration()
            if not issuer or environment != self._access.environment:
                return None
            rows = connection.execute(
                """SELECT binding.subject
                   FROM platform_identity.identity_bindings binding
                   JOIN platform_identity.identity_providers provider
                        ON provider.id = binding.identity_provider_id
                   JOIN platform_identity.platform_users human
                        ON human.id = binding.platform_user_id
                   WHERE binding.platform_user_id = %s AND provider.issuer = %s
                     AND human.status = 'enabled' AND provider.status = 'enabled'
                     AND binding.status = 'enabled'
                   LIMIT 2""",
                (user_id, issuer),
            ).fetchall()
            if len(rows) != 1 or not isinstance(rows[0][0], str):
                return None
            subject = rows[0][0]
            resolved = self._access.directory.resolve(issuer, subject)
            return subject if resolved == Subject(user_id, SubjectKind.HUMAN) else None
