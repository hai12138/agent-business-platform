from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    AuthorizationDecision,
    DataScope,
    DecisionEffect,
    MembershipFacts,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.domain import (
    BindingStatus,
    IdentityBinding,
    IdentityProvider,
    LifecycleStatus,
    PlatformUser,
)
from agent_platform_api.organization.domain import (
    Organization,
    OrganizationStatus,
    OrganizationUnit,
)
from agent_platform_api.security_directory.service import SecurityDirectory, Window

NOW = datetime(2026, 10, 10, tzinfo=UTC)
ACTOR = UUID(int=100)
ROLE = UUID(int=101)
MACHINE = UUID(int=102)
ISSUER = "https://directory.example.test"


class MemoryStore:
    """Synthetic storage, with the actual AccessApplication and Casbin decision path."""

    def __init__(self) -> None:
        self.snapshot = PolicySnapshot(1, (), True)
        self.audits: list[AuthorizationDecision] = []
        self.user_rows = {ACTOR: PlatformUser(ACTOR, LifecycleStatus.ENABLED, NOW, NOW)}
        self.in_transaction = False

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.in_transaction = True
        try:
            yield
        finally:
            self.in_transaction = False

    def policy_state(self) -> tuple[int, bool]:
        return self.snapshot.version, self.snapshot.initialized

    def trust_configuration(self) -> tuple[str, str | None]:
        return "TEST", ISSUER

    def policy_snapshot(self) -> PolicySnapshot:
        return self.snapshot

    def append_audit(self, decision: AuthorizationDecision) -> None:
        self.audits.append(decision)

    def replace_role_policies(
        self,
        domain: PermissionDomain,
        role_id: UUID,
        policies: tuple[PermissionPolicy, ...],
        *,
        expected_version: int,
        actor_id: UUID,
    ) -> PolicySnapshot:
        raise AssertionError("directory reads must not write policies")

    def users(self) -> tuple[PlatformUser, ...]:
        return tuple(self.user_rows.values())

    def user(self, user_id: UUID) -> PlatformUser | None:
        return self.user_rows.get(user_id)

    def assignment_belongs(
        self, domain: PermissionDomain, role_id: UUID, assignment_id: UUID
    ) -> bool:
        return False


class Facts:
    def __init__(self) -> None:
        self.actor = PrincipalFacts(Subject(ACTOR, SubjectKind.HUMAN), True, (ROLE,))
        self.rows: dict[tuple[str, UUID], ResourceFacts] = {}

    def resolve(self, issuer: str, subject: str) -> Subject | None:
        if issuer != ISSUER:
            return None
        return {"human": self.actor.subject, "machine": Subject(MACHINE, SubjectKind.SERVICE)}.get(
            subject
        )

    def principal(self, subject: Subject) -> PrincipalFacts:
        return self.actor if subject.id == ACTOR else PrincipalFacts(subject, True)

    def resource(
        self,
        resource_type: str,
        resource_id: UUID | None,
        environment: str = "default",
        administrative: bool = False,
    ) -> ResourceFacts:
        return (
            self.rows.get(
                (resource_type, resource_id),
                ResourceFacts(
                    resource_type,
                    PermissionDomain.PLATFORM,
                    resource_id,
                    environment,
                    facts_complete=resource_id is None,
                ),
            )
            if resource_id is not None
            else ResourceFacts(resource_type, PermissionDomain.PLATFORM, environment=environment)
        )


class Verifier:
    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        if token not in ("human", "machine"):
            raise AuthenticationError()
        return AuthenticatedExternalIdentity(ISSUER, token)


