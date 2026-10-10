"""Maintenance domain/service contracts with real AccessApplication and Casbin.

The repository is an explicit synthetic boundary double. These tests do not claim
PostgreSQL CAS, trigger history, Outbox, legacy-write revision or production routing
coverage. Run with the separately reviewed catalog/facts patch actually installed;
no test installs a catalog or permission shim.
"""

from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from test_security_directory_service import ACTOR, MACHINE, NOW, ROLE, Fixture

from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    MembershipFacts,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.identity.domain import LifecycleStatus, PlatformUser
from agent_platform_api.security_maintenance.domain import (
    HumanProfile,
    MaintenanceConflictError,
    MaintenanceNotFoundError,
    MaintenanceValidationError,
    OrganizationMetadata,
    ProfileRecord,
    UnitMetadata,
    revision,
    sort_order,
)
from agent_platform_api.security_maintenance.service import SecurityMaintenance

ORG_ID = UUID(int=4)
UNIT_ID = UUID(int=6)
OTHER = UUID(int=200)
PROFILE = HumanProfile(
    "Synthetic Profile", "synthetic-alias", "+12025550199", "person@example.test"
)


class Repository:
    def __init__(self, base: Fixture) -> None:
        self.base = base
        self.calls: list[tuple[str, UUID]] = []
        self.profiles: dict[UUID, ProfileRecord] = {}
        self.organizations = {
            row.id: OrganizationMetadata(row, 1) for row in base.source.organization_rows
        }
        self.units = {row.id: UnitMetadata(row, 1) for row in base.source.unit_rows}

    def _call(self, kind: str, identity: UUID) -> None:
        assert self.base.store.in_transaction
        self.calls.append((kind, identity))

    def get_profile(self, user_id: UUID) -> ProfileRecord:
        self._call("get_profile", user_id)
        return self.profiles.get(user_id, ProfileRecord(user_id, 0, None, None))

    def put_profile(
        self, user_id: UUID, expected_revision: int, profile: HumanProfile
    ) -> ProfileRecord:
        self._call("put_profile", user_id)
        current = self.profiles.get(user_id, ProfileRecord(user_id, 0, None, None))
        if current.revision != expected_revision or any(
            row.platform_user_id != user_id
            and row.profile is not None
            and row.profile.username == profile.username
            for row in self.profiles.values()
        ):
            raise MaintenanceConflictError("metadata conflict")
        saved = ProfileRecord(user_id, expected_revision + 1, profile, NOW)
        self.profiles[user_id] = saved
        return saved

    def get_organization(self, organization_id: UUID) -> OrganizationMetadata | None:
        self._call("get_organization", organization_id)
        return self.organizations.get(organization_id)

    def put_organization(
        self, organization_id: UUID, expected_revision: int, name: str, code: str
    ) -> OrganizationMetadata:
        self._call("put_organization", organization_id)
        current = self.organizations.get(organization_id)
        if current is None:
            raise MaintenanceNotFoundError("target unavailable")
        if current.revision != expected_revision:
            raise MaintenanceConflictError("metadata conflict")
        saved = OrganizationMetadata(
            replace(current.record, name=name, code=code), expected_revision + 1
        )
        self.organizations[organization_id] = saved
        return saved

    def get_unit(self, unit_id: UUID) -> UnitMetadata | None:
        self._call("get_unit", unit_id)
        return self.units.get(unit_id)

    def put_unit(
        self, unit_id: UUID, expected_revision: int, name: str, code: str, sort_order: int
    ) -> UnitMetadata:
        self._call("put_unit", unit_id)
        current = self.units.get(unit_id)
        if current is None:
            raise MaintenanceNotFoundError("target unavailable")
        if current.revision != expected_revision:
            raise MaintenanceConflictError("metadata conflict")
        saved = UnitMetadata(
            replace(current.record, name=name, code=code, sort_order=sort_order),
            expected_revision + 1,
        )
        self.units[unit_id] = saved
        return saved


