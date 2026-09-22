from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DataScope,
    DecisionEffect,
    HumanTaskFacts,
    MembershipFacts,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
    TaskActorRelation,
)
from agent_platform_api.authorization.service import AuthorizationService, validate_policy


def test_unknown_grant_denies_with_stable_subject_and_audit_metadata() -> None:
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(
            PrincipalFacts(subject, enabled=True),
            "read",
            ResourceFacts("platform_role", PermissionDomain.PLATFORM),
        ),
        (),
        policy_version=1,
        trace_id="request-test-001",
    )
    assert result.decision is DecisionEffect.DENY
    assert result.decision_code == "no_matching_allow"
    assert result.subject_id == subject.id
    assert result.subject_type is SubjectKind.HUMAN
    assert result.policy_version == 1
    assert result.trace_id == "request-test-001"
    assert result.timestamp.tzinfo is not None


def test_current_platform_role_with_exact_policy_allows() -> None:
    role_id = uuid4()
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(
            PrincipalFacts(Subject(uuid4(), SubjectKind.HUMAN), True, platform_roles=(role_id,)),
            "read",
            ResourceFacts("platform_role", PermissionDomain.PLATFORM),
        ),
        (
            PermissionPolicy(
                uuid4(),
                role_id,
                PermissionDomain.PLATFORM,
                "read",
                "platform_role",
                DecisionEffect.ALLOW,
            ),
        ),
        policy_version=2,
    )
    assert result.allowed
    assert result.decision_code == "allowed"


def test_explicit_deny_overrides_allow_from_another_role_without_leaking_policy() -> None:
    allow_role, deny_role = uuid4(), uuid4()
    context = AuthorizationContext(
        PrincipalFacts(
            Subject(uuid4(), SubjectKind.HUMAN), True, platform_roles=(allow_role, deny_role)
        ),
        "read",
        ResourceFacts("platform_role", PermissionDomain.PLATFORM),
    )
    allow = PermissionPolicy(
        uuid4(),
        allow_role,
        PermissionDomain.PLATFORM,
        "read",
        "platform_role",
        DecisionEffect.ALLOW,
    )
    deny = replace(allow, id=uuid4(), role_id=deny_role, effect=DecisionEffect.DENY)
    for policies in ((allow, deny), (deny, allow)):
        result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
            context,
            policies,
            policy_version=3,
        )
        assert not result.allowed
        assert result.decision_code == "explicit_deny"
        assert result.reason == "Access denied."
        assert str(deny.id) not in result.reason


@pytest.mark.parametrize(
    "problem,code",
    [
        ("disabled", "principal_disabled"),
        ("principal_unknown", "facts_unavailable"),
        ("resource_unknown", "facts_unavailable"),
        ("action", "unknown_action"),
        ("resource", "unknown_action"),
        ("business_boundary", "invalid_context"),
    ],
)
def test_pre_policy_invariants_deny_even_with_matching_allow(problem: str, code: str) -> None:
    role_id = uuid4()
    principal = PrincipalFacts(Subject(uuid4(), SubjectKind.HUMAN), True, platform_roles=(role_id,))
    resource = ResourceFacts("platform_role", PermissionDomain.PLATFORM)
    action = "read"
    if problem == "disabled":
        principal = replace(principal, enabled=False)
    elif problem == "principal_unknown":
        principal = replace(principal, facts_complete=False)
    elif problem == "resource_unknown":
        resource = replace(resource, facts_complete=False)
    elif problem == "action":
        action = "future_superuser"
    elif problem == "resource":
        resource = replace(resource, resource_type="future_resource")
    elif problem == "business_boundary":
        resource = replace(resource, business_id=uuid4())
    policy = PermissionPolicy(
        uuid4(),
        role_id,
        resource.domain,
        action,
        resource.resource_type,
        DecisionEffect.ALLOW,
        business_id=resource.business_id,
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(principal, action, resource),
        (policy,),
        policy_version=4,
    )
    assert result.decision is DecisionEffect.DENY
    assert result.decision_code == code


