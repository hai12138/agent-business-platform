"""Real application/Casbin authorization with synthetic trusted ports; no PG claim."""
from dataclasses import replace
from typing import Any, cast
from uuid import uuid4

import pytest
from test_platform_development_access import FixtureVerifier, MemoryDirectory, MemoryRepository

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.catalog import ACTION_CATALOG, ADMIN_ACTIONS
from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.authorization.service import AuthorizationService, validate_policy

KIND = "business_policy_management"
ACTIONS = ("read", "create", "update", "disable", "enable")
ROLE, BUSINESS, OTHER, ADMIN = (uuid4() for _ in range(4))


def grant(action="read", kind=KIND):
    return PermissionPolicy(uuid4(), ROLE, PermissionDomain.PLATFORM, action, kind,
                            DecisionEffect.ALLOW, DataScope.EXPLICIT_RESOURCES, "TEST", (BUSINESS,))


class Repository(MemoryRepository):
    snapshot = PolicySnapshot(1, (), True)

    def policy_state(self):
        return self.snapshot.version, self.snapshot.initialized

    def policy_snapshot(self):
        return self.snapshot

    def set(self, policies):
        self.snapshot = replace(self.snapshot, version=self.snapshot.version + 1, policies=policies)


class Directory(MemoryDirectory):
    def __init__(self):
        super().__init__()
        self.facts = PrincipalFacts(self.subject, True, platform_roles=(ROLE,))
        self.owner = Subject(uuid4(), SubjectKind.HUMAN)
        self.lookups = []

    def agent_tenant(self, agent_id):  # type: ignore[no-untyped-def]
        return None

    def tenant_names(self, ids):  # type: ignore[no-untyped-def]
        return []

    def principal(self, subject):
        if subject == self.owner:
            return PrincipalFacts(subject, True, platform_roles=(ADMIN,))
        return replace(self.facts, subject=subject)

    def resource(self, kind, target, environment="TEST", administrative=False):
        self.lookups.append((kind, target))
        return ResourceFacts(
            kind, PermissionDomain.PLATFORM, target, environment, owner=self.owner,
            facts_complete=kind == "business_definition" and target in (BUSINESS, OTHER),
        )


def fixture(mode=PlatformAccessMode.ENFORCED):
    repository, directory = Repository("TEST"), Directory()
    access = AccessApplication(
        cast(Any, repository), cast(Any, directory), FixtureVerifier(),
        AuthorizationService(CasbinAuthorizationEngine(), platform_access_mode=mode), "TEST",
    )
    return access, repository, directory


@pytest.mark.parametrize("mode", list(PlatformAccessMode))
@pytest.mark.parametrize("action", ACTIONS)
def test_current_exact_grants_and_each_required_intersection(mode, action):
    access, store, directory = fixture(mode)
    required = (grant(), grant("read", "business_definition"))
    if action != "read":
        required += (grant(action), grant("update", "business_definition"))
    admin = replace(grant(), role_id=ADMIN, resource_type="installation_admin", action="access",
                    scope=DataScope.ALL, resource_ids=())
    with access.authenticated("synthetic-human"):
        store.set(required + (admin,))
        decision = access.require(Operation(action, KIND, BUSINESS))
        assert decision.subject_id == directory.subject.id and decision.resource_id == BUSINESS
        assert directory.lookups[-1] == ("business_definition", BUSINESS)
        for missing in required:
            store.set(tuple(p for p in required if p != missing))
            # Existing Business authority keeps its approved development behavior.
            expected = mode is PlatformAccessMode.DEVELOPMENT and missing.resource_type != KIND
            assert access.decide(action, KIND, BUSINESS).allowed is expected
        for policy in required:
            store.set(required + (replace(policy, effect=DecisionEffect.DENY),))
            if mode is PlatformAccessMode.ENFORCED or policy.resource_type == KIND:
                with pytest.raises(AccessDeniedError):
                    access.require_query(Operation(action, KIND, BUSINESS))
                assert store.audits[-1].policy_version == store.snapshot.version
        store.set(required)
        directory.facts = replace(directory.facts, platform_roles=())
        assert not access.decide(action, KIND, BUSINESS).allowed


@pytest.mark.parametrize("mode", list(PlatformAccessMode))
@pytest.mark.parametrize("automatic", ["menu_models", None])
def test_no_automatic_management_grants(mode, automatic):
    access, store, _ = fixture(mode)
    if automatic:
        store.set((replace(grant(), resource_type=automatic, action="access",
                           scope=DataScope.ALL, resource_ids=()),))
    with access.authenticated("synthetic-human"):
        for action in ACTIONS:
            with pytest.raises(AccessDeniedError):
                access.require(Operation(action, KIND, BUSINESS))


