"""Pure authority checks against the installed profile catalog and fact mapping.

Use the real Casbin adapter. The directory tests replace only the PostgreSQL connection
with bounded synthetic rows; they do not claim PostgreSQL, route, transaction, profile
validation or last-administrator integration coverage. No catalog/fact shim is installed.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.catalog import ACTION_CATALOG, ADMIN_ACTIONS
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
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
from agent_platform_api.authorization.service import AuthorizationService, validate_policy
from agent_platform_api.persistence import access_facts

ROLE = UUID("10000000-0000-4000-8000-000000000001")
HUMAN = Subject(UUID("20000000-0000-4000-8000-000000000001"), SubjectKind.HUMAN)
OTHER = Subject(UUID("20000000-0000-4000-8000-000000000002"), SubjectKind.HUMAN)
NOW = datetime(2026, 10, 10, tzinfo=UTC)


def _principal(subject: Subject = HUMAN) -> PrincipalFacts:
    return PrincipalFacts(subject, enabled=True, platform_roles=(ROLE,))


def _resource(subject: Subject = HUMAN) -> ResourceFacts:
    return ResourceFacts(
        "platform_user_profile", PermissionDomain.PLATFORM, subject.id, "TEST", owner=subject
    )


def _policy(
    action: str = "read",
    scope: DataScope = DataScope.SELF_OWNED,
    effect: DecisionEffect = DecisionEffect.ALLOW,
    resource_ids: tuple[UUID, ...] = (),
) -> PermissionPolicy:
    return PermissionPolicy(
        uuid4(),
        ROLE,
        PermissionDomain.PLATFORM,
        action,
        "platform_user_profile",
        effect,
        scope=scope,
        environment="TEST",
        resource_ids=resource_ids,
    )


def _decide(
    *policies: PermissionPolicy,
    principal: PrincipalFacts | None = None,
    resource: ResourceFacts | None = None,
    action: str = "read",
) -> AuthorizationDecision:
    return AuthorizationService(CasbinAuthorizationEngine(), clock=lambda: NOW).authorize(
        AuthorizationContext(principal or _principal(), action, resource or _resource()),
        policies,
        policy_version=7,
        trace_id="synthetic-profile-authority",
    )


def test_profile_catalog_is_exactly_independent_from_admin_and_fixed_test_plan() -> None:
    import json

    profile = tuple(row for row in ACTION_CATALOG if row.resource_type == "platform_user_profile")
    assert len(profile) == 2
    assert {(row.domain, row.action) for row in profile} == {
        (PermissionDomain.PLATFORM, "read"),
        (PermissionDomain.PLATFORM, "update"),
    }
    assert len(ADMIN_ACTIONS) == 46
    assert all(row.resource_type != "platform_user_profile" for row in ADMIN_ACTIONS)
    plan = json.loads(
        (Path(__file__).parents[2] / "web/src/data/local-test-admin-plan.json").read_text()
    )
    assert len(plan) == 30 and sum(len(group["actions"]) for group in plan) == 111
    assert all(group["resource_type"] != "platform_user_profile" for group in plan)


@pytest.mark.parametrize("action", ["read", "update"])
def test_old_basic_user_policies_do_not_grant_any_profile_action(action: str) -> None:
    basic = tuple(
        replace(_policy(a, DataScope.ALL), resource_type="platform_user")
        for a in ("read", "create", "update")
    )
    assert not _decide(*basic, action=action).allowed
    assert _decide(*basic, action=action).decision_code == "no_matching_allow"


@pytest.mark.parametrize("action", ["read", "update"])
def test_self_requires_exact_persisted_human_owner_and_subject_kind(action: str) -> None:
    policy = _policy(action)
    validate_policy(policy)
    result = _decide(policy, action=action)
    assert result.allowed
    assert (result.subject_id, result.subject_type, result.resource_id) == (
        HUMAN.id,
        SubjectKind.HUMAN,
        HUMAN.id,
    )
    assert not _decide(policy, principal=_principal(OTHER), action=action).allowed
    same_uuid_service = Subject(HUMAN.id, SubjectKind.SERVICE)
    assert not _decide(policy, principal=_principal(same_uuid_service), action=action).allowed
    assert (
        _decide(policy, resource=replace(_resource(), owner=None), action=action).decision_code
        == "facts_unavailable"
    )


@pytest.mark.parametrize("action", ["read", "update"])
def test_explicit_profile_ids_are_exact_human_ids_and_do_not_imply_the_other_action(
    action: str,
) -> None:
    policy = _policy(action, DataScope.EXPLICIT_RESOURCES, resource_ids=(HUMAN.id,))
    validate_policy(policy)
    assert _decide(policy, principal=_principal(OTHER), action=action).allowed
    assert not _decide(policy, resource=_resource(OTHER), action=action).allowed
    assert not _decide(policy, resource=replace(_resource(), id=uuid4()), action=action).allowed
    other_action = "update" if action == "read" else "read"
    assert not _decide(policy, action=other_action).allowed


@pytest.mark.parametrize("environment", ["PROD", "default", "test"])
def test_profile_grant_cannot_cross_exact_server_environment(environment: str) -> None:
    assert _decide(_policy()).allowed
    assert not _decide(_policy(), resource=replace(_resource(), environment=environment)).allowed


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("allow_scope", [DataScope.ALL, DataScope.SELF_OWNED])
def test_matching_explicit_deny_wins_independently_of_policy_order(
    reverse: bool, allow_scope: DataScope
) -> None:
    allow = _policy(scope=allow_scope)
    deny = _policy(
        scope=DataScope.EXPLICIT_RESOURCES,
        effect=DecisionEffect.DENY,
        resource_ids=(HUMAN.id,),
    )
    policies = (deny, allow) if reverse else (allow, deny)
    result = _decide(*policies)
    assert not result.allowed and result.decision_code == "explicit_deny"


@pytest.mark.parametrize(
    "scope",
    [DataScope.ORGANIZATION, DataScope.ORGANIZATION_UNIT, DataScope.ORGANIZATION_SUBTREE],
)
@pytest.mark.parametrize("effect", [DecisionEffect.ALLOW, DecisionEffect.DENY])
def test_profile_does_not_invent_organization_facts_even_with_a_current_membership(
    scope: DataScope, effect: DecisionEffect
) -> None:
    organization, unit = uuid4(), uuid4()
    member = MembershipFacts(organization, unit, (unit,))
    principal = replace(_principal(), memberships=(member,))
    assert _decide(_policy(scope=DataScope.ALL), principal=principal).allowed
    result = _decide(
        _policy(scope=DataScope.ALL), _policy(scope=scope, effect=effect), principal=principal
    )
    assert not result.allowed and result.decision_code == "facts_unavailable"


def test_current_disabled_actor_revoked_role_and_missing_target_remain_denied() -> None:
    service = AuthorizationService(CasbinAuthorizationEngine(), clock=lambda: NOW)
    policy = _policy(scope=DataScope.ALL)
    context = AuthorizationContext(_principal(), "read", _resource())
    assert service.authorize(context, (policy,), policy_version=7).allowed
    for changed in (
        replace(context, principal=replace(context.principal, enabled=False)),
        replace(context, principal=replace(context.principal, platform_roles=())),
        replace(context, resource=replace(context.resource, facts_complete=False)),
    ):
        result = service.authorize(changed, (policy,), policy_version=8)
        assert not result.allowed and result.policy_version == 8
    business_only = replace(_principal(), platform_roles=(), business_roles=(ROLE,))
    assert not _decide(policy, principal=business_only).allowed


class _HumanRows:
    """A connection boundary double; the production directory mapping is not replaced."""

    def __init__(self, status: str) -> None:
        self.status = status
        self.calls: list[tuple[str, tuple[UUID, ...]]] = []

    def execute(self, statement: str, parameters: tuple[UUID, ...]) -> "_HumanRows":
        normalized = " ".join(statement.split())
        assert "FROM platform_identity.platform_users WHERE id = %s" in normalized
        assert "id AS platform_user_id" in normalized
        assert str(parameters[0]) not in statement
        assert not any(name in normalized for name in ("phone", "email", "username", "JOIN"))
        self.calls.append((statement, parameters))
        return self

    def fetchone(self) -> dict[str, Any] | None:
        # OTHER can exist as a Service, but it is deliberately absent from Human rows.
        if self.calls[-1][1] != (HUMAN.id,):
            return None
        return {"id": HUMAN.id, "platform_user_id": HUMAN.id, "status": self.status}


def _directory(
    monkeypatch: pytest.MonkeyPatch, rows: _HumanRows
) -> access_facts.PostgresPrincipalDirectory:
    @contextmanager
    def connection(_dsn: str, **_kwargs: object) -> Iterator[_HumanRows]:
        yield rows

    monkeypatch.setattr(access_facts, "platform_connection", connection)
    return access_facts.PostgresPrincipalDirectory("synthetic-not-connected")


@pytest.mark.parametrize("status", ["enabled", "disabled"])
def test_actual_directory_uses_stable_human_parent_without_reading_profile_or_memberships(
    monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    rows = _HumanRows(status)
    facts = _directory(monkeypatch, rows).resource("platform_user_profile", HUMAN.id, "TEST")
    assert facts == _resource()
    assert facts.organization_id is None and facts.unit_id is None and facts.ancestor_ids == ()
    assert rows.calls[0][1] == (HUMAN.id,) and len(rows.calls) == 1
    # Disabled targets remain inspectable. The command service separately blocks writes.
    assert _decide(_policy(), resource=facts).allowed


def test_actual_directory_missing_human_or_service_id_cannot_gain_profile_authority(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = _HumanRows("enabled")
    facts = _directory(monkeypatch, rows).resource("platform_user_profile", OTHER.id, "PROD")
    assert not facts.facts_complete and facts.owner is None
    assert facts.id == OTHER.id and facts.environment == "PROD"
    result = _decide(replace(_policy(scope=DataScope.ALL), environment="PROD"), resource=facts)
    assert not result.allowed and result.decision_code == "facts_unavailable"


def test_actual_directory_has_no_profile_collection_authority(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = _HumanRows("enabled")
    facts = _directory(monkeypatch, rows).resource("platform_user_profile", None, "TEST")
    assert not facts.facts_complete and facts.id is None and facts.owner is None
    assert not rows.calls
    result = _decide(_policy(scope=DataScope.ALL), resource=facts)
    assert not result.allowed and result.decision_code == "facts_unavailable"