@pytest.mark.parametrize(
    "problem",
    [
        "action",
        "platform_business_id",
        "business_missing_version",
        "explicit_empty",
        "implicit_resource_ids",
        "environment",
    ],
)
def test_policy_administration_rejects_unknown_or_ambiguous_policy(problem: str) -> None:
    policy = PermissionPolicy(
        uuid4(), uuid4(), PermissionDomain.PLATFORM, "read", "platform_role", DecisionEffect.ALLOW
    )
    if problem == "action":
        policy = replace(policy, action="wildcard_future")
    elif problem == "platform_business_id":
        policy = replace(policy, business_id=uuid4())
    elif problem == "business_missing_version":
        policy = replace(
            policy,
            domain=PermissionDomain.BUSINESS,
            resource_type="business_resource",
            business_id=uuid4(),
        )
    elif problem == "explicit_empty":
        policy = replace(policy, scope=DataScope.EXPLICIT_RESOURCES)
    elif problem == "implicit_resource_ids":
        policy = replace(policy, resource_ids=(uuid4(),))
    elif problem == "environment":
        policy = replace(policy, environment=" ")
    with pytest.raises(ValueError):
        validate_policy(policy)


@pytest.mark.parametrize(
    "scope,target,expected",
    [
        (DataScope.ORGANIZATION, "root", True),
        (DataScope.ORGANIZATION, "sibling", True),
        (DataScope.ORGANIZATION, "other", False),
        (DataScope.ORGANIZATION_UNIT, "anchor", True),
        (DataScope.ORGANIZATION_UNIT, "child", False),
        (DataScope.ORGANIZATION_SUBTREE, "anchor", True),
        (DataScope.ORGANIZATION_SUBTREE, "child", True),
        (DataScope.ORGANIZATION_SUBTREE, "root", False),
        (DataScope.ORGANIZATION_SUBTREE, "sibling", False),
    ],
)
def test_organization_scope_has_explicit_non_interchangeable_meaning(
    scope: DataScope,
    target: str,
    expected: bool,
) -> None:
    role_id, org, root, anchor, child, sibling = (uuid4() for _ in range(6))
    nodes = {
        "root": (root,),
        "anchor": (root, anchor),
        "child": (root, anchor, child),
        "sibling": (root, sibling),
        "other": (uuid4(),),
    }
    path = nodes[target]
    business_id, version_id = uuid4(), uuid4()
    context = AuthorizationContext(
        PrincipalFacts(
            Subject(uuid4(), SubjectKind.HUMAN),
            True,
            business_roles=(role_id,),
            memberships=(MembershipFacts(org, anchor, (root, anchor)),),
        ),
        "read",
        ResourceFacts(
            "business_resource",
            PermissionDomain.BUSINESS,
            id=uuid4(),
            organization_id=org if target != "other" else uuid4(),
            unit_id=path[-1],
            ancestor_ids=path,
            organization_enabled=True,
            business_id=business_id,
            business_version_id=version_id,
        ),
    )
    policy = PermissionPolicy(
        uuid4(),
        role_id,
        PermissionDomain.BUSINESS,
        "read",
        "business_resource",
        DecisionEffect.ALLOW,
        scope=scope,
        business_id=business_id,
        business_version_id=version_id,
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        context,
        (policy,),
        policy_version=5,
    )
    assert result.allowed is expected


