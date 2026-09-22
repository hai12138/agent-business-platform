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


@pytest.mark.parametrize("relation", ["candidate_user", "participant", "delegate", "applicant"])
def test_runtime_relationship_is_explicit_and_never_a_permission_grant(relation: str) -> None:
    actor, role = Subject(uuid4(), SubjectKind.HUMAN), uuid4()
    task = HumanTaskFacts(
        (TaskActorRelation(relation),),
        candidate_user_ids=(actor.id,),
        participant_ids=(actor.id,),
        delegate=actor,
        applicant=actor,
        forbid_self_approval=True,
    )
    context = AuthorizationContext(
        PrincipalFacts(actor, True, business_roles=(role,)),
        "complete",
        ResourceFacts(
            "human_task",
            PermissionDomain.BUSINESS,
            uuid4(),
            business_id=uuid4(),
            business_version_id=uuid4(),
            human_task=task,
        ),
    )
    grant = PermissionPolicy(
        uuid4(),
        role,
        PermissionDomain.BUSINESS,
        "complete",
        "human_task",
        DecisionEffect.ALLOW,
        business_id=context.resource.business_id,
        business_version_id=context.resource.business_version_id,
    )
    service = AuthorizationService(CasbinAuthorizationEngine())
    assert service.authorize(context, (grant,), policy_version=1).allowed
    assert not service.authorize(context, (), policy_version=1).allowed
    for changed in (
        replace(context.principal, enabled=False),
        replace(context.principal, business_roles=()),
        replace(context.principal, subject=Subject(actor.id, SubjectKind.SERVICE)),
        replace(context.principal, subject=Subject(uuid4(), SubjectKind.HUMAN)),
    ):
        assert not service.authorize(
            replace(context, principal=changed), (grant,), policy_version=1
        ).allowed
    unavailable = replace(context.resource, human_task=replace(task, allowed_relations=()))
    assert not service.authorize(
        replace(context, resource=unavailable), (grant,), policy_version=1
    ).allowed
    approval = replace(context, action="approve")
    assert not service.authorize(
        approval, (replace(grant, action="approve"),), policy_version=1
    ).allowed


def test_test_deployment_requires_independent_explicit_platform_grant() -> None:
    role = uuid4()
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    context = AuthorizationContext(
        PrincipalFacts(actor, True, platform_roles=(role,)),
        "deploy",
        ResourceFacts(
            "workflow_deployment", PermissionDomain.PLATFORM, uuid4(), environment="TEST"
        ),
    )
    grant = PermissionPolicy(
        uuid4(),
        role,
        PermissionDomain.PLATFORM,
        "deploy",
        "workflow_deployment",
        DecisionEffect.ALLOW,
        environment="TEST",
    )
    validate_policy(grant)
    service = AuthorizationService(CasbinAuthorizationEngine())
    assert service.authorize(context, (grant,), policy_version=1).allowed
    assert not service.authorize(context, (), policy_version=1).allowed
    assert not service.authorize(
        context,
        (replace(grant, action="freeze", resource_type="business_definition"),),
        policy_version=1,
    ).allowed
    assert not service.authorize(
        replace(context, resource=replace(context.resource, environment="PROD")),
        (grant,),
        policy_version=1,
    ).allowed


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