class Scenario:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.base = Fixture(monkeypatch)
        self.access, self.store, self.facts = self.base.access, self.base.store, self.base.facts
        self.repository = Repository(self.base)
        self.service = SecurityMaintenance(self.access, self.repository)
        self.store.user_rows[OTHER] = PlatformUser(OTHER, LifecycleStatus.ENABLED, NOW, NOW)
        for identity in (ACTOR, OTHER):
            for kind in ("platform_user", "platform_user_profile"):
                self.base.fact(kind, identity, owner=Subject(identity, SubjectKind.HUMAN))

        # Deliberately stronger than the real PG Service directory: synthetic ALL or
        # explicit Platform rights must still fail the maintenance Human-only boundary.
        def principal(subject: Subject) -> PrincipalFacts:
            if subject.kind is SubjectKind.SERVICE:
                return PrincipalFacts(subject, True, platform_roles=(ROLE,))
            return self.facts.principal(subject)

        monkeypatch.setattr(self.access.directory, "principal", principal)

    def grant(
        self,
        kind: str,
        action: str = "read",
        *,
        effect: DecisionEffect = DecisionEffect.ALLOW,
        scope: DataScope = DataScope.ALL,
        ids: tuple[UUID, ...] = (),
        environment: str = "TEST",
    ) -> None:
        policy = PermissionPolicy(
            uuid4(),
            ROLE,
            PermissionDomain.PLATFORM,
            action,
            kind,
            effect,
            scope,
            environment,
            resource_ids=ids,
        )
        current = self.store.snapshot
        self.store.snapshot = replace(
            current, version=current.version + 1, policies=(*current.policies, policy)
        )


@pytest.fixture
def maintenance(monkeypatch: pytest.MonkeyPatch) -> Scenario:
    return Scenario(monkeypatch)


def profile_rights(maintenance: Scenario) -> None:
    maintenance.grant("platform_user")
    maintenance.grant("platform_user_profile")
    maintenance.grant("platform_user_profile", "update")


def test_absent_profile_is_explicit_without_backfill_or_identity_changes(
    maintenance: Scenario,
) -> None:
    profile_rights(maintenance)
    before = dict(maintenance.store.user_rows)
    with maintenance.access.authenticated("human"):
        record = maintenance.service.profile(ACTOR)
    assert record == ProfileRecord(ACTOR, 0, None, None)
    assert maintenance.repository.profiles == {} and maintenance.store.user_rows == before


@pytest.mark.parametrize("action", ["read", "update"])
@pytest.mark.parametrize("missing", ["parent", "profile"])
def test_parent_and_profile_permissions_are_independent_and_precede_private_reads(
    maintenance: Scenario, action: str, missing: str
) -> None:
    if missing != "parent":
        maintenance.grant("platform_user")
        maintenance.grant("platform_user", "update")
    if missing != "profile":
        maintenance.grant("platform_user_profile", action)
    with pytest.raises(AccessDeniedError), maintenance.access.authenticated("human"):
        if action == "read":
            maintenance.service.profile(ACTOR)
        else:
            maintenance.service.put_profile(ACTOR, 0, PROFILE)
    assert maintenance.repository.calls == [] and maintenance.repository.profiles == {}
    assert maintenance.store.audits and all(not row.allowed for row in maintenance.store.audits)


@pytest.mark.parametrize("granted", ["read", "update"])
def test_profile_read_and_update_do_not_imply_each_other(
    maintenance: Scenario, granted: str
) -> None:
    maintenance.grant("platform_user")
    maintenance.grant("platform_user_profile", granted)
    with pytest.raises(AccessDeniedError), maintenance.access.authenticated("human"):
        if granted == "read":
            maintenance.service.put_profile(ACTOR, 0, PROFILE)
        else:
            maintenance.service.profile(ACTOR)
    assert not maintenance.repository.calls


def test_write_only_profile_permission_returns_submitted_receipt_without_read_grant(
    maintenance: Scenario,
) -> None:
    maintenance.grant("platform_user")
    maintenance.grant("platform_user_profile", "update")
    with maintenance.access.authenticated("human"):
        saved = maintenance.service.put_profile(ACTOR, 0, PROFILE)
    assert saved == ProfileRecord(ACTOR, 1, PROFILE, NOW)
    with pytest.raises(AccessDeniedError), maintenance.access.authenticated("human"):
        maintenance.service.profile(ACTOR)
    assert maintenance.repository.calls == [("put_profile", ACTOR)]


@pytest.mark.parametrize("scope", [DataScope.SELF_OWNED, DataScope.EXPLICIT_RESOURCES])
def test_self_and_explicit_profile_authority_remain_exact_human_scopes(
    maintenance: Scenario, scope: DataScope
) -> None:
    maintenance.grant("platform_user")
    maintenance.grant(
        "platform_user_profile",
        scope=scope,
        ids=(ACTOR,) if scope is DataScope.EXPLICIT_RESOURCES else (),
    )
    with maintenance.access.authenticated("human"):
        assert maintenance.service.profile(ACTOR).platform_user_id == ACTOR
    with pytest.raises(AccessDeniedError), maintenance.access.authenticated("human"):
        maintenance.service.profile(OTHER)
    assert maintenance.repository.calls == [("get_profile", ACTOR)]