@pytest.mark.parametrize("scope", [DataScope.ALL, DataScope.EXPLICIT_RESOURCES])
def test_disabled_organization_path_cannot_be_bypassed_by_broad_scope(scope: DataScope) -> None:
    role_id, resource_id = uuid4(), uuid4()
    resource = ResourceFacts(
        "business_resource",
        PermissionDomain.BUSINESS,
        resource_id,
        organization_id=uuid4(),
        unit_id=uuid4(),
        organization_enabled=False,
        business_id=uuid4(),
        business_version_id=uuid4(),
    )
    principal = PrincipalFacts(Subject(uuid4(), SubjectKind.HUMAN), True, business_roles=(role_id,))
    policy = PermissionPolicy(
        uuid4(),
        role_id,
        resource.domain,
        "read",
        resource.resource_type,
        DecisionEffect.ALLOW,
        scope,
        resource_ids=(resource_id,),
        business_id=resource.business_id,
        business_version_id=resource.business_version_id,
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(principal, "read", resource),
        (policy,),
        policy_version=6,
    )
    assert result.decision_code == "organization_unavailable"
    assert not result.allowed


@pytest.mark.parametrize(
    "condition,expected",
    [
        ("second_membership", True),
        ("inactive", False),
        ("future", False),
        ("expired", False),
        ("disabled_ancestor", False),
        ("context_narrowed", False),
    ],
)
def test_scope_uses_union_of_current_memberships_not_primary_preference(
    condition: str,
    expected: bool,
) -> None:
    now = datetime.now(UTC)
    role_id, org, unit, other_org, other_unit = (uuid4() for _ in range(5))
    membership = MembershipFacts(org, unit, (unit,))
    if condition == "inactive":
        membership = replace(membership, active=False)
    elif condition == "future":
        membership = replace(membership, effective_from=now + timedelta(days=1))
    elif condition == "expired":
        membership = replace(membership, effective_to=now - timedelta(seconds=1))
    elif condition == "disabled_ancestor":
        membership = replace(membership, enabled=False)
    principal = PrincipalFacts(
        Subject(uuid4(), SubjectKind.HUMAN),
        True,
        platform_roles=(role_id,),
        memberships=(MembershipFacts(other_org, other_unit, (other_unit,)), membership),
    )
    resource = ResourceFacts(
        "organization_unit",
        PermissionDomain.PLATFORM,
        unit,
        organization_id=org,
        unit_id=unit,
        ancestor_ids=(unit,),
        organization_enabled=True,
    )
    policy = PermissionPolicy(
        uuid4(),
        role_id,
        resource.domain,
        "read",
        resource.resource_type,
        DecisionEffect.ALLOW,
        DataScope.ORGANIZATION_UNIT,
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(
            principal,
            "read",
            resource,
            organization_id=other_org if condition == "context_narrowed" else None,
        ),
        (policy,),
        policy_version=6,
    )
    assert result.allowed is expected


@pytest.mark.parametrize(
    "scope,case,expected",
    [
        (DataScope.SELF_OWNED, "same", True),
        (DataScope.SELF_OWNED, "other", False),
        (DataScope.SELF_OWNED, "same_id_other_kind", False),
        (DataScope.EXPLICIT_RESOURCES, "same", True),
        (DataScope.EXPLICIT_RESOURCES, "other", False),
    ],
)
def test_machine_and_human_ownership_are_typed_and_explicit_ids_are_exact(
    scope: DataScope,
    case: str,
    expected: bool,
) -> None:
    role_id, resource_id = uuid4(), uuid4()
    subject = Subject(uuid4(), SubjectKind.SERVICE)
    owner = (
        subject
        if case == "same"
        else Subject(subject.id if case == "same_id_other_kind" else uuid4(), SubjectKind.HUMAN)
    )
    context = AuthorizationContext(
        PrincipalFacts(subject, True, platform_roles=(role_id,)),
        "read",
        ResourceFacts("platform_role", PermissionDomain.PLATFORM, resource_id, owner=owner),
    )
    policy = PermissionPolicy(
        uuid4(),
        role_id,
        context.resource.domain,
        "read",
        "platform_role",
        DecisionEffect.ALLOW,
        scope,
        resource_ids=(
            (resource_id if case == "same" else uuid4(),)
            if scope is DataScope.EXPLICIT_RESOURCES
            else ()
        ),
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        context,
        (policy,),
        policy_version=7,
    )
    assert result.allowed is expected


