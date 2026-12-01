from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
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
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.security_directory import projection as directory_projection
from agent_platform_api.security_directory.projection import DirectoryTarget, IdProjection
from agent_platform_api.security_directory.service import DirectoryRow, SecurityDirectory, Window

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
        self.committed = 0
        self.rolled_back = 0

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.in_transaction = True
        previous_audits = list(self.audits)
        try:
            yield
        except BaseException:
            self.audits = previous_audits
            self.rolled_back += 1
            raise
        else:
            self.committed += 1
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

    def append_audits(self, decisions: Sequence[AuthorizationDecision]) -> None:
        self.audits.extend(decisions)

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

    def agent_tenant(self, agent_id):  # type: ignore[no-untyped-def]
        return None

    def tenant_names(self, ids):  # type: ignore[no-untyped-def]
        return []

    def principal(self, subject: Subject) -> PrincipalFacts:
        return self.actor if subject.id == ACTOR else PrincipalFacts(subject, True)

    def resource(
        self,
        resource_type: str,
        resource_id: UUID | None,
        environment: str = "default",
        administrative: bool = False,
    ) -> ResourceFacts:
        facts = (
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
        return replace(facts, environment=environment, administrative_lifecycle=administrative)


class Verifier:
    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        if token not in ("human", "machine"):
            raise AuthenticationError()
        return AuthenticatedExternalIdentity(ISSUER, token)


class Source:
    def __init__(self, store: MemoryStore) -> None:
        self.store = store
        self.calls: list[tuple[str, int, int]] = []
        self.candidate_calls: list[tuple[DirectoryTarget, tuple[UUID, ...]]] = []
        self.page_calls: list[tuple[DirectoryTarget, IdProjection, int, int]] = []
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
        self.binding_rows: tuple[IdentityBinding, ...] = (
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

    def rows_for(self, target: DirectoryTarget) -> tuple[DirectoryRow, ...]:
        if target.resource == "identity_provider":
            rows: tuple[DirectoryRow, ...] = self.provider_rows
        elif target.resource == "identity_binding":
            rows = tuple(
                row for row in self.binding_rows if row.platform_user_id == target.parent_id
            )
        elif target.resource == "organization":
            rows = self.organization_rows
        else:
            rows = tuple(
                row
                for row in self.unit_rows
                if row.organization_id == target.parent_id and row.parent_id is None
            )
        return tuple(sorted(rows, key=lambda row: row.id))

    def candidates(
        self, target: DirectoryTarget, exception_ids: tuple[UUID, ...]
    ) -> tuple[tuple[UUID, ...], UUID | None]:
        self.check("candidates:" + target.resource, 0, 0)
        self.candidate_calls.append((target, exception_ids))
        ids = tuple(row.id for row in self.rows_for(target))
        actual = tuple(identity for identity in ids if identity in exception_ids)
        representative = next((identity for identity in ids if identity not in exception_ids), None)
        return actual, representative

    def read_page(
        self, target: DirectoryTarget, projection: IdProjection, limit: int, offset: int
    ) -> tuple[DirectoryRow, ...]:
        assert 1 <= limit <= 101 and 0 <= offset <= 10_000
        self.check("page:" + target.resource, limit, offset)
        self.page_calls.append((target, projection, limit, offset))
        rows = tuple(row for row in self.rows_for(target) if projection.allows(row.id))
        return rows[offset : offset + limit]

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
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.store, self.facts = MemoryStore(), Facts()
        self.source = Source(self.store)
        # Unit-only connection-boundary substitution: production still sees the exact
        # PostgresPrincipalDirectory type, while no test opens a real database connection.
        self.directory = PostgresPrincipalDirectory("synthetic-not-connected")
        monkeypatch.setattr(self.directory, "resolve", self.facts.resolve)
        monkeypatch.setattr(self.directory, "principal", self.facts.principal)
        monkeypatch.setattr(self.directory, "resource", self.facts.resource)
        self.access = AccessApplication(
            self.store,
            self.directory,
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
def fixture(monkeypatch: pytest.MonkeyPatch) -> Fixture:
    return Fixture(monkeypatch)


def install_time_window(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
    start: datetime,
    end: datetime,
    decision_time: datetime | None = None,
) -> None:
    """One synthetic request clock; authorization still uses its real Casbin adapter."""
    instants = iter((start, end))
    monkeypatch.setattr(directory_projection, "_utcnow", lambda: next(instants))
    fixture.access.authorization = AuthorizationService(
        CasbinAuthorizationEngine(), clock=lambda: start if decision_time is None else decision_time
    )


def with_membership_boundary(
    member: MembershipFacts, name: str, instant: datetime
) -> MembershipFacts:
    if name == "effective_from":
        return replace(member, effective_from=instant)
    assert name == "effective_to"
    return replace(member, effective_to=instant)


def test_sparse_authorized_sequence_has_no_empty_continuation_page(fixture: Fixture) -> None:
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
    assert [row.id for row in first.items] == [UUID(int=3)] and first.next_offset is None
    assert second.items == () and second.next_offset is None
    assert any(row.resource_id == UUID(int=1) and not row.allowed for row in fixture.store.audits)
    assert any(row.resource_id == UUID(int=3) and row.allowed for row in fixture.store.audits)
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
    with pytest.raises(AccessDeniedError), fixture.access.authenticated("human"):
        fixture.service.providers(Window())
    assert fixture.source.calls == []


def test_mismatched_parent_and_nonroot_repository_rows_fail_closed(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    for kind in ("platform_user", "identity_binding", "organization", "organization_unit"):
        fixture.grant(kind)
    malformed_bindings = (replace(fixture.source.binding_rows[0], platform_user_id=MACHINE),)
    monkeypatch.setattr(fixture.source, "read_page", lambda *_args: malformed_bindings)
    with pytest.raises(ValueError), fixture.access.authenticated("human"):
        fixture.service.human_bindings(ACTOR, Window())
    malformed_units = (replace(fixture.source.unit_rows[0], parent_id=UUID(int=9)),)
    monkeypatch.setattr(fixture.source, "read_page", lambda *_args: malformed_units)
    with pytest.raises(ValueError), fixture.access.authenticated("human"):
        fixture.service.root_units(UUID(int=4), Window())


def test_window_horizon_is_explicit_not_false_end_of_directory(fixture: Fixture) -> None:
    fixture.grant("identity_provider")
    fixture.source.provider_rows = tuple(
        replace(fixture.source.provider_rows[0], id=UUID(int=number)) for number in range(1, 10_003)
    )
    for row in fixture.source.provider_rows:
        fixture.fact("identity_provider", row.id)
    with fixture.access.authenticated("human"):
        page = fixture.service.providers(Window(1, 10_000))
    assert page.next_offset == 10_001 and len(page.items) == 1
    with pytest.raises(ValueError):
        Window(1, page.next_offset)


@pytest.mark.parametrize("limit,offset", [(0, 0), (101, 0), (1, -1), (1, 10001), (True, 0)])
def test_invalid_authorized_windows_reject(limit: int, offset: int) -> None:
    with pytest.raises(ValueError):
        Window(limit, offset)


def test_no_authenticated_context_means_no_directory_read(fixture: Fixture) -> None:
    fixture.grant("identity_provider")
    with pytest.raises(AuthenticationError):
        fixture.service.providers(Window())
    assert not fixture.source.calls


def test_full_authorized_last_page_does_not_advertise_an_empty_followup(fixture: Fixture) -> None:
    fixture.grant("identity_provider")
    fixture.source.provider_rows = fixture.source.provider_rows[:2]
    with fixture.access.authenticated("human"):
        page = fixture.service.providers(Window(2, 0))
    assert page.items == fixture.source.provider_rows and page.next_offset is None


@pytest.mark.parametrize("effect", [DecisionEffect.ALLOW, DecisionEffect.DENY])
@pytest.mark.parametrize("scope", [DataScope.SELF_OWNED, DataScope.ORGANIZATION])
def test_unknown_scope_facts_override_all_allow_without_exposing_source_size(
    fixture: Fixture, effect: DecisionEffect, scope: DataScope
) -> None:
    fixture.grant("identity_provider")
    fixture.grant("identity_provider", scope=scope, effect=effect)
    with fixture.access.authenticated("human"):
        page = fixture.service.providers(Window(1, 0))
    assert page.items == () and page.next_offset is None
    assert any(row.decision_code == "facts_unavailable" for row in fixture.store.audits)


@pytest.mark.parametrize("layer", ["application", "directory", "authorization", "engine"])
def test_projection_rejects_custom_authority_types_before_repository_reads(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, layer: str
) -> None:
    class OtherApplication(AccessApplication):
        pass

    class OtherDirectory(PostgresPrincipalDirectory):
        pass

    class OtherAuthorization(AuthorizationService):
        pass

    class OtherEngine(CasbinAuthorizationEngine):
        pass

    fixture.grant("identity_provider")
    with fixture.access.authenticated("human"):
        if layer == "application":
            monkeypatch.setattr(
                fixture.service,
                "access",
                OtherApplication(
                    fixture.store,
                    fixture.directory,
                    Verifier(),
                    fixture.access.authorization,
                    environment="TEST",
                ),
            )
        elif layer == "directory":
            monkeypatch.setattr(fixture.access, "directory", OtherDirectory("not-connected"))
        elif layer == "authorization":
            monkeypatch.setattr(
                fixture.access, "authorization", OtherAuthorization(CasbinAuthorizationEngine())
            )
        else:
            monkeypatch.setattr(fixture.access.authorization, "_engine", OtherEngine())
        with pytest.raises(ValueError):
            fixture.service.providers(Window())
    assert not fixture.source.calls


@pytest.mark.parametrize(
    "kind", ["identity_provider", "identity_binding", "organization", "organization_unit"]
)
def test_projection_rejects_unproved_resource_fact_shapes(fixture: Fixture, kind: str) -> None:
    for resource in (
        "platform_user",
        "identity_provider",
        "identity_binding",
        "organization",
        "organization_unit",
    ):
        fixture.grant(resource)
    identities = {
        "identity_provider": UUID(int=1),
        "identity_binding": UUID(int=8),
        "organization": UUID(int=4),
        "organization_unit": UUID(int=6),
    }
    key = (kind, identities[kind])
    original = fixture.facts.rows[key]
    if kind == "identity_binding":
        changed = replace(original, owner=Subject(MACHINE, SubjectKind.SERVICE))
    elif kind == "organization_unit":
        assert original.id is not None
        changed = replace(original, ancestor_ids=(UUID(int=999), original.id))
    else:
        changed = replace(original, owner=Subject(ACTOR, SubjectKind.HUMAN))
    fixture.facts.rows[key] = changed
    with pytest.raises(ValueError), fixture.access.authenticated("human"):
        if kind == "identity_provider":
            fixture.service.providers(Window())
        elif kind == "identity_binding":
            fixture.service.human_bindings(ACTOR, Window())
        elif kind == "organization":
            fixture.service.organizations(Window())
        else:
            fixture.service.root_units(UUID(int=4), Window())


@pytest.mark.parametrize("boundary_name", ["effective_from", "effective_to"])
def test_membership_boundary_rejects_whole_page_including_a_sql_excluded_future_allow(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, boundary_name: str
) -> None:
    fixture.grant("organization", scope=DataScope.ORGANIZATION)
    current = MembershipFacts(UUID(int=4), UUID(int=6), (UUID(int=6),))
    changing = MembershipFacts(UUID(int=5), UUID(int=7), (UUID(int=7),))
    boundary = NOW + timedelta(seconds=2)
    changing = with_membership_boundary(changing, boundary_name, boundary)
    fixture.facts.actor = replace(fixture.facts.actor, memberships=(current, changing))
    install_time_window(
        fixture, monkeypatch, NOW, NOW + timedelta(seconds=3), NOW + timedelta(seconds=1)
    )
    with pytest.raises(ValueError, match="membership time"), fixture.access.authenticated("human"):
        fixture.service.organizations(Window(1, 0))
    plan = fixture.source.page_calls[-1][1]
    assert plan.allows(UUID(int=4))
    assert plan.allows(UUID(int=5)) is (boundary_name == "effective_to")
    assert fixture.store.rolled_back == 1 and fixture.store.committed == 0
    assert fixture.store.audits and all(not row.allowed for row in fixture.store.audits)


@pytest.mark.parametrize("boundary_name", ["effective_from", "effective_to"])
def test_membership_boundary_at_start_is_stable_but_at_end_is_rejected(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, boundary_name: str
) -> None:
    fixture.grant("identity_provider")
    member = MembershipFacts(UUID(int=4), UUID(int=6), (UUID(int=6),))
    fixture.facts.actor = replace(
        fixture.facts.actor, memberships=(with_membership_boundary(member, boundary_name, NOW),)
    )
    install_time_window(fixture, monkeypatch, NOW, NOW + timedelta(seconds=1), NOW)
    with fixture.access.authenticated("human"):
        assert len(fixture.service.providers(Window()).items) == 3
    end = NOW + timedelta(seconds=1)
    fixture.facts.actor = replace(
        fixture.facts.actor, memberships=(with_membership_boundary(member, boundary_name, end),)
    )
    install_time_window(fixture, monkeypatch, NOW, end, NOW)
    with pytest.raises(ValueError, match="membership time"), fixture.access.authenticated("human"):
        fixture.service.providers(Window())


@pytest.mark.parametrize("boundary_name", ["effective_from", "effective_to"])
def test_timezone_naive_membership_cannot_be_ignored_by_all_scope_projection(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, boundary_name: str
) -> None:
    fixture.grant("identity_provider")
    member = MembershipFacts(UUID(int=4), UUID(int=6), (UUID(int=6),))
    fixture.facts.actor = replace(
        fixture.facts.actor,
        memberships=(with_membership_boundary(member, boundary_name, NOW.replace(tzinfo=None)),),
    )
    install_time_window(fixture, monkeypatch, NOW, NOW + timedelta(seconds=1), NOW)
    with pytest.raises(ValueError, match="membership time"), fixture.access.authenticated("human"):
        fixture.service.providers(Window())


@pytest.mark.parametrize(
    "clock_fault", ["start_naive", "end_naive", "decision_naive", "reversed", "before", "after"]
)
def test_projection_rejects_unproved_clock_interval(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, clock_fault: str
) -> None:
    fixture.grant("identity_provider")
    start, end, decision = NOW, NOW + timedelta(seconds=2), NOW + timedelta(seconds=1)
    if clock_fault == "start_naive":
        start = start.replace(tzinfo=None)
    elif clock_fault == "end_naive":
        end = end.replace(tzinfo=None)
    elif clock_fault == "decision_naive":
        decision = decision.replace(tzinfo=None)
    elif clock_fault == "reversed":
        start, end = end, start
    elif clock_fault == "before":
        decision = start - timedelta(microseconds=1)
    else:
        decision = end + timedelta(microseconds=1)
    install_time_window(fixture, monkeypatch, start, end, decision)
    with pytest.raises(ValueError, match="time"), fixture.access.authenticated("human"):
        fixture.service.providers(Window())
    assert fixture.store.rolled_back == 1 and not any(row.allowed for row in fixture.store.audits)


@pytest.mark.parametrize("changed", ["policy", "policy_content", "principal"])
def test_current_snapshot_change_after_projection_is_not_a_partial_success(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    fixture.grant("identity_provider")
    original = fixture.source.read_page

    def read_page(
        target: DirectoryTarget, projection: IdProjection, limit: int, offset: int
    ) -> tuple[DirectoryRow, ...]:
        rows = original(target, projection, limit, offset)
        if changed == "policy":
            fixture.store.snapshot = replace(
                fixture.store.snapshot, version=fixture.store.snapshot.version + 1
            )
        elif changed == "policy_content":
            fixture.store.snapshot = replace(
                fixture.store.snapshot,
                policies=tuple(
                    replace(policy, effect=DecisionEffect.DENY)
                    for policy in fixture.store.snapshot.policies
                ),
            )
        else:
            fixture.facts.actor = replace(
                fixture.facts.actor,
                memberships=(MembershipFacts(UUID(int=20), UUID(int=21), (UUID(int=21),)),),
            )
        return rows

    monkeypatch.setattr(fixture.source, "read_page", read_page)
    with pytest.raises(ValueError, match="facts changed"), fixture.access.authenticated("human"):
        fixture.service.providers(Window())
    assert fixture.store.rolled_back == 1 and not any(row.allowed for row in fixture.store.audits)


def test_exception_set_keeps_irrelevant_policies_and_inactive_membership_ancestors(
    fixture: Fixture,
) -> None:
    """A policy prefilter or active-membership optimization would invalidate the proof."""
    fixture.grant("identity_provider", scope=DataScope.EXPLICIT_RESOURCES, ids=(UUID(int=801),))
    original = fixture.store.snapshot.policies[0]
    variants = (
        replace(original, role_id=uuid4()),
        replace(original, environment="PROD"),
        replace(original, effect=DecisionEffect.DENY),
        replace(original, enabled=False),
        replace(original, resource_type="organization"),
        replace(original, domain=PermissionDomain.BUSINESS, business_id=uuid4(),
                business_version_id=uuid4()),
    )
    policies = tuple(
        replace(variant, id=uuid4(), resource_ids=(UUID(int=802 + index),))
        for index, variant in enumerate(variants)
    )
    fixture.store.snapshot = replace(fixture.store.snapshot, policies=(original, *policies))
    fixture.facts.actor = replace(
        fixture.facts.actor,
        memberships=(
            MembershipFacts(
                UUID(int=901),
                UUID(int=903),
                (UUID(int=902), UUID(int=903)),
                enabled=False,
                active=False,
                effective_to=NOW - timedelta(days=1),
            ),
            MembershipFacts(
                UUID(int=904),
                UUID(int=906),
                (UUID(int=905), UUID(int=906)),
                effective_from=NOW + timedelta(days=3650),
            ),
        ),
    )
    with fixture.access.authenticated("human"):
        projection = directory_projection.DirectoryProjection(
            fixture.access, DirectoryTarget("identity_provider")
        )
        assert set(projection.exception_ids) == {
            *(UUID(int=identity) for identity in range(801, 808)),
            *(UUID(int=identity) for identity in range(901, 907)),
        }


def test_default_deny_passes_only_allowed_exception_ids_to_page_selection(fixture: Fixture) -> None:
    fixture.grant(
        "identity_provider", scope=DataScope.EXPLICIT_RESOURCES, ids=(UUID(int=1), UUID(int=3))
    )
    fixture.grant(
        "identity_provider",
        scope=DataScope.EXPLICIT_RESOURCES,
        effect=DecisionEffect.DENY,
        ids=(UUID(int=1),),
    )
    with fixture.access.authenticated("human"):
        page = fixture.service.providers(Window(1, 0))
    _, plan, limit, offset = fixture.source.page_calls[-1]
    assert not plan.default_allowed and plan.exceptions == (UUID(int=3),)
    assert (limit, offset) == (2, 0)
    assert [row.id for row in page.items] == [UUID(int=3)] and page.next_offset is None


@pytest.mark.parametrize("fault", ["duplicates", "unsorted", "overflow", "denied_lookahead"])
def test_repository_page_fault_including_lookahead_is_rejected_not_postfiltered(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    fixture.grant("identity_provider")
    first, second, third = fixture.source.provider_rows
    faulty = {
        "duplicates": (first, first),
        "unsorted": (second, first),
        "overflow": (first, second, third),
        "denied_lookahead": (first, second),
    }[fault]
    if fault == "denied_lookahead":
        fixture.grant(
            "identity_provider",
            scope=DataScope.EXPLICIT_RESOURCES,
            effect=DecisionEffect.DENY,
            ids=(second.id,),
        )
    monkeypatch.setattr(fixture.source, "read_page", lambda *_args: faulty)
    with pytest.raises(ValueError), fixture.access.authenticated("human"):
        fixture.service.providers(Window(1, 0))
    assert fixture.store.rolled_back == 1 and not any(row.allowed for row in fixture.store.audits)


@pytest.mark.parametrize("kind", ["binding", "unit"])
@pytest.mark.parametrize("parent_clock", ["before", "after"])
def test_parent_gate_timestamp_must_belong_to_the_same_proved_interval(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, kind: str, parent_clock: str
) -> None:
    for resource in ("platform_user", "identity_binding", "organization", "organization_unit"):
        fixture.grant(resource)
    end = NOW + timedelta(seconds=2)
    install_time_window(fixture, monkeypatch, NOW, end)
    first = (
        NOW - timedelta(microseconds=1)
        if parent_clock == "before"
        else end + timedelta(microseconds=1)
    )
    calls = 0

    def clock() -> datetime:
        nonlocal calls
        calls += 1
        return first if calls == 1 else NOW + timedelta(seconds=1)

    fixture.access.authorization = AuthorizationService(CasbinAuthorizationEngine(), clock=clock)
    with pytest.raises(ValueError, match="time"), fixture.access.authenticated("human"):
        if kind == "binding":
            fixture.service.human_bindings(ACTOR, Window())
        else:
            fixture.service.root_units(UUID(int=4), Window())
    assert calls > 1 and fixture.source.page_calls
    assert fixture.store.rolled_back == 1 and not any(row.allowed for row in fixture.store.audits)


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate_exceptions",
        "unordered_exceptions",
        "foreign_exception",
        "exception_representative",
        "missing_representative",
    ],
)
def test_candidate_protocol_fault_cannot_produce_an_authorized_page(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    fixture.grant("identity_provider")
    fixture.grant(
        "identity_provider",
        scope=DataScope.EXPLICIT_RESOURCES,
        effect=DecisionEffect.DENY,
        ids=(UUID(int=1), UUID(int=3)),
    )
    one, two, three = UUID(int=1), UUID(int=2), UUID(int=3)
    actual, representative = {
        "duplicate_exceptions": ((one, one), two),
        "unordered_exceptions": ((three, one), two),
        "foreign_exception": ((two,), None),
        "exception_representative": ((one, three), one),
        "missing_representative": ((one, three), UUID(int=999)),
    }[fault]
    monkeypatch.setattr(fixture.source, "candidates", lambda *_args: (actual, representative))
    with pytest.raises(ValueError), fixture.access.authenticated("human"):
        fixture.service.providers(Window())
    assert not fixture.source.page_calls
    assert fixture.store.rolled_back == 1 and not any(row.allowed for row in fixture.store.audits)


@pytest.mark.parametrize("has_rows", [False, True])
def test_projection_complexity_limit_is_checked_without_counting_source_rows(
    fixture: Fixture, has_rows: bool
) -> None:
    fixture.grant(
        "identity_provider",
        scope=DataScope.EXPLICIT_RESOURCES,
        ids=tuple(UUID(int=number) for number in range(1, 10_002)),
    )
    if not has_rows:
        fixture.source.provider_rows = ()
    with (
        pytest.raises(ValueError, match="projection is unavailable"),
        fixture.access.authenticated("human"),
    ):
        fixture.service.providers(Window())
    assert not fixture.source.calls
