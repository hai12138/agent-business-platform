from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from .domain import (
    BindingStatus,
    IdentityBinding,
    IdentityProvider,
    LifecycleStatus,
    PlatformUser,
    ServiceIdentity,
)
from .errors import IdentityConflictError, IdentityNotFoundError, PrincipalDisabledError
from .repository import IdentityRepository


class IdentityService:
    def __init__(self, repository: IdentityRepository) -> None:
        self._repository = repository

    def register_identity_provider(self, *, name: str, issuer: str) -> IdentityProvider:
        if self._repository.get_provider_by_issuer(issuer) is not None:
            raise IdentityConflictError("identity provider issuer already exists")
        now = datetime.now(UTC)
        return self._repository.add_provider(
            IdentityProvider(
                id=uuid4(),
                name=name,
                issuer=issuer,
                status=LifecycleStatus.ENABLED,
                created_at=now,
                updated_at=now,
            )
        )

    def create_platform_user(self) -> PlatformUser:
        now = datetime.now(UTC)
        return self._repository.add_platform_user(
            PlatformUser(
                id=uuid4(),
                status=LifecycleStatus.ENABLED,
                created_at=now,
                updated_at=now,
            )
        )

    def create_service_identity(self, *, name: str) -> ServiceIdentity:
        now = datetime.now(UTC)
        return self._repository.add_service_identity(
            ServiceIdentity(
                id=uuid4(),
                name=name,
                status=LifecycleStatus.ENABLED,
                created_at=now,
                updated_at=now,
            )
        )

    def set_service_identity_status(
        self, identity_id: UUID, status: LifecycleStatus
    ) -> ServiceIdentity:
        identity = self._repository.get_service_identity(identity_id)
        if identity is None:
            raise IdentityNotFoundError("service identity not found")
        return self._repository.update_service_identity(
            replace(identity, status=status, updated_at=datetime.now(UTC))
        )

    def bind_identity(
        self, *, platform_user_id: UUID, issuer: str, subject: str
    ) -> IdentityBinding:
        if self._repository.get_platform_user(platform_user_id) is None:
            raise IdentityNotFoundError("platform user not found")
        provider = self._repository.get_provider_by_issuer(issuer)
        if provider is None:
            raise IdentityNotFoundError("identity provider not found")
        return self._repository.add_binding(
            IdentityBinding(
                id=uuid4(),
                platform_user_id=platform_user_id,
                identity_provider_id=provider.id,
                subject=subject,
                status=BindingStatus.ENABLED,
                created_at=datetime.now(UTC),
                unbound_at=None,
            )
        )

    def get_platform_user(self, platform_user_id: UUID) -> PlatformUser:
        user = self._repository.get_platform_user(platform_user_id)
        if user is None:
            raise IdentityNotFoundError("platform user not found")
        return user

    def unbind_identity(self, binding_id: UUID) -> IdentityBinding:
        binding = self._repository.get_binding(binding_id)
        if binding is None:
            raise IdentityNotFoundError("identity binding not found")
        return self._repository.update_binding(
            replace(
                binding,
                status=BindingStatus.UNBOUND,
                unbound_at=datetime.now(UTC),
            )
        )

    def set_platform_user_status(
        self, platform_user_id: UUID, status: LifecycleStatus
    ) -> PlatformUser:
        user = self._repository.get_platform_user(platform_user_id)
        if user is None:
            raise IdentityNotFoundError("platform user not found")
        return self._repository.update_platform_user(
            replace(user, status=status, updated_at=datetime.now(UTC))
        )

    def resolve_identity(self, *, issuer: str, subject: str) -> UUID:
        provider = self._repository.get_provider_by_issuer(issuer)
        if provider is None:
            raise IdentityNotFoundError("identity not found")
        platform_user_id = self._repository.resolve_platform_user_id(provider.id, subject)
        if platform_user_id is None:
            raise IdentityNotFoundError("identity not found")
        user = self._repository.get_platform_user(platform_user_id)
        if user is None:
            raise IdentityNotFoundError("platform user not found")
        if user.status is not LifecycleStatus.ENABLED:
            raise PrincipalDisabledError("platform user is disabled")
        return platform_user_id