def test_unknown_owner_in_potential_deny_cannot_be_ignored_for_broad_allow() -> None:
    role_id = uuid4()
    context = AuthorizationContext(
        PrincipalFacts(Subject(uuid4(), SubjectKind.HUMAN), True, platform_roles=(role_id,)),
        "read",
        ResourceFacts("platform_role", PermissionDomain.PLATFORM, uuid4()),
    )
    allow = PermissionPolicy(
        uuid4(), role_id, context.resource.domain, "read", "platform_role", DecisionEffect.ALLOW
    )
    deny = replace(allow, id=uuid4(), effect=DecisionEffect.DENY, scope=DataScope.SELF_OWNED)
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        context,
        (allow, deny),
        policy_version=7,
    )
    assert not result.allowed
    assert result.decision_code == "facts_unavailable"


@pytest.mark.parametrize(
    "case,expected,code",
    [
        ("assignee", True, "allowed"),
        ("candidate", True, "allowed"),
        ("owner", True, "allowed"),
        ("unrelated", False, "task_relationship_denied"),
        ("service", False, "human_required"),
        ("missing_constraints", False, "facts_unavailable"),
        ("self_approval", False, "self_approval_denied"),
        ("unknown_applicant", False, "facts_unavailable"),
        ("no_declared_relationship", False, "task_relationship_denied"),
    ],
)
def test_human_task_uses_explicit_relationship_and_self_approval_facts(
    case: str,
    expected: bool,
    code: str,
) -> None:
    role_id = uuid4()
    subject = Subject(uuid4(), SubjectKind.SERVICE if case == "service" else SubjectKind.HUMAN)
    other = Subject(uuid4(), SubjectKind.HUMAN)
    task = HumanTaskFacts(
        (TaskActorRelation.ASSIGNEE, TaskActorRelation.CANDIDATE_ROLE, TaskActorRelation.OWNER),
        assignee=other if case in ("unrelated", "candidate", "owner") else subject,
        candidate_role_ids=(role_id,) if case == "candidate" else (),
        applicant=subject if case == "self_approval" else other,
        forbid_self_approval=True,
    )
    if case == "unknown_applicant":
        task = replace(task, applicant=None)
    if case == "no_declared_relationship":
        task = replace(task, allowed_relations=())
    resource = ResourceFacts(
        "human_task",
        PermissionDomain.BUSINESS,
        uuid4(),
        business_id=uuid4(),
        business_version_id=uuid4(),
        owner=subject if case == "owner" else None,
        human_task=None if case == "missing_constraints" else task,
    )
    principal = PrincipalFacts(subject, True, business_roles=(role_id,))
    policy = PermissionPolicy(
        uuid4(),
        role_id,
        resource.domain,
        "approve",
        "human_task",
        DecisionEffect.ALLOW,
        business_id=resource.business_id,
        business_version_id=resource.business_version_id,
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(principal, "approve", resource),
        (policy,),
        policy_version=8,
    )
    assert result.allowed is expected
    assert result.decision_code == code


@pytest.mark.parametrize(
    "case,expected",
    [
        ("disabled_inspection", True),
        ("disabled_lifecycle", True),
        ("unknown_lifecycle", False),
        ("unknown_path", False),
        ("disabled_delete", False),
        ("disabled_without_exception", False),
    ],
)
def test_explicit_administration_can_inspect_known_disabled_target_but_not_unknown_state(
    case: str,
    expected: bool,
) -> None:
    role_id, org, unit = uuid4(), uuid4(), uuid4()
    action = (
        "update"
        if case == "disabled_lifecycle"
        else ("delete" if case == "disabled_delete" else "read")
    )
    resource = ResourceFacts(
        "organization_unit",
        PermissionDomain.PLATFORM,
        unit,
        organization_id=org,
        unit_id=unit,
        ancestor_ids=() if case == "unknown_path" else (unit,),
        organization_enabled=None if case == "unknown_lifecycle" else False,
        administrative_lifecycle=case != "disabled_without_exception",
    )
    policy = PermissionPolicy(
        uuid4(), role_id, resource.domain, action, resource.resource_type, DecisionEffect.ALLOW
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(
            PrincipalFacts(Subject(uuid4(), SubjectKind.HUMAN), True, platform_roles=(role_id,)),
            action,
            resource,
        ),
        (policy,),
        policy_version=9,
    )
    assert result.allowed is expected


