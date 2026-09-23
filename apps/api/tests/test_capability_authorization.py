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


@pytest.mark.parametrize("action", ["query", "action", "subscribe"])
def test_machine_capability_requires_independent_exact_resource_business_grant(action: str) -> None:
    role, resource, business, version = uuid4(), uuid4(), uuid4(), uuid4()
    context = AuthorizationContext(
        PrincipalFacts(Subject(uuid4(), SubjectKind.SERVICE), True, business_roles=(role,)),
        action,
        ResourceFacts(
            "enterprise_capability",
            PermissionDomain.BUSINESS,
            resource,
            environment="TEST",
            business_id=business,
            business_version_id=version,
        ),
    )
    grant = PermissionPolicy(
        uuid4(),
        role,
        PermissionDomain.BUSINESS,
        action,
        "enterprise_capability",
        DecisionEffect.ALLOW,
        DataScope.EXPLICIT_RESOURCES,
        "TEST",
        (resource,),
        business,
        version,
    )
    validate_policy(grant)
    service = AuthorizationService(CasbinAuthorizationEngine())
    assert service.authorize(context, (grant,), policy_version=1).allowed
    for policies in (
        (),
        (replace(grant, action="execute", resource_type="business_resource"),),
        (replace(grant, resource_ids=(uuid4(),)),),
        (grant, replace(grant, id=uuid4(), effect=DecisionEffect.DENY)),
    ):
        assert not service.authorize(context, policies, policy_version=2).allowed
    assert not service.authorize(
        replace(context, principal=replace(context.principal, enabled=False)),
        (grant,),
        policy_version=2,
    ).allowed
    assert not service.authorize(
        replace(context, resource=replace(context.resource, environment="PROD")),
        (grant,),
        policy_version=2,
    ).allowed
