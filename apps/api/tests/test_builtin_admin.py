"""builtin_admin operator command and the first-start hook; all ports faked."""

import json
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from agent_platform_api.accounts import builtin_admin
from agent_platform_api.accounts.keycloak_admin import KeycloakUser
from agent_platform_api.events.context import current_event_context
from agent_platform_api.identity.domain import (
    BindingStatus,
    IdentityBinding,
    IdentityProvider,
    LifecycleStatus,
    PlatformUser,
)
from agent_platform_api.role.domain import (
    AssignmentStatus,
    PlatformRole,
    PlatformRoleAssignment,
    RoleStatus,
)

ISSUER = "https://identity.invalid/realms/test"
DSN = "postgresql://unused"


class FakeIdentityRepo:
    def __init__(self):
        self.providers = {}
        self.users = {}
        self.bindings = []
        self.bind_contexts = []

    def get_provider_by_issuer(self, issuer):
        return self.providers.get(issuer)

    def add_provider(self, provider):
        self.providers[provider.issuer] = provider
        return provider

    def add_platform_user(self, user):
        self.users[user.id] = user
        return user

    def get_platform_user(self, user_id):
        return self.users.get(user_id)

    def add_binding(self, binding):
        context = current_event_context()
        self.bind_contexts.append(
            None if context is None else (context.actor_id, context.actor_kind)
        )
        self.bindings.append(binding)
        return binding

    def resolve_platform_user_id(self, provider_id, subject):
        for binding in self.bindings:
            if (
                binding.identity_provider_id == provider_id
                and binding.subject == subject
                and binding.status is BindingStatus.ENABLED
            ):
                return binding.platform_user_id
        return None


class FakeRoleRepo:
    def __init__(self):
        self.roles = [
            PlatformRole(
                uuid4(),
                "installation_super_admin",
                "admin",
                "",
                RoleStatus.ACTIVE,
                datetime.now(UTC),
                datetime.now(UTC),
            )
        ]
        self.assignments = []

    def list_roles(self):
        return tuple(self.roles)

    def get_role(self, role_id):
        for role in self.roles:
            if role.id == role_id:
                return role
        return None

    def list_assignments(self, role_id):
        return tuple(a for a in self.assignments if a.role_id == role_id)

    def add_assignment(self, assignment):
        self.assignments.append(assignment)
        return assignment


class FakeAdmin:
    def __init__(self, remote=None):
        self.remote = remote
        self.created = []

    def find_by_username(self, username):
        return self.remote

    def create_user(self, username, password, attributes):
        self.created.append((username, password, attributes))
        return "kc-admin-subject"


@contextmanager
def fake_connect():
    yield


@pytest.fixture
def wired(monkeypatch):
    identity_repo = FakeIdentityRepo()
    role_repo = FakeRoleRepo()
    monkeypatch.setattr(builtin_admin, "PostgresIdentityRepository", lambda dsn: identity_repo)
    monkeypatch.setattr(builtin_admin, "PostgresPlatformRoleRepository", lambda dsn: role_repo)
    monkeypatch.setattr(builtin_admin, "platform_connection", lambda *a, **k: fake_connect())

    class Seeds:
        recorded: list = []

        def __init__(self, dsn):
            pass

        def seed_super_admin(self, user):
            Seeds.recorded.append(user)
            return True

    Seeds.recorded = []
    monkeypatch.setattr(builtin_admin, "InstallationAdminRepository", Seeds)
    identity_repo.seeds = Seeds.recorded
    return identity_repo, role_repo


def _remote(subject="kc-admin-subject", builtin=True):
    attributes = {"platform_builtin_admin": ("true",)} if builtin else {}
    return KeycloakUser(subject, "admin", True, attributes, None)


def test_creates_admin_user_binding_and_role(wired, capsys):
    identity_repo, role_repo = wired
    admin = FakeAdmin(remote=None)
    assert builtin_admin._run(admin, DSN, ISSUER) == 0
    assert admin.created[0][0] == "admin"
    assert admin.created[0][1].get_secret_value() == "admin123"
    assert admin.created[0][2]["platform_builtin_admin"] == ["true"]
    assert len(identity_repo.users) == 1 and len(identity_repo.bindings) == 1
    user = next(iter(identity_repo.users.values()))
    assert user.status is LifecycleStatus.ENABLED
    assert len(role_repo.assignments) == 1
    output = json.loads(capsys.readouterr().out)
    assert output == {
        "platform_user_id": str(user.id),
        "subject": "kc-admin-subject",
        "role_id": str(role_repo.roles[0].id),
        "created": True,
        "adopted": False,
    }
    assert "admin123" not in capsys.readouterr().out
    assert identity_repo.bind_contexts == [(user.id, "human")]
    assert identity_repo.seeds == [user.id]


def test_rerun_existing_bound_admin_is_noop(wired, capsys):
    identity_repo, role_repo = wired
    provider = IdentityProvider(
        uuid4(), "IdP", ISSUER, LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC)
    )
    identity_repo.providers[ISSUER] = provider
    user = PlatformUser(uuid4(), LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC))
    identity_repo.users[user.id] = user
    identity_repo.bindings.append(
        IdentityBinding(
            uuid4(),
            user.id,
            provider.id,
            "kc-admin-subject",
            BindingStatus.ENABLED,
            datetime.now(UTC),
            None,
        )
    )
    role = role_repo.roles[0]
    role_repo.assignments.append(
        PlatformRoleAssignment(
            uuid4(),
            user.id,
            role.id,
            AssignmentStatus.ACTIVE,
            datetime.now(UTC),
            datetime.now(UTC),
            None,
        )
    )
    admin = FakeAdmin(remote=_remote())
    assert builtin_admin._run(admin, DSN, ISSUER) == 0
    assert admin.created == []
    assert len(role_repo.assignments) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["created"] is False and output["platform_user_id"] == str(user.id)


