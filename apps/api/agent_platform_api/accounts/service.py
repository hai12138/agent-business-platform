"""Platform-managed account operations under the existing authenticated context.

Every method runs inside the request's authenticated transaction; repositories
borrow the ambient exclusive platform connection. Keycloak is only a login
directory: platform state stays authoritative and provider detail never escapes.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Protocol
from uuid import UUID

from pydantic import SecretStr

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.identity.domain import IdentityBinding, LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.security_maintenance.domain import HumanProfile
from agent_platform_api.security_maintenance.repository import SecurityMaintenanceRepository

from .errors import (
    AccountBindingUnconfirmedError,
    AccountConflictError,
    AccountNotFoundError,
    AccountValidationError,
    IdentityAdminUnavailableError,
)
from .keycloak_admin import KeycloakUserAdmin

_USERNAME = re.compile(r"[a-z0-9][a-z0-9._@-]{0,254}")
_MANAGED_ATTRIBUTE = "platform_managed"
_BUILTIN_ATTRIBUTE = "platform_builtin_admin"


class AccountBindings(Protocol):
    def enabled_binding_for_issuer(
        self, platform_user_id: UUID, issuer: str
    ) -> IdentityBinding | None: ...


class CreatedAccount:
    __slots__ = ("platform_user_id", "username", "binding_id")

    def __init__(self, platform_user_id: UUID, username: str, binding_id: UUID) -> None:
        self.platform_user_id = platform_user_id
        self.username = username
        self.binding_id = binding_id


class AccountStatus:
    __slots__ = ("platform_user_id", "username", "enabled", "binding_id", "managed", "available")

    def __init__(
        self,
        platform_user_id: UUID,
        username: str | None,
        enabled: bool | None,
        binding_id: UUID | None,
        managed: bool,
        available: bool,
    ) -> None:
        self.platform_user_id = platform_user_id
        self.username = username
        self.enabled = enabled
        self.binding_id = binding_id
        self.managed = managed
        self.available = available


def _password(value: SecretStr) -> SecretStr:
    secret = value.get_secret_value()
    if not 8 <= len(secret) <= 128 or any(
        ord(character) < 32 or ord(character) == 127 for character in secret
    ):
        raise AccountValidationError("account_password_invalid")
    return value


def _username(value: str) -> str:
    if not isinstance(value, str) or _USERNAME.fullmatch(value) is None:
        raise AccountValidationError("account_username_invalid")
    return value


class AccountService:
    def __init__(
        self,
        access: AccessApplication,
        identity: IdentityService,
        profiles: SecurityMaintenanceRepository,
        bindings: AccountBindings,
        keycloak: KeycloakUserAdmin | None,
        issuer: str,
        connect: Callable[[], AbstractContextManager[object]],
    ) -> None:
        self.access = access
        self.identity = identity
        self.profiles = profiles
        self.bindings = bindings
        self.keycloak = keycloak
        self.issuer = issuer
        self._connect = connect

    def _admin(self) -> KeycloakUserAdmin:
        if self.keycloak is None:
            raise IdentityAdminUnavailableError("identity_admin_unavailable")
        return self.keycloak

    def create_person(
        self,
        name: str,
        username: str,
        phone: str,
        email: str | None,
        password: SecretStr,
    ) -> CreatedAccount:
        self.access.require(Operation("create", "platform_user"))
        self.access.require(Operation("create", "identity_binding"))
        # Profile authority is always an exact Human target. Collection-level
        # update is intentionally incomplete; installation_admin/access and any
        # explicit profile grant apply only after the Platform User exists.
        profile = HumanProfile(name, username, phone, email).validated()
        username = _username(username)
        if username == "admin":
            raise AccountConflictError("account_username_exists")
        password = _password(password)
        admin = self._admin()
        if admin.find_by_username(username) is not None:
            raise AccountConflictError("account_username_exists")
        subject = admin.create_user(username, password, {_MANAGED_ATTRIBUTE: ["true"]})
        try:
            with self._connect():
                user = self.identity.create_platform_user()
                binding = self.identity.bind_identity(
                    platform_user_id=user.id, issuer=self.issuer, subject=subject
                )
                self.access.require(Operation("update", "platform_user_profile", user.id))
                self.profiles.put_profile(user.id, 0, profile)
        except AccessDeniedError:
            raise
        except Exception:
            # The login exists but platform binding is unconfirmed; never retry
            # automatically. Recovery is the explicit link-existing-account path.
            raise AccountBindingUnconfirmedError("account_binding_unconfirmed") from None
        return CreatedAccount(user.id, username, binding.id)

    def _require_user(self, user_id: UUID) -> None:
        try:
            self.access.get_user(user_id)
        except ValueError:
            raise AccountNotFoundError("account_not_found") from None

    def account(self, user_id: UUID) -> AccountStatus:
        # access.get_user performs the read platform_user authorization itself.
        self._require_user(user_id)
        binding = self.bindings.enabled_binding_for_issuer(user_id, self.issuer)
        status = AccountStatus(
            platform_user_id=user_id,
            username=None,
            enabled=None,
            binding_id=binding.id if binding is not None else None,
            managed=False,
            available=False,
        )
        if self.keycloak is None or binding is None:
            return status
        try:
            remote = self.keycloak.get(binding.subject)
        except Exception:
            return status
        if remote is None:
            return status
        status.username = remote.username
        status.enabled = remote.enabled
        status.managed = remote.attributes.get(_MANAGED_ATTRIBUTE) == ("true",)
        status.available = True
        return status

    def reset_password(self, user_id: UUID, password: SecretStr) -> None:
        self.access.require(Operation("update", "platform_user", user_id))
        self._require_user(user_id)
        password = _password(password)
        binding = self.bindings.enabled_binding_for_issuer(user_id, self.issuer)
        if binding is None:
            raise AccountNotFoundError("account_not_found")
        self._admin().reset_password(binding.subject, password)

    def set_status(self, user_id: UUID, enabled: bool) -> dict[str, object]:
        self.access.require(
            Operation(
                "update",
                "platform_user",
                user_id,
                administrative_lifecycle=True,
            )
        )
        user = self.identity.set_platform_user_status(
            user_id, LifecycleStatus.ENABLED if enabled else LifecycleStatus.DISABLED
        )
        synced = False
        binding = self.bindings.enabled_binding_for_issuer(user_id, self.issuer)
        if self.keycloak is not None and binding is not None:
            try:
                self.keycloak.set_enabled(binding.subject, user.status is LifecycleStatus.ENABLED)
                synced = True
            except Exception:
                synced = False
        return {"status": user.status.value, "keycloak_synced": synced}

    def link_existing(self, user_id: UUID, username: str) -> IdentityBinding:
        self.access.require(
            Operation(
                "create",
                "identity_binding",
                target_resource_type="platform_user",
                target_resource_id=user_id,
            )
        )
        self._require_user(user_id)
        username = _username(username)
        remote = self._admin().find_by_username(username)
        if remote is None:
            raise AccountNotFoundError("account_not_found")
        return self.identity.bind_identity(
            platform_user_id=user_id, issuer=self.issuer, subject=remote.id
        )