@pytest.mark.parametrize(
    "change",
    [
        "other_business",
        "other_version",
        "other_environment",
        "revoked",
        "disabled_policy",
        "wrong_role_domain",
    ],
)
def test_warm_service_uses_exact_current_policy_boundaries_and_assignments(change: str) -> None:
    role_id = uuid4()
    principal = PrincipalFacts(Subject(uuid4(), SubjectKind.HUMAN), True, business_roles=(role_id,))
    resource = ResourceFacts(
        "business_resource",
        PermissionDomain.BUSINESS,
        uuid4(),
        business_id=uuid4(),
        business_version_id=uuid4(),
    )
    policy = PermissionPolicy(
        uuid4(),
        role_id,
        resource.domain,
        "read",
        resource.resource_type,
        DecisionEffect.ALLOW,
        business_id=resource.business_id,
        business_version_id=resource.business_version_id,
    )
    service = AuthorizationService(CasbinAuthorizationEngine())
    assert service.authorize(
        AuthorizationContext(principal, "read", resource), (policy,), policy_version=9
    ).allowed
    if change == "other_business":
        resource = replace(resource, business_id=uuid4())
    elif change == "other_version":
        resource = replace(resource, business_version_id=uuid4())
    elif change == "other_environment":
        resource = replace(resource, environment="PROD")
    elif change == "revoked":
        principal = replace(principal, business_roles=())
    elif change == "disabled_policy":
        policy = replace(policy, enabled=False)
    elif change == "wrong_role_domain":
        principal = replace(principal, business_roles=(), platform_roles=(role_id,))
    result = service.authorize(
        AuthorizationContext(principal, "read", resource), (policy,), policy_version=10
    )
    assert not result.allowed
    assert result.policy_version == 10


@pytest.mark.parametrize(
    "scope", [DataScope.ORGANIZATION, DataScope.ORGANIZATION_UNIT, DataScope.ORGANIZATION_SUBTREE]
)
def test_service_cannot_inherit_human_membership_scope_even_with_matching_supplied_membership(
    scope: DataScope,
) -> None:
    role_id, org, unit = uuid4(), uuid4(), uuid4()
    principal = PrincipalFacts(
        Subject(uuid4(), SubjectKind.SERVICE),
        True,
        platform_roles=(role_id,),
        memberships=(MembershipFacts(org, unit, (unit,)),),
    )
    resource = ResourceFacts(
        "organization_unit",
        PermissionDomain.PLATFORM,
        unit,
        organization_id=org,
        unit_id=unit,
        ancestor_ids=(unit,),
        organization_enabled=True,
    )
    policy = PermissionPolicy(
        uuid4(),
        role_id,
        resource.domain,
        "read",
        resource.resource_type,
        DecisionEffect.ALLOW,
        scope,
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(principal, "read", resource),
        (policy,),
        policy_version=11,
    )
    assert not result.allowed


def test_business_role_does_not_grant_platform_action_even_when_role_uuid_matches() -> None:
    role_id = uuid4()
    principal = PrincipalFacts(Subject(uuid4(), SubjectKind.HUMAN), True, business_roles=(role_id,))
    policy = PermissionPolicy(
        uuid4(), role_id, PermissionDomain.PLATFORM, "read", "platform_role", DecisionEffect.ALLOW
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(
            principal, "read", ResourceFacts("platform_role", PermissionDomain.PLATFORM)
        ),
        (policy,),
        policy_version=11,
    )
    assert not result.allowed


