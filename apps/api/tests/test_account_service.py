"""AccountService with fake access/identity/profile/binding/Keycloak ports."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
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
    IdentityProvider,
    LifecycleStatus,
    PlatformUser,
)
from agent_platform_api.identity.errors import IdentityConflictError, IdentityNotFoundError
from agent_platform_api.role.domain import PlatformRole, RoleStatus
from agent_platform_api.security_maintenance.domain import PersonOrganization, PersonRecord

ISSUER = "https://identity.invalid/realms/test"
USER_ID = uuid4()
SUBJECT = "kc-subject-1"
PASSWORD = "synthetic-password-123"
ROLE_ID = uuid4()
PROVIDER_ID = uuid4()


def make_role(status=RoleStatus.ACTIVE):
    return PlatformRole(
        ROLE_ID,
        "installation_super_admin",
        "Installation Super Admin",
        "",
        status,
        datetime.now(UTC),
        datetime.now(UTC),
    )


class FakeRoles:
    def __init__(self, roles=None):
        self.roles = [make_role()] if roles is None else list(roles)
        self.assigned = []

    def list_roles(self):
        return tuple(self.roles)

    def assign_user(self, role_id, platform_user_id):
        self.assigned.append((role_id, platform_user_id))
        return None


class FakeAccess:
    def __init__(self, deny: bool = False):
        self.required = []
        self.deny = deny
        self.users = {
            USER_ID: PlatformUser(
                USER_ID, LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC)
            )
        }
        self.readable = None
        self.profile_readable = None
        self.membership_readable = None
        self.decisions = []
        self.authorization = SimpleNamespace(person_in_view=lambda _user, _tenants: True)

    def require(self, operation):
        self.required.append(operation)
        if self.deny:
            raise AccessDeniedError()

    def require_query(self, operation):
        self.required.append(operation)
        if self.deny:
            raise AccessDeniedError()

    def decide(self, action, resource_type, resource_id=None):
        allowed = True
        if resource_id is not None:
            if resource_type == "platform_user":
                allowed = self.readable is None or resource_id in self.readable
            elif resource_type == "platform_user_profile":
                allowed = self.profile_readable is None or resource_id in self.profile_readable
        return SimpleNamespace(allowed=allowed)

    def decide_operation(self, operation):
        self.decisions.append(operation)
        allowed = True
        if (
            operation.action == "read"
            and operation.resource_type == "organization_membership"
            and operation.target_resource_type == "platform_user"
            and operation.target_resource_id is not None
        ):
            allowed = (
                self.membership_readable is None
                or operation.target_resource_id in self.membership_readable
            )
        return SimpleNamespace(allowed=allowed)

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
    def __init__(self, people=(), organizations=None):
        self.calls = []
        self.people = list(people)
        self.organizations = organizations or {}
        self.organization_calls = []
        self.member_calls = []
        self.unit_members = {}
        self.children = {}
        self.organization_units = {}

    def put_profile(self, user_id, expected_revision, profile):
        self.calls.append((user_id, expected_revision, profile))
        return None

    def list_people(self):
        return tuple(self.people)

    def organization_member_ids(self, organization_id):
        self.member_calls.append(("organization", organization_id))
        units = self.organization_units.get(organization_id, set())
        return frozenset(user for unit in units for user in self.unit_members.get(unit, set()))

    def member_ids(self, unit_id, include_descendants):
        self.member_calls.append((unit_id, include_descendants))
        if unit_id is None:
            return frozenset(user for users in self.unit_members.values() for user in users)
        pending, seen, found = [unit_id], set(), set()
        while pending:
            unit = pending.pop()
            if unit in seen:
                continue
            seen.add(unit)
            found |= self.unit_members.get(unit, set())
            if include_descendants:
                pending.extend(self.children.get(unit, ()))
        return frozenset(found)

    def list_people_organizations(self, user_ids):
        self.organization_calls.append(tuple(user_ids))
        return {
            user_id: self.organizations[user_id]
            for user_id in user_ids
            if user_id in self.organizations
        }


class FakeBindings:
    def __init__(self, binding=None):
        self.binding = binding
        self.calls = []
        self.provider = IdentityProvider(
            PROVIDER_ID,
            "Test provider",
            ISSUER,
            LifecycleStatus.ENABLED,
            datetime.now(UTC),
            datetime.now(UTC),
        )
        self.bound = {}

    def enabled_binding_for_issuer(self, user_id, issuer):
        self.calls.append((user_id, issuer))
        if self.binding is not None and self.binding.platform_user_id != user_id:
            return None
        return self.binding

    def get_provider_by_issuer(self, issuer):
        return self.provider if issuer == ISSUER else None

    def resolve_platform_user_id(self, provider_id, subject):
        return self.bound.get(subject)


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
        self.lookups = []

    def find_by_username(self, username):
        self.lookups.append(username)
        if self.fail:
            raise self.fail
        return self.found

    def create_user(self, username, password, attributes, **kwargs):
        if self.fail:
            raise self.fail
        self.created.append((username, password, attributes, kwargs))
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
    access=None,
    identity=None,
    profiles=None,
    bindings=None,
    keycloak=None,
    connect_fail=False,
    roles=None,
):
    access = access or FakeAccess()
    identity = identity or FakeIdentity()
    profiles = profiles or FakeProfiles()
    bindings = bindings or FakeBindings()
    keycloak = keycloak or FakeKeycloak()
    roles = roles or FakeRoles()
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

    service = AccountService(access, identity, profiles, bindings, keycloak, ISSUER, connect, roles)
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
    assert service.roles.assigned == []
    assert not [
        op
        for op in access.required
        if op.action == "assign" and op.resource_type == "platform_role_assignment"
    ]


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
    assert not service.roles.assigned


def test_create_person_link_mode_binds_existing_without_keycloak_write():
    keycloak = FakeKeycloak()
    keycloak.found = KeycloakUser("ext-subject", "extuser", True, {}, None)
    service, access, identity, profiles, bindings, kc, state = make_service(keycloak=keycloak)
    result = service.create_person("Person One", "extuser", "+8613800000000", None, None, "extuser")
    assert result.username == "extuser"
    assert kc.lookups == ["extuser"] and not kc.created
    assert identity.bindings[0].subject == "ext-subject"
    assert profiles.calls[0][1] == 0
    assert service.roles.assigned == []


def test_create_person_link_mode_unknown_login():
    service, access, identity, profiles, bindings, keycloak, state = make_service()
    with pytest.raises(AccountNotFoundError):
        service.create_person(
            "P", "extuser", "+8613800000000", None, None, existing_username="ghost"
        )
    assert not identity.users and not identity.bindings and not profiles.calls
    assert not service.roles.assigned and not keycloak.created


def test_create_person_link_mode_already_bound_conflict_no_writes():
    bindings = FakeBindings()
    bindings.bound = {"ext-subject": USER_ID}
    keycloak = FakeKeycloak()
    keycloak.found = KeycloakUser("ext-subject", "extuser", True, {}, None)
    service, access, identity, profiles, _, kc, state = make_service(
        bindings=bindings, keycloak=keycloak
    )
    with pytest.raises(AccountConflictError):
        service.create_person(
            "P", "extuser", "+8613800000000", None, None, existing_username="extuser"
        )
    assert not identity.users and not identity.bindings and not profiles.calls
    assert not service.roles.assigned and not kc.created


def test_create_person_mode_requires_exactly_one_credential():
    service, *_ = make_service()
    with pytest.raises(AccountValidationError):
        service.create_person("P", "person1", "+8613800000000", None, None)
    with pytest.raises(AccountValidationError):
        service.create_person("P", "person1", "+8613800000000", None, SecretStr(PASSWORD), "other")
    assert not service.keycloak.lookups and not service.keycloak.created


def test_create_person_needs_no_role_assignment_authority_and_creates_an_ordinary_member():
    access = FakeAccess()

    def require(operation):
        access.required.append(operation)
        if operation.action == "assign":
            raise AccessDeniedError()

    access.require = require  # type: ignore[method-assign]
    service, _, identity, _, _, keycloak, _ = make_service(access=access)
    result = service.create_person("P", "person1", "+8613800000000", None, SecretStr(PASSWORD))
    assert keycloak.created and identity.users
    assert service.roles.assigned == [] and result.username == "person1"


def test_create_person_does_not_need_the_administrator_role_to_exist():
    for roles in (FakeRoles(roles=[]), FakeRoles(roles=[make_role(RoleStatus.DISABLED)])):
        service, _, identity, _, _, keycloak, _ = make_service(roles=roles)
        service.create_person("P", "person1", "+8613800000000", None, SecretStr(PASSWORD))
        assert keycloak.created and identity.users and service.roles.assigned == []


def _person(uid, name, username, phone, email, lifecycle, created):
    return PersonRecord(uid, lifecycle, created, name, username, phone, email)


def test_people_returns_profile_rows_and_nulls_for_missing_profile():
    now = datetime.now(UTC)
    first, second = uuid4(), uuid4()
    profiles = FakeProfiles(
        people=[
            _person(
                first,
                "Alice",
                "alice",
                "+8613800000001",
                "a@example.com",
                LifecycleStatus.ENABLED,
                now,
            ),
            _person(second, None, None, None, None, LifecycleStatus.DISABLED, now),
        ]
    )
    service, access, *_ = make_service(profiles=profiles)
    page = service.people("", None, 20, 0)
    assert page.total == 2 and page.limit == 20 and page.offset == 0
    assert [row.platform_user_id for row in page.items] == [first, second]
    head = page.items[0]
    assert (head.name, head.username, head.phone, head.email) == (
        "Alice",
        "alice",
        "+8613800000001",
        "a@example.com",
    )
    assert head.status == "enabled"
    tail = page.items[1]
    assert (tail.name, tail.username, tail.phone, tail.email) == (None,) * 4
    assert tail.status == "disabled"
    query_ops = [
        op
        for op in access.required
        if op.action == "read" and op.resource_type == "platform_user" and op.resource_id is None
    ]
    assert query_ops


def test_people_filters_query_status_and_pages():
    now = datetime.now(UTC)
    rows = [
        _person(uuid4(), "Alice", "alice001", "+8613800000001", None, LifecycleStatus.ENABLED, now),
        _person(uuid4(), "Bob", "bob002", "+8613900000002", None, LifecycleStatus.DISABLED, now),
        _person(
            uuid4(),
            "Alicia",
            "alicia003",
            "+8613700000003",
            None,
            LifecycleStatus.ENABLED,
            now,
        ),
    ]
    service, access, *_ = make_service(profiles=FakeProfiles(people=rows))
    assert service.people("ALI", None, 20, 0).total == 2
    assert service.people("", "disabled", 20, 0).total == 1
    assert service.people("", "enabled", 20, 0).total == 2
    first = service.people("", None, 1, 0)
    assert first.total == 3 and len(first.items) == 1
    assert first.items[0].platform_user_id == rows[0].platform_user_id
    last = service.people("", None, 20, 2)
    assert len(last.items) == 1 and last.total == 3
    assert service.people("", None, 20, 3).items == ()


def test_people_per_row_authorization_and_profile_hidden():
    now = datetime.now(UTC)
    visible, hidden, unreadable = uuid4(), uuid4(), uuid4()
    profiles = FakeProfiles(
        people=[
            _person(visible, "Visible", "vis", None, None, LifecycleStatus.ENABLED, now),
            _person(hidden, "Hidden", "hid", None, None, LifecycleStatus.ENABLED, now),
            _person(unreadable, "NoRead", "noread", None, None, LifecycleStatus.ENABLED, now),
        ]
    )
    access = FakeAccess()
    access.readable = {visible, hidden}
    access.profile_readable = {hidden}
    service, *_ = make_service(access=access, profiles=profiles)
    page = service.people("", None, 20, 0)
    assert page.total == 2
    by_id = {row.platform_user_id: row for row in page.items}
    assert set(by_id) == {visible, hidden}
    assert by_id[visible].name is None and by_id[visible].username is None
    assert by_id[hidden].name == "Hidden" and by_id[hidden].username == "hid"
    # A query matching only profile-hidden fields cannot surface the row.
    assert service.people("vis", None, 20, 0).total == 0
    assert service.people("hid", None, 20, 0).total == 1


def _org(unit_id, unit_name, org_name, primary):
    return PersonOrganization(unit_id, unit_name, org_name, primary)


def test_people_organizations_included_for_membership_readers():
    now = datetime.now(UTC)
    member, plain = uuid4(), uuid4()
    unit_a, unit_b = uuid4(), uuid4()
    profiles = FakeProfiles(
        people=[
            _person(member, "Member", "mem", None, None, LifecycleStatus.ENABLED, now),
            _person(plain, "Plain", "plain", None, None, LifecycleStatus.ENABLED, now),
        ],
        organizations={
            member: (
                _org(unit_a, "Alpha", "Org", True),
                _org(unit_b, "Beta", "Org", False),
            )
        },
    )
    service, access, *_ = make_service(profiles=profiles)
    page = service.people("", None, 20, 0)
    by_id = {row.platform_user_id: row for row in page.items}
    assert [org.unit_name for org in by_id[member].organizations] == ["Alpha", "Beta"]
    assert by_id[member].organizations[0].is_primary is True
    assert by_id[plain].organizations == ()
    # One batched read covers exactly the membership-readable page users.
    assert profiles.organization_calls == [(member, plain)]
    membership_ops = [
        op
        for op in access.decisions
        if op.action == "read"
        and op.resource_type == "organization_membership"
        and op.target_resource_type == "platform_user"
    ]
    assert {op.target_resource_id for op in membership_ops} == {member, plain}
    assert all(op.resource_id is None for op in membership_ops)


def test_people_organizations_hidden_without_membership_read():
    now = datetime.now(UTC)
    visible, hidden = uuid4(), uuid4()
    unit = uuid4()
    profiles = FakeProfiles(
        people=[
            _person(visible, "Visible", "vis", None, None, LifecycleStatus.ENABLED, now),
            _person(hidden, "Hidden", "hid", None, None, LifecycleStatus.ENABLED, now),
        ],
        organizations={
            visible: (_org(unit, "Unit", "Org", True),),
            hidden: (_org(unit, "Unit", "Org", True),),
        },
    )
    access = FakeAccess()
    access.membership_readable = {visible}
    service, *_ = make_service(access=access, profiles=profiles)
    page = service.people("", None, 20, 0)
    by_id = {row.platform_user_id: row for row in page.items}
    assert len(by_id[visible].organizations) == 1
    assert by_id[hidden].organizations == ()
    # The denied user id never reaches the batched membership read.
    assert profiles.organization_calls == [(visible,)]


def test_people_organizations_empty_skips_membership_read():
    service, access, *_ = make_service(profiles=FakeProfiles(people=[]))
    page = service.people("", None, 20, 0)
    assert page.items == () and page.total == 0
    assert access.decisions == []


def test_create_person_sends_keycloak_profile_fields():
    service, access, identity, profiles, bindings, keycloak, state = make_service()
    service.create_person(
        "Mary Jane Watson", "person1", "+8613800000000", "p@example.com", SecretStr(PASSWORD)
    )
    _, _, attributes, kwargs = keycloak.created[0]
    assert attributes == {"platform_managed": ["true"]}
    assert kwargs == {"display_name": "Mary Jane Watson", "email": "p@example.com"}


def test_create_person_link_mode_sends_no_profile_fields():
    keycloak = FakeKeycloak()
    keycloak.found = KeycloakUser("ext-subject", "extuser", True, {}, None)
    service, *_ = make_service(keycloak=keycloak)
    service.create_person(
        "Person One", "extuser", "+8613800000000", "p@example.com", None, "extuser"
    )
    assert not keycloak.created


def _department_people():
    now = datetime.now(UTC)
    root, child, other = uuid4(), uuid4(), uuid4()
    rows = [
        _person(
            uuid4(), name, name.lower() + "001", "+8613800000001", None,
            LifecycleStatus.ENABLED, now,
        )
        for name in ("Direct", "Nested", "Elsewhere", "Nobody", "Ended")
    ]
    ids = [row.platform_user_id for row in rows]
    profiles = FakeProfiles(people=rows)
    # "Ended" has no active, effective membership anywhere: the repository never returns it.
    profiles.unit_members = {root: {ids[0]}, child: {ids[1]}, other: {ids[2]}}
    profiles.children = {root: [child]}
    return profiles, rows, ids, (root, child, other)


def test_people_unit_filter_includes_descendants_only_when_asked():
    profiles, rows, ids, (root, child, other) = _department_people()
    service, access, *_ = make_service(profiles=profiles)
    both = service.people("", None, 20, 0, root, True)
    assert {item.platform_user_id for item in both.items} == {ids[0], ids[1]} and both.total == 2
    direct = service.people("", None, 20, 0, root, False)
    assert [item.platform_user_id for item in direct.items] == [ids[0]] and direct.total == 1
    assert service.people("", None, 20, 0, child, True).total == 1
    assert profiles.member_calls == [(root, True), (root, False), (child, True)]
    assert any(
        op.action == "read" and op.resource_type == "organization_unit" and op.resource_id == root
        for op in access.required
    )


def test_people_unassigned_filter_and_paging_after_filtering():
    profiles, rows, ids, (root, child, other) = _department_people()
    service, *_ = make_service(profiles=profiles)
    page = service.people("", None, 20, 0, None, True, True)
    assert {item.platform_user_id for item in page.items} == {ids[3], ids[4]} and page.total == 2
    first = service.people("", None, 1, 0, root, True)
    second = service.people("", None, 1, 1, root, True)
    assert first.total == second.total == 2 and len(first.items) == len(second.items) == 1
    assert first.items[0].platform_user_id != second.items[0].platform_user_id
    assert service.people("", None, 1, 2, root, True).items == ()


def test_people_unassigned_with_unit_is_rejected_before_any_read():
    profiles, rows, ids, (root, *_rest) = _department_people()
    service, access, *_ = make_service(profiles=profiles)
    with pytest.raises(AccountValidationError):
        service.people("", None, 20, 0, root, True, True)
    assert not access.required and not profiles.member_calls


def test_people_unit_filter_requires_unit_read_authority():
    profiles, rows, ids, (root, *_rest) = _department_people()
    access = FakeAccess()

    def require(operation):
        access.required.append(operation)
        if operation.resource_type == "organization_unit":
            raise AccessDeniedError()

    access.require = require  # type: ignore[method-assign]
    service, *_ = make_service(access=access, profiles=profiles)
    with pytest.raises(AccessDeniedError):
        service.people("", None, 20, 0, root, True)
    assert not profiles.member_calls


def test_people_organization_filter_covers_every_unit_of_that_organization_only():
    profiles, rows, ids, (root, child, other) = _department_people()
    org, foreign_org = uuid4(), uuid4()
    profiles.organization_units = {org: {root, child}, foreign_org: {other}}
    service, access, *_ = make_service(profiles=profiles)
    page = service.people("", None, 20, 0, None, True, False, org)
    assert {item.platform_user_id for item in page.items} == {ids[0], ids[1]} and page.total == 2
    foreign = service.people("", None, 20, 0, None, True, False, foreign_org)
    assert [item.platform_user_id for item in foreign.items] == [ids[2]]
    assert ids[4] not in {item.platform_user_id for item in page.items}  # no active membership
    assert profiles.member_calls == [("organization", org), ("organization", foreign_org)]
    assert any(
        op.action == "read" and op.resource_type == "organization" and op.resource_id == org
        for op in access.required
    )


def test_people_organization_filter_conflicts_and_authority():
    profiles, rows, ids, (root, *_rest) = _department_people()
    org = uuid4()
    service, access, *_ = make_service(profiles=profiles)
    for kwargs in (
        {"unit_id": root},
        {"unassigned": True},
    ):
        with pytest.raises(AccountValidationError):
            service.people(
                "", None, 20, 0, kwargs.get("unit_id"), True, kwargs.get("unassigned", False), org
            )
    assert not access.required and not profiles.member_calls
    denied = FakeAccess()

    def require(operation):
        denied.required.append(operation)
        if operation.resource_type == "organization":
            raise AccessDeniedError()

    denied.require = require  # type: ignore[method-assign]
    service, *_ = make_service(access=denied, profiles=profiles)
    with pytest.raises(AccessDeniedError):
        service.people("", None, 20, 0, None, True, False, org)
    assert not profiles.member_calls

