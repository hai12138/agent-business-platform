"""AccountService with fake access/identity/profile/binding/Keycloak ports."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import SecretStr

from agent_platform_api.accounts.errors import (
    AccountBindingUnconfirmedError,
    AccountConflictError,
    AccountNotFoundError,
    AccountValidationError,
    IdentityAdminUnavailableError,
)
from agent_platform_api.accounts.keycloak_admin import KeycloakUser
from agent_platform_api.accounts.service import AccountService
from agent_platform_api.authorization.errors import AccessDeniedError, LastAdministratorError
from agent_platform_api.identity.domain import (
    BindingStatus,
    IdentityBinding,
    LifecycleStatus,
    PlatformUser,
)
from agent_platform_api.identity.errors import IdentityConflictError, IdentityNotFoundError

ISSUER = "https://identity.invalid/realms/test"
USER_ID = uuid4()
SUBJECT = "kc-subject-1"
PASSWORD = "synthetic-password-123"


class FakeAccess:
    def __init__(self, deny: bool = False):
        self.required = []
        self.deny = deny
        self.users = {
            USER_ID: PlatformUser(
                USER_ID, LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC)
            )
        }

    def require(self, operation):
        self.required.append(operation)
        if self.deny:
            raise AccessDeniedError()

    def get_user(self, user_id):
        self.require(
            type(
                "O",
                (),
                {"action": "read", "resource_type": "platform_user", "resource_id": user_id},
            )()
        )
        if user_id not in self.users:
            raise ValueError("platform user not found")
        return self.users[user_id]


class FakeIdentity:
    def __init__(self, fail_status: Exception | None = None):
        self.users = {}
        self.bindings = []
        self.status_calls = []
        self.fail_status = fail_status

    def create_platform_user(self):
        user = PlatformUser(uuid4(), LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC))
        self.users[user.id] = user
        return user

    def bind_identity(self, *, platform_user_id, issuer, subject):
        for binding in self.bindings:
            if binding.subject == subject and binding.status is BindingStatus.ENABLED:
                raise IdentityConflictError("bound")
        binding = IdentityBinding(
            uuid4(),
            platform_user_id,
            uuid4(),
            subject,
            BindingStatus.ENABLED,
            datetime.now(UTC),
            None,
        )
        self.bindings.append(binding)
        return binding

    def set_platform_user_status(self, user_id, status):
        self.status_calls.append((user_id, status))
        if self.fail_status is not None:
            raise self.fail_status
        user = self.users.get(user_id)
        if user is None:
            raise IdentityNotFoundError("missing")
        updated = replace(user, status=status)
        self.users[user_id] = updated
        return updated


class FakeProfiles:
    def __init__(self):
        self.calls = []

    def put_profile(self, user_id, expected_revision, profile):
        self.calls.append((user_id, expected_revision, profile))
        return None


class FakeBindings:
    def __init__(self, binding=None):
        self.binding = binding
        self.calls = []

    def enabled_binding_for_issuer(self, user_id, issuer):
        self.calls.append((user_id, issuer))
        if self.binding is not None and self.binding.platform_user_id != user_id:
            return None
        return self.binding


def make_binding(user_id=USER_ID, subject=SUBJECT):
    return IdentityBinding(
        uuid4(), user_id, uuid4(), subject, BindingStatus.ENABLED, datetime.now(UTC), None
    )


class FakeKeycloak:
    def __init__(self):
        self.found = None
        self.created = []
        self.reset = []
        self.enabled = []
        self.get_result = None
        self.fail = None

    def find_by_username(self, username):
        if self.fail:
            raise self.fail
        return self.found

    def create_user(self, username, password, attributes):
        if self.fail:
            raise self.fail
        self.created.append((username, password, attributes))
        return SUBJECT

    def get(self, subject):
        if self.fail:
            raise self.fail
        return self.get_result

    def reset_password(self, subject, password):
        if self.fail:
            raise self.fail
        self.reset.append((subject, password))

    def set_enabled(self, subject, enabled):
        if self.fail:
            raise self.fail
        self.enabled.append((subject, enabled))


def make_service(
    access=None, identity=None, profiles=None, bindings=None, keycloak=None, connect_fail=False
):
    access = access or FakeAccess()
    identity = identity or FakeIdentity()
    profiles = profiles or FakeProfiles()
    bindings = bindings or FakeBindings()
    keycloak = keycloak or FakeKeycloak()
    state = {"entered": 0, "exited": 0}

    @contextmanager
    def connect():
        state["entered"] += 1
        try:
            yield
        except Exception:
            state["exited"] += 1
            raise
        state["exited"] += 1
        if connect_fail:
            raise RuntimeError("transaction failed")

    service = AccountService(access, identity, profiles, bindings, keycloak, ISSUER, connect)
    return service, access, identity, profiles, bindings, keycloak, state


def test_create_person_success_writes_all_three():
    service, access, identity, profiles, bindings, keycloak, state = make_service()
    keycloak.found = None
    result = service.create_person(
        "Person One", "person1", "+8613800000000", None, SecretStr(PASSWORD)
    )
    assert state["entered"] == 1 and state["exited"] == 1
    assert len(identity.users) == 1 and len(identity.bindings) == 1
    assert profiles.calls and profiles.calls[0][1] == 0
    assert keycloak.created[0][2] == {"platform_managed": ["true"]}
    assert result.username == "person1" and result.binding_id == identity.bindings[0].id
    actions = [(op.action, op.resource_type) for op in access.required]
    assert ("create", "platform_user") in actions
    assert ("create", "identity_binding") in actions
    profile_ops = [
        op
        for op in access.required
        if op.action == "update" and op.resource_type == "platform_user_profile"
    ]
    assert len(profile_ops) == 1
    assert profile_ops[0].resource_id == result.platform_user_id
    assert profile_ops[0].resource_id == next(iter(identity.users))


def test_create_person_username_exists_no_writes():
    service, access, identity, profiles, bindings, keycloak, state = make_service()
    keycloak.found = KeycloakUser("s", "person1", True, {}, None)
    with pytest.raises(AccountConflictError):
        service.create_person("P", "person1", "+8613800000000", None, SecretStr(PASSWORD))
    assert not identity.users and not identity.bindings and not profiles.calls
    assert state["entered"] == 0 and not keycloak.created


def test_create_person_reserved_admin_and_bad_input():
    service, *_ = make_service()
    with pytest.raises(AccountConflictError):
        service.create_person("P", "admin", "+8613800000000", None, SecretStr(PASSWORD))
    with pytest.raises(AccountValidationError):
        service.create_person("P", "Bad_Name", "+8613800000000", None, SecretStr(PASSWORD))
    with pytest.raises(AccountValidationError):
        service.create_person("P", "person1", "+8613800000000", None, SecretStr("short"))


def test_create_person_kc_ok_platform_failure_unconfirmed():
    service, access, identity, profiles, bindings, keycloak, state = make_service(connect_fail=True)
    with pytest.raises(AccountBindingUnconfirmedError):
        service.create_person("P", "person1", "+8613800000000", None, SecretStr(PASSWORD))
    assert keycloak.created  # Keycloak side happened; no automatic retry/delete


def test_create_person_kc_unavailable():
    service, *_ = make_service(keycloak=FakeKeycloak())
    service.keycloak.find_by_username = lambda u: (_ for _ in ()).throw(
        IdentityAdminUnavailableError("x")
    )
    with pytest.raises(IdentityAdminUnavailableError):
        service.create_person("P", "person1", "+8613800000000", None, SecretStr(PASSWORD))


def test_account_returns_view_and_unavailable():
    binding = make_binding()
    service, *_ = make_service(bindings=FakeBindings(binding))
    service.keycloak.get_result = KeycloakUser(
        SUBJECT, "person1", True, {"platform_managed": ("true",)}, None
    )
    view = service.account(USER_ID)
    assert view.username == "person1" and view.enabled is True and view.managed is True
    assert view.available is True and view.binding_id == binding.id
    service2, *_ = make_service(bindings=FakeBindings(binding), keycloak=None)
    service2.keycloak = None
    view2 = service2.account(USER_ID)
    assert view2.available is False and view2.username is None and view2.enabled is None
    assert view2.binding_id == binding.id


def test_reset_password_requires_binding_and_calls_kc():
    service, *_ = make_service()
    with pytest.raises(AccountNotFoundError):
        service.reset_password(USER_ID, SecretStr(PASSWORD))
    binding = make_binding()
    service, access, identity, profiles, bindings, keycloak, state = make_service(
        bindings=FakeBindings(binding)
    )
    service.reset_password(USER_ID, SecretStr(PASSWORD))
    assert keycloak.reset[0][0] == SUBJECT
    assert isinstance(keycloak.reset[0][1], SecretStr)


def test_set_status_last_admin_blocks_kc_and_success_syncs():
    identity = FakeIdentity(fail_status=LastAdministratorError("last"))
    identity.users[USER_ID] = PlatformUser(
        USER_ID, LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC)
    )
    service, access, identity, profiles, bindings, keycloak, state = make_service(
        identity=identity, bindings=FakeBindings(make_binding())
    )
    with pytest.raises(LastAdministratorError):
        service.set_status(USER_ID, False)
    assert not keycloak.enabled
    service2, *_ = make_service(bindings=FakeBindings(make_binding()))
    service2.identity.users[USER_ID] = PlatformUser(
        USER_ID, LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC)
    )
    result = service2.set_status(USER_ID, False)
    assert result == {"status": "disabled", "keycloak_synced": True}
    assert service2.keycloak.enabled == [(SUBJECT, False)]
    service2.keycloak.fail = IdentityAdminUnavailableError("down")
    result2 = service2.set_status(USER_ID, True)
    assert result2["keycloak_synced"] is False


def test_set_status_enable_disabled_user_syncs_keycloak():
    disabled_id = uuid4()
    identity = FakeIdentity()
    identity.users[disabled_id] = PlatformUser(
        disabled_id, LifecycleStatus.DISABLED, datetime.now(UTC), datetime.now(UTC)
    )
    service, access, *_ = make_service(
        identity=identity, bindings=FakeBindings(make_binding(user_id=disabled_id))
    )
    access.users[disabled_id] = PlatformUser(
        disabled_id, LifecycleStatus.DISABLED, datetime.now(UTC), datetime.now(UTC)
    )
    result = service.set_status(disabled_id, True)
    assert result == {"status": "enabled", "keycloak_synced": True}
    assert service.keycloak.enabled == [(SUBJECT, True)]


def test_account_disabled_user_still_shows_binding_and_remote():
    disabled_id = uuid4()
    binding = make_binding(user_id=disabled_id)
    service, access, *_ = make_service(bindings=FakeBindings(binding))
    access.users[disabled_id] = PlatformUser(
        disabled_id, LifecycleStatus.DISABLED, datetime.now(UTC), datetime.now(UTC)
    )
    service.keycloak.get_result = KeycloakUser(
        SUBJECT, "person1", False, {"platform_managed": ("true",)}, None
    )
    view = service.account(disabled_id)
    assert view.available is True and view.binding_id == binding.id
    assert view.username == "person1" and view.enabled is False


def test_link_existing_exact_unknown_and_conflict():
    service, access, identity, profiles, bindings, keycloak, state = make_service()
    keycloak.found = KeycloakUser("other-subject", "extuser", True, {}, None)
    binding = service.link_existing(USER_ID, "extuser")
    assert binding.subject == "other-subject"
    assert binding.platform_user_id == USER_ID
    service2, *_ = make_service()
    service2.keycloak.found = None
    with pytest.raises(AccountNotFoundError):
        service2.link_existing(USER_ID, "ghost")
    service3, *_ = make_service()
    service3.keycloak.found = KeycloakUser(SUBJECT, "extuser", True, {}, None)
    service3.identity.bindings.append(make_binding(subject=SUBJECT))
    with pytest.raises(IdentityConflictError):
        service3.link_existing(USER_ID, "extuser")


def test_permission_denied_no_kc_call():
    service, access, identity, profiles, bindings, keycloak, state = make_service(
        access=FakeAccess(deny=True)
    )
    with pytest.raises(AccessDeniedError):
        service.create_person("P", "person1", "+8613800000000", None, SecretStr(PASSWORD))
    assert not keycloak.created


def test_profile_denied_after_user_create_propagates():
    access = FakeAccess()

    def require(operation):
        access.required.append(operation)
        if operation.resource_type == "platform_user_profile":
            raise AccessDeniedError()

    access.require = require  # type: ignore[method-assign]
    service, _, identity, profiles, _, keycloak, state = make_service(access=access)
    with pytest.raises(AccessDeniedError):
        service.create_person("P", "person1", "+8613800000000", None, SecretStr(PASSWORD))
    assert keycloak.created and state["entered"] == 1
    assert identity.users and identity.bindings and not profiles.calls