def test_existing_admin_repairs_missing_assignment(wired):
    identity_repo, role_repo = wired
    provider = IdentityProvider(
        uuid4(), "IdP", ISSUER, LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC)
    )
    identity_repo.providers[ISSUER] = provider
    user = PlatformUser(uuid4(), LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC))
    identity_repo.users[user.id] = user
    identity_repo.bindings.append(
        IdentityBinding(
            uuid4(),
            user.id,
            provider.id,
            "kc-admin-subject",
            BindingStatus.ENABLED,
            datetime.now(UTC),
            None,
        )
    )
    admin = FakeAdmin(remote=_remote())
    assert builtin_admin._run(admin, DSN, ISSUER) == 0
    assert len(role_repo.assignments) == 1


def test_unmarked_admin_collides(wired, capsys):
    identity_repo, _ = wired
    admin = FakeAdmin(remote=_remote(builtin=False))
    assert builtin_admin._run(admin, DSN, ISSUER) == 2
    assert capsys.readouterr().err.strip() == "builtin_admin_identity_collision"


def _bind_user(identity_repo, subject, status=LifecycleStatus.ENABLED):
    provider = IdentityProvider(
        uuid4(), "IdP", ISSUER, LifecycleStatus.ENABLED, datetime.now(UTC), datetime.now(UTC)
    )
    identity_repo.providers[ISSUER] = provider
    user = PlatformUser(uuid4(), status, datetime.now(UTC), datetime.now(UTC))
    identity_repo.users[user.id] = user
    identity_repo.bindings.append(
        IdentityBinding(
            uuid4(),
            user.id,
            provider.id,
            subject,
            BindingStatus.ENABLED,
            datetime.now(UTC),
            None,
        )
    )
    return user


def test_marked_admin_without_binding_is_adopted(wired, capsys):
    identity_repo, role_repo = wired
    admin = FakeAdmin(remote=_remote(subject="kc-admin-subject"))
    assert builtin_admin._run(admin, DSN, ISSUER) == 0
    assert admin.created == []
    assert len(identity_repo.users) == 1 and len(identity_repo.bindings) == 1
    binding = identity_repo.bindings[0]
    assert binding.subject == "kc-admin-subject"
    assert identity_repo.bind_contexts == [(binding.platform_user_id, "human")]
    assert len(role_repo.assignments) == 1
    output = json.loads(capsys.readouterr().out)
    assert output["created"] is False and output["adopted"] is True
    assert output["platform_user_id"] == str(binding.platform_user_id)


def test_marked_admin_with_disabled_binding_still_stops(wired, capsys):
    identity_repo, _ = wired
    _bind_user(identity_repo, "kc-admin-subject", LifecycleStatus.DISABLED)
    admin = FakeAdmin(remote=_remote(subject="kc-admin-subject"))
    assert builtin_admin._run(admin, DSN, ISSUER) == 2
    assert capsys.readouterr().err.strip() == "builtin_admin_binding_unavailable"
    assert len(identity_repo.users) == 1


class _Access:
    def __init__(self, state):
        self.repository = type("R", (), {"policy_state": staticmethod(lambda: state)})()
        self.environment = "TEST"


def test_startup_hook_runs_only_when_uninitialized(monkeypatch):
    import agent_platform_api.main as main_module

    calls = []

    class FakeInitializer:
        def __init__(self, repository, keycloak):
            calls.append(("init", repository, keycloak))

        def initialize(self, *, issuer, realm, environment):
            calls.append(("run", issuer, realm, environment))

    monkeypatch.setattr(main_module, "DefaultAdminInitializer", FakeInitializer)
    monkeypatch.setattr(main_module, "InstallationAdminRepository", lambda dsn: object())
    admin = object()
    main_module._initialize_builtin_admin_once(
        _Access((0, False)),
        DSN,
        "https://idp.example/realms/realm-a",
        admin,  # type: ignore[arg-type]
    )
    assert calls[0][0] == "init" and calls[1] == (
        "run",
        "https://idp.example/realms/realm-a",
        "realm-a",
        "TEST",
    )
    calls.clear()
    main_module._initialize_builtin_admin_once(
        _Access((1, True)),
        DSN,
        "https://idp.example/realms/realm-a",
        admin,  # type: ignore[arg-type]
    )
    assert calls == []
    calls.clear()
    main_module._initialize_builtin_admin_once(
        _Access((0, False)),
        DSN,
        "https://idp.example/not-realm",
        admin,  # type: ignore[arg-type]
    )
    assert calls == []


def test_startup_hook_failure_keeps_serving(monkeypatch, caplog):
    import agent_platform_api.main as main_module

    class Boom:
        def __init__(self, *a):
            pass

        def initialize(self, **kwargs):
            raise RuntimeError("kc down")

    monkeypatch.setattr(main_module, "DefaultAdminInitializer", Boom)
    monkeypatch.setattr(main_module, "InstallationAdminRepository", lambda dsn: object())
    with caplog.at_level("WARNING"):
        main_module._initialize_builtin_admin_once(
            _Access((0, False)),
            DSN,
            "https://idp.example/realms/r",
            object(),  # type: ignore[arg-type]
        )
    assert "default_admin_setup_not_confirmed_inspect_before_retry" in caplog.text