@pytest.mark.parametrize("restriction", ["deny", "environment", "organization"])
def test_profile_all_never_bypasses_deny_environment_or_unknown_organization_scope(
    maintenance: Scenario, restriction: str
) -> None:
    maintenance.grant("platform_user")
    if restriction == "environment":
        maintenance.grant("platform_user_profile", environment="PROD")
    else:
        maintenance.grant("platform_user_profile")
        maintenance.grant(
            "platform_user_profile",
            effect=DecisionEffect.DENY if restriction == "deny" else DecisionEffect.ALLOW,
            scope=DataScope.EXPLICIT_RESOURCES if restriction == "deny" else DataScope.ORGANIZATION,
            ids=(ACTOR,) if restriction == "deny" else (),
        )
    maintenance.facts.actor = replace(
        maintenance.facts.actor, memberships=(MembershipFacts(ORG_ID, UNIT_ID, (UNIT_ID,)),)
    )
    with pytest.raises(AccessDeniedError), maintenance.access.authenticated("human"):
        maintenance.service.profile(ACTOR)
    assert not maintenance.repository.calls


@pytest.mark.parametrize("kind", ["profile", "organization", "unit"])
@pytest.mark.parametrize("action", ["read", "update"])
@pytest.mark.parametrize("scope", [DataScope.ALL, DataScope.EXPLICIT_RESOURCES])
def test_service_actor_with_synthetic_platform_rights_is_explicitly_denied_and_audited(
    maintenance: Scenario, kind: str, action: str, scope: DataScope
) -> None:
    resource, identity = {
        "profile": ("platform_user_profile", ACTOR),
        "organization": ("organization", ORG_ID),
        "unit": ("organization_unit", UNIT_ID),
    }[kind]
    maintenance.grant("platform_user")
    for verb in ("read", "update"):
        maintenance.grant(
            resource,
            verb,
            scope=scope,
            ids=(identity,) if scope is DataScope.EXPLICIT_RESOURCES else (),
        )
    # Prove the generic engine would allow; the dedicated service must independently deny.
    with maintenance.access.authenticated("machine"):
        assert maintenance.access.decide(action, resource, identity).allowed
    maintenance.store.audits.clear()
    with pytest.raises(AccessDeniedError), maintenance.access.authenticated("machine"):
        if kind == "profile":
            if action == "read":
                maintenance.service.profile(identity)
            else:
                maintenance.service.put_profile(identity, 0, PROFILE)
        elif kind == "organization":
            if action == "read":
                maintenance.service.organization(identity)
            else:
                maintenance.service.put_organization(identity, 1, "Edited", "edited")
        elif action == "read":
            maintenance.service.unit(identity)
        else:
            maintenance.service.put_unit(identity, 1, "Edited", "edited", 2)
    assert not maintenance.repository.calls
    assert len(maintenance.store.audits) == 1
    denied = maintenance.store.audits[0]
    assert not denied.allowed and denied.decision_code == "human_required"
    assert denied.subject_id == MACHINE and denied.subject_type is SubjectKind.SERVICE


def test_disabled_human_profile_is_readable_but_not_writable(maintenance: Scenario) -> None:
    profile_rights(maintenance)
    maintenance.store.user_rows[OTHER] = replace(
        maintenance.store.user_rows[OTHER], status=LifecycleStatus.DISABLED
    )
    with maintenance.access.authenticated("human"):
        assert maintenance.service.profile(OTHER) == ProfileRecord(OTHER, 0, None, None)
    with pytest.raises(MaintenanceConflictError), maintenance.access.authenticated("human"):
        maintenance.service.put_profile(OTHER, 0, PROFILE)
    assert maintenance.repository.calls == [("get_profile", OTHER)]


@pytest.mark.parametrize("target", [MACHINE, UUID(int=999)])
def test_service_id_or_missing_parent_never_reaches_profile_repository(
    maintenance: Scenario, target: UUID
) -> None:
    profile_rights(maintenance)
    with pytest.raises(AccessDeniedError), maintenance.access.authenticated("human"):
        maintenance.service.profile(target)
    assert not maintenance.repository.calls


