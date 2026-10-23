from dataclasses import replace
from uuid import uuid4

import pytest

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.catalog import ACTION_CATALOG
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.menus import MODEL_OPERATIONS
from agent_platform_api.authorization.service import AuthorizationService, validate_policy


def fixture(kind="menu_models"):
    role = uuid4()
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    principal = PrincipalFacts(subject, True, platform_roles=(role,))
    policy = PermissionPolicy(
        uuid4(),
        role,
        PermissionDomain.PLATFORM,
        "access",
        kind,
        DecisionEffect.ALLOW,
        environment="TEST",
    )
    return principal, policy


def decide(principal, policies, resource, action):
    return AuthorizationService(CasbinAuthorizationEngine()).authorize(
        AuthorizationContext(principal, action, resource), tuple(policies), policy_version=1
    )


@pytest.mark.parametrize(
    "kind,action",
    [(kind, action) for kind, actions in MODEL_OPERATIONS.items() for action in actions],
)
def test_one_model_menu_covers_new_and_existing_targets(kind, action):
    principal, menu = fixture()
    for target in (None, uuid4(), uuid4()):
        resource = ResourceFacts(kind, PermissionDomain.PLATFORM, target, "TEST")
        assert not decide(principal, (), resource, action).allowed
        assert decide(principal, (menu,), resource, action).allowed
    assert not decide(principal, (menu,), replace(resource, environment="PROD"), action).allowed


def test_menu_does_not_grant_other_menu_or_business_execution():
    principal, menu = fixture()
    assert not decide(
        principal,
        (menu,),
        ResourceFacts("model_policy", PermissionDomain.PLATFORM, uuid4(), "TEST"),
        "update",
    ).allowed
    assert not decide(
        principal,
        (menu,),
        ResourceFacts("platform_role", PermissionDomain.PLATFORM, environment="TEST"),
        "create",
    ).allowed


@pytest.mark.parametrize("kind", ["menu_models", "installation_admin"])
def test_deny_owner_disabled_unknown_and_service_survive_capability(kind):
    principal, menu = fixture(kind)
    resource = ResourceFacts(
        "model_credential", PermissionDomain.PLATFORM, uuid4(), "TEST", owner=principal.subject
    )
    assert decide(principal, (menu,), resource, "use").allowed
    assert not decide(
        principal, (menu,), replace(resource, owner=Subject(uuid4(), SubjectKind.HUMAN)), "use"
    ).allowed
    assert not decide(replace(principal, enabled=False), (menu,), resource, "use").allowed
    assert not decide(principal, (menu,), replace(resource, facts_complete=False), "use").allowed
    assert not decide(principal, (menu,), resource, "invented_action").allowed
    assert not decide(
        replace(principal, subject=Subject(principal.subject.id, SubjectKind.SERVICE)),
        (menu,),
        replace(resource, owner=None),
        "use",
    ).allowed
    deny = replace(
        menu,
        id=uuid4(),
        resource_type="model_credential",
        action="use",
        effect=DecisionEffect.DENY,
        scope=DataScope.EXPLICIT_RESOURCES,
        resource_ids=(resource.id,),
    )
    assert decide(principal, (menu, deny), resource, "use").decision_code == "explicit_deny"
    denied_menu = replace(menu, id=uuid4(), resource_type="menu_models", effect=DecisionEffect.DENY)
    assert decide(principal, (menu, denied_menu), resource, "use").decision_code == "explicit_deny"


def test_admin_known_business_function_still_needs_exact_business_facts():
    principal, admin = fixture("installation_admin")
    resource = ResourceFacts(
        "business_resource",
        PermissionDomain.BUSINESS,
        uuid4(),
        "TEST",
        business_id=uuid4(),
        business_version_id=uuid4(),
    )
    assert decide(principal, (admin,), resource, "execute").allowed
    assert not decide(
        principal, (admin,), replace(resource, business_version_id=None), "execute"
    ).allowed
    assert not decide(
        principal, (admin,), replace(resource, facts_complete=False), "execute"
    ).allowed


def test_admin_all_known_platform_functions_preserve_finite_catalog():
    principal, admin = fixture("installation_admin")
    for action in ACTION_CATALOG:
        if action.domain is PermissionDomain.PLATFORM:
            decision = decide(
                principal,
                (admin,),
                ResourceFacts(action.resource_type, action.domain, environment="TEST"),
                action.action,
            )
            if action.resource_type == "business_policy_management":
                assert not decision.allowed
            else:
                assert decision.allowed


def test_shared_role_and_legacy_rules_are_not_rewritten():
    principal, menu = fixture()
    ordinary = replace(menu, resource_type="model_registry", action="read")
    snapshot = (ordinary,)
    resource = ResourceFacts("model_registry", PermissionDomain.PLATFORM, uuid4(), "TEST")
    assert decide(principal, snapshot, resource, "read").allowed
    assert not decide(principal, snapshot, resource, "enable").allowed
    assert snapshot == (ordinary,)


def test_menu_union_and_current_membership_revocation_preserve_deny_precedence():
    principal, menu = fixture()
    other_role = uuid4()
    resource = ResourceFacts("model_registry", PermissionDomain.PLATFORM, uuid4(), "TEST")
    combined = replace(principal, platform_roles=(other_role, menu.role_id))
    assert decide(combined, (menu,), resource, "read").allowed
    assert not decide(
        replace(combined, platform_roles=(other_role,)), (menu,), resource, "read"
    ).allowed
    deny = replace(menu, id=uuid4(), role_id=other_role, effect=DecisionEffect.DENY)
    assert decide(combined, (menu, deny), resource, "read").decision_code == "explicit_deny"


@pytest.mark.parametrize(
    "scope", [DataScope.SELF_OWNED, DataScope.EXPLICIT_RESOURCES, DataScope.ORGANIZATION]
)
def test_menu_policy_cannot_smuggle_unknown_scope(scope):
    _, menu = fixture()
    with pytest.raises(ValueError):
        validate_policy(
            replace(
                menu,
                scope=scope,
                resource_ids=(uuid4(),) if scope is DataScope.EXPLICIT_RESOURCES else (),
            )
        )
