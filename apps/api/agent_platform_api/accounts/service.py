"""Platform-managed account operations under the existing authenticated context.

Every method runs inside the request's authenticated transaction; repositories
borrow the ambient exclusive platform connection. Keycloak is only a login
directory: platform state stays authoritative and provider detail never escapes.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from pydantic import SecretStr

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.errors import AccessDeniedError, LastAdministratorError
from agent_platform_api.authorization.tenancy import view_filter
from agent_platform_api.identity.domain import (
    IdentityBinding,
    IdentityProvider,
    LifecycleStatus,
)
from agent_platform_api.identity.errors import IdentityConflictError
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.role.domain import PlatformRole, PlatformRoleAssignment, RoleStatus
from agent_platform_api.security_maintenance.domain import (
    HumanProfile,
    PersonOrganization,
)
from agent_platform_api.security_maintenance.repository import SecurityMaintenanceRepository

from .errors import (
    AccountBindingUnconfirmedError,
    AccountConflictError,
    AccountNotFoundError,
    AccountRoleUnavailableError,
    AccountTypeError,
    AccountValidationError,
    IdentityAdminUnavailableError,
    PersonRemovalError,
)
from .keycloak_admin import KeycloakUserAdmin
from .types import AccountType, AccountTypes

_USERNAME = re.compile(r"[a-z0-9][a-z0-9._@-]{0,254}")
_MANAGED_ATTRIBUTE = "platform_managed"
_BUILTIN_ATTRIBUTE = "platform_builtin_admin"


class PersonRemoval(Protocol):
    def open_task_count(self, user_id: UUID) -> int: ...

    def end_memberships(self, user_id: UUID, now: datetime) -> int: ...

    def revoke_roles(self, user_id: UUID) -> tuple[int, int]: ...


class AccountBindings(Protocol):
    def enabled_binding_for_issuer(
        self, platform_user_id: UUID, issuer: str
    ) -> IdentityBinding | None: ...

    def get_provider_by_issuer(self, issuer: str) -> IdentityProvider | None: ...

    def resolve_platform_user_id(self, provider_id: UUID, subject: str) -> UUID | None: ...


class AccountRoles(Protocol):
    def list_roles(self) -> tuple[PlatformRole, ...]: ...

    def assign_user(self, role_id: UUID, platform_user_id: UUID) -> PlatformRoleAssignment: ...

    def list_assignments(self, role_id: UUID) -> tuple[PlatformRoleAssignment, ...]: ...

    def revoke_assignment(
        self, role_id: UUID, assignment_id: UUID
    ) -> PlatformRoleAssignment: ...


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


class PersonEntry:
    __slots__ = (
        "platform_user_id",
        "name",
        "username",
        "phone",
        "email",
        "status",
        "created_at",
        "organizations",
        "account_type",
    )

    def __init__(
        self,
        platform_user_id: UUID,
        name: str | None,
        username: str | None,
        phone: str | None,
        email: str | None,
        status: str,
        created_at: datetime,
        organizations: tuple[PersonOrganization, ...] = (),
        account_type: str = "member",
    ) -> None:
        self.account_type = account_type
        self.platform_user_id = platform_user_id
        self.name = name
        self.username = username
        self.phone = phone
        self.email = email
        self.status = status
        self.created_at = created_at
        self.organizations = organizations


class PeoplePage:
    __slots__ = ("items", "total", "limit", "offset")

    def __init__(self, items: tuple[PersonEntry, ...], total: int, limit: int, offset: int) -> None:
        self.items = items
        self.total = total
        self.limit = limit
        self.offset = offset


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
        roles: AccountRoles,
        removal: PersonRemoval | None = None,
        types: AccountTypes | None = None,
    ) -> None:
        self.types = types
        self.access = access
        self.identity = identity
        self.profiles = profiles
        self.bindings = bindings
        self.keycloak = keycloak
        self.issuer = issuer
        self._connect = connect
        self.roles = roles
        self.removal = removal

    def _admin(self) -> KeycloakUserAdmin:
        if self.keycloak is None:
            raise IdentityAdminUnavailableError("identity_admin_unavailable")
        return self.keycloak

    def _admin_role(self) -> PlatformRole:
        for role in self.roles.list_roles():
            if role.code == "installation_super_admin" and role.status is RoleStatus.ACTIVE:
                return role
        raise AccountRoleUnavailableError("account_role_unavailable")

    def create_person(
        self,
        name: str,
        username: str,
        phone: str,
        email: str | None,
        password: SecretStr | None,
        existing_username: str | None = None,
    ) -> CreatedAccount:
        self.access.require(Operation("create", "platform_user"))
        self.access.require(Operation("create", "identity_binding"))
        # Profile authority is always an exact Human target. Collection-level
        # update is intentionally incomplete; installation_admin/access and any
        # explicit profile grant apply only after the Platform User exists.
        profile = HumanProfile(name, username, phone, email).validated()
        username = _username(username)
        if (password is None) == (existing_username is None):
            raise AccountValidationError("account_mode_invalid")
        if password is not None:
            password = _password(password)
            if username == "admin":
                raise AccountConflictError("account_username_exists")
        else:
            assert existing_username is not None
            existing_username = _username(existing_username)
        admin = self._admin()
        if password is not None:
            if admin.find_by_username(username) is not None:
                raise AccountConflictError("account_username_exists")
            subject = admin.create_user(
                username,
                password,
                {_MANAGED_ATTRIBUTE: ["true"]},
                display_name=profile.name,
                email=profile.email,
            )
            login = username
        else:
            assert existing_username is not None
            remote = admin.find_by_username(existing_username)
            if remote is None:
                raise AccountNotFoundError("account_not_found")
            subject = remote.id
            login = existing_username
        try:
            with self._connect():
                provider = self.bindings.get_provider_by_issuer(self.issuer)
                if (
                    provider is not None
                    and self.bindings.resolve_platform_user_id(provider.id, subject) is not None
                ):
                    raise AccountConflictError("account_username_exists")
                user = self.identity.create_platform_user()
                binding = self.identity.bind_identity(
                    platform_user_id=user.id, issuer=self.issuer, subject=subject
                )
                self.access.require(Operation("update", "platform_user_profile", user.id))
                self.profiles.put_profile(user.id, 0, profile)
        except AccessDeniedError:
            raise
        except AccountConflictError:
            raise
        except IdentityConflictError:
            raise AccountConflictError("account_username_exists") from None
        except Exception:
            # The login exists but platform binding is unconfirmed; never retry
            # automatically. Recovery is the explicit link-existing-account path.
            raise AccountBindingUnconfirmedError("account_binding_unconfirmed") from None
        return CreatedAccount(user.id, login, binding.id)

    def people(
        self,
        query: str,
        status: str | None,
        limit: int,
        offset: int,
        unit_id: UUID | None = None,
        include_descendants: bool = True,
        unassigned: bool = False,
        organization_id: UUID | None = None,
    ) -> PeoplePage:
        if sum((unassigned, unit_id is not None, organization_id is not None)) > 1:
            raise AccountValidationError("people_filter_conflict")
        self.access.require_query(Operation("read", "platform_user"))
        scope: frozenset[UUID] | None = None
        if unit_id is not None:
            self.access.require(Operation("read", "organization_unit", unit_id))
            scope = self.profiles.member_ids(unit_id, include_descendants)
        elif organization_id is not None:
            self.access.require(Operation("read", "organization", organization_id))
            scope = self.profiles.organization_member_ids(organization_id)
        elif unassigned:
            scope = self.profiles.member_ids(None, False)
        needle = query.strip().lower()
        items: list[PersonEntry] = []
        for row in self.profiles.list_people():
            user_id = row.platform_user_id
            if scope is not None and (user_id in scope) == unassigned:
                continue
            if not self.access.authorization.person_in_view(user_id, view_filter()):
                continue
            if not self.access.decide("read", "platform_user", user_id).allowed:
                continue
            if status is None and row.status is LifecycleStatus.DELETED:
                continue
            if status is not None and row.status.value != status:
                continue
            profile_read = self.access.decide("read", "platform_user_profile", user_id).allowed
            name = row.name if profile_read else None
            username = row.username if profile_read else None
            phone = row.phone if profile_read else None
            email = row.email if profile_read else None
            if needle and not any(
                needle in (field or "").lower() for field in (name, username, phone)
            ):
                continue
            items.append(
                PersonEntry(
                    user_id,
                    name,
                    username,
                    phone,
                    email,
                    row.status.value,
                    row.created_at,
                )
            )
        page = items[offset : offset + limit]
        member_read = tuple(
            entry.platform_user_id
            for entry in page
            if self.access.decide_operation(
                Operation(
                    "read",
                    "organization_membership",
                    target_resource_type="platform_user",
                    target_resource_id=entry.platform_user_id,
                )
            ).allowed
        )
        organizations = self.profiles.list_people_organizations(member_read) if member_read else {}
        kinds = (
            self.types.classify_many([entry.platform_user_id for entry in page])
            if self.types is not None
            else {}
        )
        for entry in page:
            entry.organizations = organizations.get(entry.platform_user_id, ())
            entry.account_type = kinds.get(entry.platform_user_id, AccountType.MEMBER).value
        return PeoplePage(
            items=tuple(page),
            total=len(items),
            limit=limit,
            offset=offset,
        )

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
        if not enabled and self.types is not None:
            self.types.check_lifecycle(self.access.current_subject().id, user_id)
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

    def delete_person(self, user_id: UUID) -> dict[str, object]:
        self.access.require(
            Operation("update", "platform_user", user_id, administrative_lifecycle=True)
        )
        removal = self.removal
        if removal is None:
            raise IdentityAdminUnavailableError("identity_admin_unavailable")
        if self.access.current_subject().id == user_id:
            raise PersonRemovalError("cannot_delete_self")
        if self.types is not None:
            self.types.check_lifecycle(self.access.current_subject().id, user_id)
        user = self.identity.get_platform_user(user_id)
        if user.status is LifecycleStatus.DELETED:
            raise PersonRemovalError("person_already_deleted")
        open_tasks = removal.open_task_count(user_id)
        if open_tasks:
            raise PersonRemovalError("person_has_open_tasks", open_tasks)
        now = datetime.now(UTC)
        try:
            with self._connect():
                self.identity.set_platform_user_status(user_id, LifecycleStatus.DELETED)
                memberships = removal.end_memberships(user_id, now)
                business, platform = removal.revoke_roles(user_id)
        except LastAdministratorError:
            raise PersonRemovalError("last_installation_admin") from None
        synced = False
        binding = self.bindings.enabled_binding_for_issuer(user_id, self.issuer)
        if self.keycloak is not None and binding is not None:
            try:
                self.keycloak.set_enabled(binding.subject, False)
                synced = True
            except Exception:
                synced = False
        return {
            "status": "deleted",
            "keycloak_synced": synced,
            "ended_memberships": memberships,
            "revoked_business_roles": business,
            "revoked_platform_roles": platform,
        }

    def account_type(self, user_id: UUID) -> AccountType:
        self.access.require(Operation("read", "platform_user", user_id))
        if self.types is None:
            raise IdentityAdminUnavailableError("identity_admin_unavailable")
        return self.types.classify(user_id)

    def set_account_type(self, user_id: UUID, new_type: AccountType) -> AccountType:
        """Promote grants installation_super_admin; demote revokes it (last-admin guard stays)."""
        self.access.require(
            Operation("update", "platform_user", user_id, administrative_lifecycle=True)
        )
        if self.types is None:
            raise IdentityAdminUnavailableError("identity_admin_unavailable")
        self.types.check_change(self.access.current_subject().id, user_id, new_type)
        current = self.types.classify(user_id)
        if current is new_type:
            return current
        role = self._admin_role()
        try:
            with self._connect():
                if new_type is AccountType.ADMIN:
                    self.roles.assign_user(role.id, user_id)
                else:
                    for assignment in self.roles.list_assignments(role.id):
                        if assignment.platform_user_id == user_id and assignment.revoked_at is None:
                            self.roles.revoke_assignment(role.id, assignment.id)
        except LastAdministratorError:
            raise AccountTypeError("last_installation_admin") from None
        return self.types.classify(user_id)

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
