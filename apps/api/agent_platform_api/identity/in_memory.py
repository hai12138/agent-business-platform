from __future__ import annotations

from uuid import UUID

from .domain import (
    BindingStatus,
    IdentityBinding,
    IdentityProvider,
    PlatformUser,
    ServiceIdentity,
)
from .errors import IdentityConflictError


class InMemoryIdentityRepository:
    def __init__(self) -> None:
        self._providers_by_issuer: dict[str, IdentityProvider] = {}
        self._users: dict[UUID, PlatformUser] = {}
        self._service_identities: dict[UUID, ServiceIdentity] = {}
        self._bindings_by_id: dict[UUID, IdentityBinding] = {}
        self._active_bindings: dict[tuple[UUID, str], IdentityBinding] = {}

    def add_provider(self, provider: IdentityProvider) -> IdentityProvider:
        self._providers_by_issuer[provider.issuer] = provider
        return provider

    def add_platform_user(self, user: PlatformUser) -> PlatformUser:
        self._users[user.id] = user
        return user

    def get_platform_user(self, platform_user_id: UUID) -> PlatformUser | None:
        return self._users.get(platform_user_id)

    def update_platform_user(self, user: PlatformUser) -> PlatformUser:
        self._users[user.id] = user
        return user

    def add_service_identity(self, identity: ServiceIdentity) -> ServiceIdentity:
        self._service_identities[identity.id] = identity
        return identity

    def get_service_identity(self, identity_id: UUID) -> ServiceIdentity | None:
        return self._service_identities.get(identity_id)

    def update_service_identity(self, identity: ServiceIdentity) -> ServiceIdentity:
        self._service_identities[identity.id] = identity
        return identity

    def get_provider_by_issuer(self, issuer: str) -> IdentityProvider | None:
        return self._providers_by_issuer.get(issuer)

    def add_binding(self, binding: IdentityBinding) -> IdentityBinding:
        key = (binding.identity_provider_id, binding.subject)
        if key in self._active_bindings:
            raise IdentityConflictError("identity is already bound")
        self._bindings_by_id[binding.id] = binding
        self._active_bindings[key] = binding
        return binding

    def get_binding(self, binding_id: UUID) -> IdentityBinding | None:
        return self._bindings_by_id.get(binding_id)

    def update_binding(self, binding: IdentityBinding) -> IdentityBinding:
        self._bindings_by_id[binding.id] = binding
        if binding.status is BindingStatus.UNBOUND:
            self._active_bindings.pop(
                (binding.identity_provider_id, binding.subject),
                None,
            )
        return binding

    def resolve_platform_user_id(self, provider_id: UUID, subject: str) -> UUID | None:
        binding = self._active_bindings.get((provider_id, subject))
        return None if binding is None else binding.platform_user_id