def test_profile_write_returns_stored_revision_without_basic_identity_or_raw_audit_changes(
    maintenance: Scenario,
) -> None:
    profile_rights(maintenance)
    before = dict(maintenance.store.user_rows)
    padded = replace(
        PROFILE, name="  Synthetic Profile  ", username=" synthetic-alias ", phone=" +12025550199 "
    )
    with maintenance.access.authenticated("human"):
        saved = maintenance.service.put_profile(ACTOR, 0, padded)
        assert saved == ProfileRecord(ACTOR, 1, PROFILE, NOW)
        assert maintenance.service.profile(ACTOR) == saved
    with pytest.raises(MaintenanceConflictError), maintenance.access.authenticated("human"):
        maintenance.service.put_profile(ACTOR, 0, replace(PROFILE, phone="+12025550188"))
    assert maintenance.repository.profiles[ACTOR] == saved
    assert maintenance.store.user_rows == before
    for private in (PROFILE.name, PROFILE.username, PROFILE.phone, PROFILE.email):
        assert private is not None and private not in repr(maintenance.store.audits)


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", " "),
        ("name", "x" * 129),
        ("name", "bad\x7fvalue"),
        ("username", "bad\x00value"),
        ("phone", "１２３４５６７"),
        ("phone", "123456"),
        ("phone", "+1234567890123456"),
        ("phone", "1 202 555 0199"),
        ("email", "bad\x00@example.test"),
        ("email", "bad\x7f@example.test"),
        ("email", "person@localhost"),
        ("email", ""),
        ("email", "x" * 245 + "@example.test"),
    ],
)
def test_invalid_profile_is_bounded_and_never_reaches_repository(
    maintenance: Scenario, field: str, value: str
) -> None:
    profile_rights(maintenance)
    fields = {
        "name": PROFILE.name,
        "username": PROFILE.username,
        "phone": PROFILE.phone,
        "email": PROFILE.email,
    }
    fields[field] = value
    invalid = HumanProfile(**fields)  # type: ignore[arg-type]
    with (
        pytest.raises(MaintenanceValidationError) as failure,
        maintenance.access.authenticated("human"),
    ):
        maintenance.service.put_profile(ACTOR, 0, invalid)
    assert str(failure.value) in {"invalid metadata", "invalid contact metadata"}
    assert not maintenance.repository.calls


@pytest.mark.parametrize("value", [-1, True, 1_000_000_000])
def test_profile_revision_rejects_invalid_integer_values(value: int) -> None:
    with pytest.raises(MaintenanceValidationError):
        revision(value, initial=True)


@pytest.mark.parametrize("value", [True, -(2**31) - 1, 2**31])
def test_unit_sort_order_has_exact_integer_bounds(value: int) -> None:
    with pytest.raises(MaintenanceValidationError):
        sort_order(value)


def test_nullable_email_and_case_sensitive_alias_are_retained() -> None:
    saved = replace(PROFILE, username=" Synthetic-Alias ", email=None).validated()
    assert saved.username == "Synthetic-Alias" and saved.email is None


@pytest.mark.parametrize("kind", ["organization", "organization_unit"])
def test_metadata_put_preserves_hierarchy_and_lifecycle_and_uses_stored_receipt(
    maintenance: Scenario, kind: str
) -> None:
    maintenance.grant(kind)
    maintenance.grant(kind, "update")
    with maintenance.access.authenticated("human"):
        if kind == "organization":
            before = maintenance.service.organization(ORG_ID)
            after = maintenance.service.put_organization(ORG_ID, 1, " Renamed ", " renamed ")
            assert after.record == replace(before.record, name="Renamed", code="renamed")
        else:
            unit_before = maintenance.service.unit(UNIT_ID)
            unit_after = maintenance.service.put_unit(UNIT_ID, 1, " Renamed ", " renamed ", -7)
            assert unit_after.record == replace(
                unit_before.record, name="Renamed", code="renamed", sort_order=-7
            )
            assert unit_after.revision == 2
            return
        assert after.revision == 2


@pytest.mark.parametrize("kind", ["organization", "organization_unit"])
def test_disabled_organization_path_does_not_get_lifecycle_exception_for_metadata_put(
    maintenance: Scenario, kind: str
) -> None:
    identity = ORG_ID if kind == "organization" else UNIT_ID
    maintenance.grant(kind)
    maintenance.grant(kind, "update")
    maintenance.facts.rows[(kind, identity)] = replace(
        maintenance.facts.rows[(kind, identity)], organization_enabled=False
    )
    with pytest.raises(AccessDeniedError), maintenance.access.authenticated("human"):
        if kind == "organization":
            maintenance.service.put_organization(identity, 1, "Renamed", "renamed")
        else:
            maintenance.service.put_unit(identity, 1, "Renamed", "renamed", 0)
    assert not maintenance.repository.calls
