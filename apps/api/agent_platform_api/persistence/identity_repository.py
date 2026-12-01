from __future__ import annotations

from datetime import datetime
from typing import NoReturn
from uuid import UUID

from psycopg import errors

from agent_platform_api.authorization.tenancy import creation_tenant
from agent_platform_api.identity.domain import (
    BindingStatus,
    IdentityBinding,
    IdentityProvider,
    LifecycleStatus,
    PlatformUser,
    ServiceIdentity,
)
from agent_platform_api.identity.errors import IdentityConflictError, IdentityNotFoundError

from .connection import platform_connection


class PostgresIdentityRepository:
    """Psycopg adapter restricted to the platform-owned identity schema."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def add_provider(self, provider: IdentityProvider) -> IdentityProvider:
        try:
            with platform_connection(self._dsn, exclusive=True) as connection:
                connection.execute(
                    """
                    INSERT INTO platform_identity.identity_providers
                        (id, name, issuer, status, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        provider.id,
                        provider.name,
                        provider.issuer,
                        provider.status.value,
                        provider.created_at,
                        provider.updated_at,
                    ),
                )
        except errors.UniqueViolation:
            self._raise_conflict("identity provider issuer already exists")
        return provider

    def add_platform_user(self, user: PlatformUser) -> PlatformUser:
        with platform_connection(self._dsn, exclusive=True) as connection:
            connection.execute(
                """
                INSERT INTO platform_identity.platform_users
                    (id, status, created_at, updated_at)
                VALUES (%s, %s, %s, %s)
                """,
                (user.id, user.status.value, user.created_at, user.updated_at),
            )
        return user

    def get_platform_user(self, platform_user_id: UUID) -> PlatformUser | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT id, status, created_at, updated_at
                FROM platform_identity.platform_users
                WHERE id = %s
                """,
                (platform_user_id,),
            ).fetchone()
        if row is None:
            return None
        return PlatformUser(
            id=_uuid(row[0]),
            status=LifecycleStatus(_string(row[1])),
            created_at=_datetime(row[2]),
            updated_at=_datetime(row[3]),
        )

    def update_platform_user(self, user: PlatformUser) -> PlatformUser:
        with platform_connection(self._dsn, exclusive=True) as connection:
            result = connection.execute(
                """
                UPDATE platform_identity.platform_users
                SET status = %s, updated_at = %s
                WHERE id = %s
                """,
                (user.status.value, user.updated_at, user.id),
            )
            if result.rowcount != 1:
                raise IdentityNotFoundError("platform user not found")
        return user

    def add_service_identity(self, identity: ServiceIdentity) -> ServiceIdentity:
        try:
            with platform_connection(self._dsn) as connection:
                connection.execute(
                    """
                    INSERT INTO platform_identity.service_identities
                        (id, name, status, created_at, updated_at, tenant_id)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        identity.id,
                        identity.name,
                        identity.status.value,
                        identity.created_at,
                        identity.updated_at,
                        creation_tenant(),
                    ),
                )
        except errors.UniqueViolation:
            self._raise_conflict("service identity name already exists")
        return identity

    def get_service_identity(self, identity_id: UUID) -> ServiceIdentity | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT id, name, status, created_at, updated_at
                FROM platform_identity.service_identities
                WHERE id = %s
                """,
                (identity_id,),
            ).fetchone()
        if row is None:
            return None
        return ServiceIdentity(
            id=_uuid(row[0]),
            name=_string(row[1]),
            status=LifecycleStatus(_string(row[2])),
            created_at=_datetime(row[3]),
            updated_at=_datetime(row[4]),
        )

    def update_service_identity(self, identity: ServiceIdentity) -> ServiceIdentity:
        with platform_connection(self._dsn) as connection:
            result = connection.execute(
                """
                UPDATE platform_identity.service_identities
                SET status = %s, updated_at = %s
                WHERE id = %s
                """,
                (identity.status.value, identity.updated_at, identity.id),
            )
            if result.rowcount != 1:
                raise IdentityNotFoundError("service identity not found")
        return identity

    def get_provider_by_issuer(self, issuer: str) -> IdentityProvider | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT id, name, issuer, status, created_at, updated_at
                FROM platform_identity.identity_providers
                WHERE issuer = %s
                """,
                (issuer,),
            ).fetchone()
        if row is None:
            return None
        return IdentityProvider(
            id=_uuid(row[0]),
            name=_string(row[1]),
            issuer=_string(row[2]),
            status=LifecycleStatus(_string(row[3])),
            created_at=_datetime(row[4]),
            updated_at=_datetime(row[5]),
        )

    def add_binding(self, binding: IdentityBinding) -> IdentityBinding:
        try:
            with platform_connection(self._dsn, exclusive=True) as connection:
                connection.execute(
                    """
                    INSERT INTO platform_identity.identity_bindings
                        (
                            id,
                            platform_user_id,
                            identity_provider_id,
                            subject,
                            status,
                            created_at,
                            unbound_at
                        )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        binding.id,
                        binding.platform_user_id,
                        binding.identity_provider_id,
                        binding.subject,
                        binding.status.value,
                        binding.created_at,
                        binding.unbound_at,
                    ),
                )
        except errors.UniqueViolation:
            self._raise_conflict("identity is already bound")
        except errors.ForeignKeyViolation as error:
            raise IdentityNotFoundError("platform user or provider not found") from error
        return binding

    def get_binding(self, binding_id: UUID) -> IdentityBinding | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT
                    id,
                    platform_user_id,
                    identity_provider_id,
                    subject,
                    status,
                    created_at,
                    unbound_at
                FROM platform_identity.identity_bindings
                WHERE id = %s
                """,
                (binding_id,),
            ).fetchone()
        if row is None:
            return None
        return IdentityBinding(
            id=_uuid(row[0]),
            platform_user_id=_uuid(row[1]),
            identity_provider_id=_uuid(row[2]),
            subject=_string(row[3]),
            status=BindingStatus(_string(row[4])),
            created_at=_datetime(row[5]),
            unbound_at=_optional_datetime(row[6]),
        )

    def update_binding(self, binding: IdentityBinding) -> IdentityBinding:
        with platform_connection(self._dsn, exclusive=True) as connection:
            result = connection.execute(
                """
                UPDATE platform_identity.identity_bindings
                SET status = %s, unbound_at = %s
                WHERE id = %s
                """,
                (binding.status.value, binding.unbound_at, binding.id),
            )
            if result.rowcount != 1:
                raise IdentityNotFoundError("identity binding not found")
        return binding

    def enabled_binding_for_issuer(
        self, platform_user_id: UUID, issuer: str
    ) -> IdentityBinding | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT
                    b.id,
                    b.platform_user_id,
                    b.identity_provider_id,
                    b.subject,
                    b.status,
                    b.created_at,
                    b.unbound_at
                FROM platform_identity.identity_bindings b
                JOIN platform_identity.identity_providers p
                    ON p.id = b.identity_provider_id
                WHERE b.platform_user_id = %s AND p.issuer = %s
                    AND b.status = 'enabled' AND p.status = 'enabled'
                ORDER BY b.created_at
                LIMIT 2
                """,
                (platform_user_id, issuer),
            ).fetchall()
        if not row:
            return None
        if len(row) > 1:
            raise IdentityConflictError("ambiguous enabled identity binding")
        record = row[0]
        return IdentityBinding(
            id=_uuid(record[0]),
            platform_user_id=_uuid(record[1]),
            identity_provider_id=_uuid(record[2]),
            subject=_string(record[3]),
            status=BindingStatus(_string(record[4])),
            created_at=_datetime(record[5]),
            unbound_at=_optional_datetime(record[6]),
        )

    def resolve_platform_user_id(self, provider_id: UUID, subject: str) -> UUID | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT platform_user_id
                FROM platform_identity.identity_bindings
                WHERE identity_provider_id = %s
                  AND subject = %s
                  AND status = 'enabled'
                """,
                (provider_id, subject),
            ).fetchone()
        return None if row is None else _uuid(row[0])

    @staticmethod
    def _raise_conflict(message: str) -> NoReturn:
        raise IdentityConflictError(message)


def _uuid(value: object) -> UUID:
    if isinstance(value, UUID):
        return value
    raise TypeError("expected UUID from PostgreSQL")


def _string(value: object) -> str:
    if isinstance(value, str):
        return value
    raise TypeError("expected text from PostgreSQL")


def _datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    raise TypeError("expected timestamp from PostgreSQL")


def _optional_datetime(value: object) -> datetime | None:
    if value is None:
        return None
    return _datetime(value)