@pytest.mark.parametrize("mode", list(PlatformAccessMode))
@pytest.mark.parametrize("action", ACTIONS)
def test_installation_admin_inherits_management_without_business_grant(mode, action):
    access, store, _ = fixture(mode)
    admin = replace(
        grant(), resource_type="installation_admin", action="access",
        scope=DataScope.ALL, resource_ids=(),
    )
    with access.authenticated("synthetic-human"):
        store.set((admin,))
        decision = access.require(Operation(action, KIND, BUSINESS))
        assert decision.resource_id == BUSINESS
        # Explicit DENY on the management resource still prevails over admin inheritance.
        store.set((admin, replace(grant(action), effect=DecisionEffect.DENY)))
        with pytest.raises(AccessDeniedError):
            access.require_query(Operation(action, KIND, BUSINESS))
        # Explicit DENY on installation_admin itself denies the admin too.
        store.set((admin, replace(admin, id=uuid4(), effect=DecisionEffect.DENY)))
        with pytest.raises(AccessDeniedError):
            access.require_query(Operation(action, KIND, BUSINESS))
        store.set((admin,))


@pytest.mark.parametrize("case", ["service", "PROD"])
def test_admin_inheritance_keeps_test_human_boundary(case):
    access, store, directory = fixture(PlatformAccessMode.ENFORCED)
    store.set((replace(
        grant(), resource_type="installation_admin", action="access",
        scope=DataScope.ALL, resource_ids=(),
    ),))
    if case == "service":
        directory.subject = Subject(directory.subject.id, SubjectKind.SERVICE)
    else:
        access.environment = store.environment = case
    with access.authenticated("synthetic-human"):
        with pytest.raises(AccessDeniedError):
            access.require_query(Operation("read", KIND, BUSINESS))


@pytest.mark.parametrize("case", ["other", "unknown", "missing", "child", "selector", "service",
                                  "disabled", "facts", "uninitialized", "PROD", "default"])
def test_fail_closed_for_parent_identity_context_and_query(case):
    access, store, directory = fixture(PlatformAccessMode.DEVELOPMENT)
    store.set((grant(),))
    operation = Operation("read", KIND, BUSINESS)
    if case in ("other", "unknown", "missing"):
        target = {"other": OTHER, "unknown": uuid4(), "missing": None}[case]
        operation = replace(operation, resource_id=target)
    elif case == "child":
        operation = replace(operation, child_id=uuid4())
    elif case == "selector":
        operation = replace(
            operation, target_resource_type="platform_user", target_resource_id=uuid4(),
        )
    elif case == "service":
        directory.subject = Subject(directory.subject.id, SubjectKind.SERVICE)
    elif case in ("disabled", "facts"):
        directory.facts = replace(
            directory.facts, **{"enabled" if case == "disabled" else "facts_complete": False},
        )
    elif case == "uninitialized":
        store.snapshot = replace(store.snapshot, initialized=False)
    else:
        access.environment = store.environment = case
    with access.authenticated("synthetic-human"):
        with pytest.raises(AccessDeniedError):
            access.require_query(operation)
        assert not store.audits[-1].allowed


def test_verified_identity_and_finite_catalog_without_bootstrap_expansion():
    access, _, _ = fixture()
    with pytest.raises(AuthenticationError):
        access.require(Operation("read", KIND, BUSINESS))
    for token in ("forged", "synthetic-unbound"):
        with pytest.raises(AuthenticationError), access.authenticated(token):
            pytest.fail("unverified identity admitted")
    assert {a.action for a in ACTION_CATALOG if a.resource_type == KIND} == set(ACTIONS)
    assert not any(a.resource_type == KIND for a in ADMIN_ACTIONS)
    with pytest.raises(ValueError):
        validate_policy(replace(grant(), domain=PermissionDomain.BUSINESS))
    with pytest.raises(ValueError):
        validate_policy(replace(
            grant(), resource_type="business_resource", domain=PermissionDomain.BUSINESS,
        ))


@pytest.mark.parametrize("scope", list(DataScope))
@pytest.mark.parametrize("environment", ["TEST", "PROD", "default"])
def test_management_policy_requires_explicit_business_ids_and_test(scope, environment):
    policy = replace(grant(), scope=scope, environment=environment,
                     resource_ids=(BUSINESS,) if scope is DataScope.EXPLICIT_RESOURCES else ())
    if scope is DataScope.EXPLICIT_RESOURCES and environment == "TEST":
        validate_policy(policy)
        for ids in ((), (BUSINESS, BUSINESS), ("not-a-uuid",)):
            with pytest.raises(ValueError):
                validate_policy(replace(policy, resource_ids=ids))
    else:
        with pytest.raises(ValueError):
            validate_policy(policy)
