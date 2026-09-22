from dataclasses import replace
from uuid import uuid4

import pytest

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DecisionEffect,
    HumanTaskFacts,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
    TaskActorRelation,
)
from agent_platform_api.authorization.service import AuthorizationService, validate_policy


@pytest.mark.parametrize(
    "action", ["submit", "release", "transfer", "delegate", "add_participant", "withdraw", "cancel"]
)
def test_runtime_action_needs_its_own_explicit_business_grant(action: str) -> None:
    actor, role, business, version = Subject(uuid4(), SubjectKind.HUMAN), uuid4(), uuid4(), uuid4()
    context = AuthorizationContext(
        PrincipalFacts(actor, True, business_roles=(role,)),
        action,
        ResourceFacts(
            "human_task",
            PermissionDomain.BUSINESS,
            uuid4(),
            business_id=business,
            business_version_id=version,
            human_task=HumanTaskFacts((TaskActorRelation.ASSIGNEE,), assignee=actor),
        ),
    )
    policy = PermissionPolicy(
        uuid4(),
        role,
        PermissionDomain.BUSINESS,
        action,
        "human_task",
        DecisionEffect.ALLOW,
        business_id=business,
        business_version_id=version,
    )
    validate_policy(policy)
    service = AuthorizationService(CasbinAuthorizationEngine())
    assert service.authorize(context, (policy,), policy_version=1).allowed
    assert not service.authorize(context, (), policy_version=1).allowed
    assert not service.authorize(
        context, (replace(policy, action="complete"),), policy_version=1
    ).allowed
    assert not service.authorize(
        replace(context, principal=replace(context.principal, enabled=False)),
        (policy,),
        policy_version=1,
    ).allowed
    assert not service.authorize(
        replace(context, principal=replace(context.principal, business_roles=())),
        (policy,),
        policy_version=1,
    ).allowed
    assert not service.authorize(
        replace(
            context,
            principal=replace(context.principal, subject=Subject(actor.id, SubjectKind.SERVICE)),
        ),
        (policy,),
        policy_version=1,
    ).allowed
    assert not service.authorize(
        replace(
            context, principal=replace(context.principal, business_roles=(), platform_roles=(role,))
        ),
        (policy,),
        policy_version=1,
    ).allowed