def test_scope_specific_deny_subtracts_from_allow_union_only_when_resource_matches() -> None:
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    role_id, unit, org, second_unit = uuid4(), uuid4(), uuid4(), uuid4()
    principal = PrincipalFacts(
        subject,
        True,
        platform_roles=(role_id,),
        memberships=(
            MembershipFacts(org, unit, (unit,)),
            MembershipFacts(org, second_unit, (second_unit,)),
        ),
    )
    allow = PermissionPolicy(
        uuid4(),
        role_id,
        PermissionDomain.PLATFORM,
        "read",
        "organization_unit",
        DecisionEffect.ALLOW,
        DataScope.ORGANIZATION,
    )
    deny = replace(
        allow,
        id=uuid4(),
        effect=DecisionEffect.DENY,
        scope=DataScope.EXPLICIT_RESOURCES,
        resource_ids=(unit,),
    )
    service = AuthorizationService(CasbinAuthorizationEngine())
    for resource_unit, allowed in ((unit, False), (second_unit, True)):
        resource = ResourceFacts(
            "organization_unit",
            PermissionDomain.PLATFORM,
            resource_unit,
            organization_id=org,
            unit_id=resource_unit,
            ancestor_ids=(resource_unit,),
            organization_enabled=True,
        )
        result = service.authorize(
            AuthorizationContext(principal, "read", resource), (allow, deny), policy_version=12
        )
        assert result.allowed is allowed


@pytest.mark.parametrize("action", ["read", "claim", "complete", "approve", "reject", "return"])
def test_service_never_becomes_human_task_actor_for_any_cataloged_action(action: str) -> None:
    role_id = uuid4()
    subject = Subject(uuid4(), SubjectKind.SERVICE)
    resource = ResourceFacts(
        "human_task",
        PermissionDomain.BUSINESS,
        uuid4(),
        owner=subject,
        business_id=uuid4(),
        business_version_id=uuid4(),
        human_task=HumanTaskFacts(
            (TaskActorRelation.ASSIGNEE,), assignee=subject, forbid_self_approval=False
        ),
    )
    policy = PermissionPolicy(
        uuid4(),
        role_id,
        resource.domain,
        action,
        "human_task",
        DecisionEffect.ALLOW,
        business_id=resource.business_id,
        business_version_id=resource.business_version_id,
    )
    result = AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(
            PrincipalFacts(subject, True, business_roles=(role_id,)), action, resource
        ),
        (policy,),
        policy_version=12,
    )
    assert not result.allowed
    assert result.decision_code == "human_required"


def test_one_decision_uses_one_effective_time_for_every_policy_and_audit_record() -> None:
    expires = datetime(2024, 1, 1, tzinfo=UTC)
    before, after = expires - timedelta(microseconds=1), expires + timedelta(microseconds=1)
    readings = iter((before, after, after, after))
    role_id, org, unit = uuid4(), uuid4(), uuid4()
    context = AuthorizationContext(
        PrincipalFacts(
            Subject(uuid4(), SubjectKind.HUMAN),
            True,
            platform_roles=(role_id,),
            memberships=(MembershipFacts(org, unit, (unit,), effective_to=expires),),
        ),
        "read",
        ResourceFacts(
            "organization_unit",
            PermissionDomain.PLATFORM,
            unit,
            organization_id=org,
            unit_id=unit,
            ancestor_ids=(unit,),
            organization_enabled=True,
        ),
    )
    allow = PermissionPolicy(
        uuid4(),
        role_id,
        PermissionDomain.PLATFORM,
        "read",
        "organization_unit",
        DecisionEffect.ALLOW,
    )
    deny = replace(allow, id=uuid4(), effect=DecisionEffect.DENY, scope=DataScope.ORGANIZATION)
    service = AuthorizationService(CasbinAuthorizationEngine(), clock=lambda: next(readings))
    first = service.authorize(context, (allow, deny), policy_version=13)
    second = service.authorize(context, (allow, deny), policy_version=13)
    assert not first.allowed and first.decision_code == "explicit_deny"
    assert first.timestamp == before
    assert second.allowed
    assert second.timestamp == after
