from dataclasses import replace
from uuid import uuid4

import pytest

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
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
from agent_platform_api.authorization.service import AuthorizationService, validate_policy


@pytest.mark.parametrize(
    "resource,action",
    [
        (resource, action)
        for resource, actions in (
            ("business_publication", ("read", "test", "publish", "disable")),
            ("agent_definition", ("read", "create", "update", "freeze")),
            ("agent_test_runtime", ("read", "test", "deploy", "disable")),
            ("business_capability", ("query", "action")),
        )
        for action in actions
    ],
)
def test_s5_action_requires_its_independent_exact_grant(resource: str, action: str) -> None:
    role, target, business, version = uuid4(), uuid4(), uuid4(), uuid4()
    domain = (
        PermissionDomain.BUSINESS
        if resource == "business_capability"
        else PermissionDomain.PLATFORM
    )
    principal = PrincipalFacts(
        Subject(uuid4(), SubjectKind.HUMAN), True, platform_roles=(role,), business_roles=(role,)
    )
    facts = ResourceFacts(
        resource,
        domain,
        target,
        environment="TEST",
        business_id=business if domain is PermissionDomain.BUSINESS else None,
        business_version_id=version if domain is PermissionDomain.BUSINESS else None,
    )
    grant = PermissionPolicy(
        uuid4(),
        role,
        domain,
        action,
        resource,
        DecisionEffect.ALLOW,
        DataScope.EXPLICIT_RESOURCES,
        "TEST",
        (target,),
        facts.business_id,
        facts.business_version_id,
    )
    validate_policy(grant)
    service = AuthorizationService(CasbinAuthorizationEngine())
    context = AuthorizationContext(principal, action, facts)
    assert service.authorize(context, (grant,), policy_version=1).allowed
    for policies in (
        (),
        (replace(grant, resource_ids=(uuid4(),)),),
        (grant, replace(grant, id=uuid4(), effect=DecisionEffect.DENY)),
    ):
        assert not service.authorize(context, policies, policy_version=2).allowed
    assert not service.authorize(
        replace(context, principal=replace(principal, enabled=False)), (grant,), policy_version=2
    ).allowed
    assert not service.authorize(
        replace(context, resource=replace(facts, environment="PROD")), (grant,), policy_version=2
    ).allowed
    other_domain = (
        replace(principal, platform_roles=())
        if domain is PermissionDomain.PLATFORM
        else replace(principal, business_roles=())
    )
    assert not service.authorize(
        replace(context, principal=other_domain), (grant,), policy_version=2
    ).allowed
    if domain is PermissionDomain.BUSINESS:
        old_execute = replace(grant, resource_type="business_resource", action="execute")
        assert not service.authorize(context, (old_execute,), policy_version=2).allowed
        assert not service.authorize(
            replace(context, resource=replace(facts, business_version_id=uuid4())),
            (grant,),
            policy_version=2,
        ).allowed