class Source:
    def __init__(self, store: MemoryStore) -> None:
        self.store = store
        self.calls: list[tuple[str, int, int]] = []
        self.provider_rows = tuple(
            IdentityProvider(
                UUID(int=i),
                f"Provider {i}",
                f"https://p{i}.example.test",
                LifecycleStatus.ENABLED,
                NOW,
                NOW,
            )
            for i in (1, 2, 3)
        )
        self.organization_rows = tuple(
            Organization(
                UUID(int=i),
                f"Organization {i}",
                f"org-{i}",
                OrganizationStatus.ENABLED,
                NOW,
                NOW,
            )
            for i in (4, 5)
        )
        self.unit_rows = tuple(
            OrganizationUnit(
                UUID(int=i + 2),
                UUID(int=i),
                None,
                f"Unit {i}",
                f"unit-{i}",
                OrganizationStatus.ENABLED,
                0,
                NOW,
                NOW,
            )
            for i in (4, 5)
        )
        self.binding_rows = (
            IdentityBinding(
                UUID(int=8),
                ACTOR,
                UUID(int=1),
                "synthetic-human",
                BindingStatus.ENABLED,
                NOW,
                None,
            ),
        )

    def check(self, kind: str, limit: int, offset: int) -> None:
        assert self.store.in_transaction
        self.calls.append((kind, limit, offset))

    def providers(self, limit: int, offset: int) -> tuple[IdentityProvider, ...]:
        self.check("providers", limit, offset)
        return self.provider_rows[offset : offset + limit]

    def human_bindings(self, user_id: UUID, limit: int, offset: int) -> tuple[IdentityBinding, ...]:
        self.check("bindings", limit, offset)
        return self.binding_rows[offset : offset + limit]

    def organizations(self, limit: int, offset: int) -> tuple[Organization, ...]:
        self.check("organizations", limit, offset)
        return self.organization_rows[offset : offset + limit]

    def root_units(
        self, organization_id: UUID, limit: int, offset: int
    ) -> tuple[OrganizationUnit, ...]:
        self.check("units", limit, offset)
        return tuple(row for row in self.unit_rows if row.organization_id == organization_id)[
            offset : offset + limit
        ]


class Fixture:
    def __init__(self) -> None:
        self.store, self.facts = MemoryStore(), Facts()
        self.source = Source(self.store)
        self.access = AccessApplication(
            self.store,
            self.facts,
            Verifier(),
            AuthorizationService(CasbinAuthorizationEngine()),
            environment="TEST",
        )
        self.service = SecurityDirectory(self.access, self.source)
        self.fact("platform_user", ACTOR, owner=Subject(ACTOR, SubjectKind.HUMAN))
        for row in self.source.provider_rows:
            self.fact("identity_provider", row.id)
        for organization in self.source.organization_rows:
            self.fact("organization", organization.id, organization_id=organization.id)
        for unit in self.source.unit_rows:
            self.fact(
                "organization_unit", unit.id, organization_id=unit.organization_id, unit_id=unit.id
            )
        for binding in self.source.binding_rows:
            self.fact("identity_binding", binding.id, owner=Subject(ACTOR, SubjectKind.HUMAN))

    def fact(
        self,
        kind: str,
        identity: UUID,
        *,
        organization_id: UUID | None = None,
        unit_id: UUID | None = None,
        owner: Subject | None = None,
    ) -> None:
        self.facts.rows[(kind, identity)] = ResourceFacts(
            kind,
            PermissionDomain.PLATFORM,
            identity,
            "TEST",
            organization_id,
            unit_id,
            ancestor_ids=(unit_id,) if unit_id else (),
            organization_enabled=True if organization_id else None,
            owner=owner,
        )

    def grant(
        self,
        kind: str,
        *,
        effect: DecisionEffect = DecisionEffect.ALLOW,
        scope: DataScope = DataScope.ALL,
        ids: tuple[UUID, ...] = (),
    ) -> None:
        snapshot = self.store.snapshot
        policy = PermissionPolicy(
            uuid4(),
            ROLE,
            PermissionDomain.PLATFORM,
            "read",
            kind,
            effect,
            scope,
            "TEST",
            resource_ids=ids,
        )
        self.store.snapshot = replace(
            snapshot, version=snapshot.version + 1, policies=(*snapshot.policies, policy)
        )


@pytest.fixture
def fixture() -> Fixture:
    return Fixture()


def test_sparse_windows_never_refill_or_hide_source_continuation(fixture: Fixture) -> None:
    fixture.grant(
        "identity_provider", scope=DataScope.EXPLICIT_RESOURCES, ids=(UUID(int=1), UUID(int=3))
    )
    fixture.grant(
        "identity_provider",
        effect=DecisionEffect.DENY,
        scope=DataScope.EXPLICIT_RESOURCES,
        ids=(UUID(int=1),),
    )
    with fixture.access.authenticated("human"):
        first = fixture.service.providers(Window(2, 0))
        second = fixture.service.providers(Window(2, 2))
    assert first.items == () and first.next_offset == 2
    assert [row.id for row in second.items] == [UUID(int=3)] and second.next_offset is None
    assert fixture.source.calls == [("providers", 2, 0), ("providers", 2, 2)]
    assert [row.resource_id for row in fixture.store.audits if row.resource_id] == [
        UUID(int=1),
        UUID(int=2),
        UUID(int=3),
    ]
    assert sum(row.decision_code == "filtered_query" for row in fixture.store.audits) == 2


def test_parent_access_is_not_child_access_and_machine_is_not_human(fixture: Fixture) -> None:
    fixture.grant("platform_user")
    fixture.grant("organization")
    with fixture.access.authenticated("human"):
        with pytest.raises(AccessDeniedError):
            fixture.service.human_bindings(ACTOR, Window())
        with pytest.raises(AccessDeniedError):
            fixture.service.root_units(UUID(int=4), Window())
    fixture.grant("identity_binding")
    fixture.grant("organization_unit")
    with fixture.access.authenticated("human"):
        for identity in (MACHINE, uuid4()):
            with pytest.raises(AccessDeniedError):
                fixture.service.human_bindings(identity, Window())
        with pytest.raises(AccessDeniedError):
            fixture.service.root_units(uuid4(), Window())
    assert not fixture.source.calls


def test_self_binding_and_organization_scopes_use_stored_facts(fixture: Fixture) -> None:
    fixture.grant("platform_user", scope=DataScope.SELF_OWNED)
    fixture.grant("identity_binding", scope=DataScope.SELF_OWNED)
    fixture.grant("organization", scope=DataScope.ORGANIZATION)
    fixture.grant("organization_unit", scope=DataScope.ORGANIZATION)
    fixture.facts.actor = replace(
        fixture.facts.actor,
        memberships=(MembershipFacts(UUID(int=4), UUID(int=6), (UUID(int=6),)),),
    )
    with fixture.access.authenticated("human"):
        assert len(fixture.service.human_bindings(ACTOR, Window()).items) == 1
        assert [row.id for row in fixture.service.organizations(Window()).items] == [UUID(int=4)]
        assert [row.id for row in fixture.service.root_units(UUID(int=4), Window()).items] == [
            UUID(int=6)
        ]
        with pytest.raises(AccessDeniedError):
            fixture.service.root_units(UUID(int=5), Window())


@pytest.mark.parametrize("reason", ["deny", "revoke", "disabled", "incomplete", "environment"])
def test_current_authority_rejects_before_source_read(fixture: Fixture, reason: str) -> None:
    fixture.grant("identity_provider")
    with fixture.access.authenticated("human"):
        assert len(fixture.service.providers(Window()).items) == 3
    fixture.source.calls.clear()
    if reason == "deny":
        fixture.grant("identity_provider", effect=DecisionEffect.DENY)
    elif reason == "revoke":
        fixture.facts.actor = replace(fixture.facts.actor, platform_roles=())
    elif reason == "disabled":
        fixture.facts.actor = replace(fixture.facts.actor, enabled=False)
    elif reason == "incomplete":
        fixture.facts.actor = replace(fixture.facts.actor, facts_complete=False)
    else:
        fixture.store.snapshot = replace(
            fixture.store.snapshot,
            version=fixture.store.snapshot.version + 1,
            policies=tuple(
                replace(rule, environment="PROD") for rule in fixture.store.snapshot.policies
            ),
        )
    with fixture.access.authenticated("human"), pytest.raises(AccessDeniedError):
        fixture.service.providers(Window())
    assert fixture.source.calls == []


def test_mismatched_parent_and_nonroot_repository_rows_fail_closed(fixture: Fixture) -> None:
    for kind in ("platform_user", "identity_binding", "organization", "organization_unit"):
        fixture.grant(kind)
    fixture.source.binding_rows = (
        replace(fixture.source.binding_rows[0], platform_user_id=MACHINE),
    )
    with fixture.access.authenticated("human"), pytest.raises(ValueError, match="boundary"):
        fixture.service.human_bindings(ACTOR, Window())
    fixture.source.unit_rows = (replace(fixture.source.unit_rows[0], parent_id=UUID(int=9)),)
    with fixture.access.authenticated("human"), pytest.raises(ValueError, match="boundary"):
        fixture.service.root_units(UUID(int=4), Window())


def test_window_horizon_is_explicit_not_false_end_of_directory(fixture: Fixture) -> None:
    fixture.grant("identity_provider")
    fixture.source.provider_rows = (fixture.source.provider_rows[0],) * 10_001
    with fixture.access.authenticated("human"):
        page = fixture.service.providers(Window(1, 10_000))
    assert page.next_offset == 10_001 and len(page.items) == 1
    with pytest.raises(ValueError):
        Window(1, page.next_offset)


@pytest.mark.parametrize("limit,offset", [(0, 0), (101, 0), (1, -1), (1, 10001), (True, 0)])
def test_invalid_source_windows_reject(limit: int, offset: int) -> None:
    with pytest.raises(ValueError):
        Window(limit, offset)


def test_no_authenticated_context_means_no_directory_read(fixture: Fixture) -> None:
    fixture.grant("identity_provider")
    with pytest.raises(AuthenticationError):
        fixture.service.providers(Window())
    assert not fixture.source.calls
