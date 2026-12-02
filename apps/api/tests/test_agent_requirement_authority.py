from dataclasses import replace
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.agent.authorization import BusinessCapabilityAuthorization
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import CapabilityDeclarationV4
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_requirement_intersects_live_grant_and_revocation(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    identities.register_identity_provider(
        name="Authority fixture", issuer="https://s5.example.test"
    )
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://s5.example.test", subject="owner"
    )
    store = PostgresAccessRepository(database)
    store.bootstrap(user.id, trusted_issuer="https://s5.example.test")
    roles = BusinessRoleService(PostgresBusinessRoleRepository(database))
    role = roles.create_role(code="reader", name="Reader")
    assignment = roles.assign_user(role.id, user.id)
    cap = CapabilityDeclarationV4.model_validate(
        {
            "id": str(uuid4()),
            "version": "1",
            "name": "Read",
            "kind": "Query",
            "semantics": "Read",
            "side_effects": "None",
            "intent": "sync",
            "authorization_requirement": {
                "resource_type": "business_capability",
                "action": "query",
                "scope": "all",
                "any_of_roles": [
                    {"resource_id": str(role.id), "version": role.updated_at.isoformat()}
                ],
            },
        }
    )
    facts = ResourceFacts(
        "business_capability",
        PermissionDomain.BUSINESS,
        cap.id,
        environment="TEST",
        business_id=uuid4(),
        business_version_id=uuid4(),
    )
    authority = BusinessCapabilityAuthorization(
        store,
        PostgresPrincipalDirectory(database),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    subject = Subject(user.id, SubjectKind.HUMAN)
    with pytest.raises(AccessDeniedError):
        authority.require(subject, cap, facts, uuid4())
    assert store.list_audits()[-1].decision is DecisionEffect.DENY
    grant = PermissionPolicy(
        uuid4(),
        role.id,
        PermissionDomain.BUSINESS,
        "query",
        "business_capability",
        DecisionEffect.ALLOW,
        environment="TEST",
        business_id=facts.business_id,
        business_version_id=facts.business_version_id,
    )
    store.replace_role_policies(
        PermissionDomain.BUSINESS,
        role.id,
        (grant,),
        expected_version=store.policy_snapshot().version,
        actor_id=user.id,
    )
    assert authority.require(subject, cap, facts, uuid4()).allowed
    for scope, ids in (
        ("self_owned", []),
        ("organization", []),
        ("organization_unit", []),
        ("organization_subtree", []),
        ("explicit_resources", [str(uuid4())]),
    ):
        narrowed = CapabilityDeclarationV4.model_validate(
            {
                **cap.model_dump(),
                "authorization_requirement": {
                    **cap.authorization_requirement.model_dump(),
                    "scope": scope,
                    "resource_ids": ids,
                },
            }
        )
        with pytest.raises(AccessDeniedError):
            authority.require(subject, narrowed, facts, uuid4())
        assert store.list_audits()[-1].decision_code == "capability_requirement_denied"
    own = CapabilityDeclarationV4.model_validate(
        {
            **cap.model_dump(),
            "authorization_requirement": {
                **cap.authorization_requirement.model_dump(),
                "scope": "self_owned",
            },
        }
    )
    assert authority.require(subject, own, replace(facts, owner=subject), uuid4()).allowed
    other_role = roles.create_role(code="other", name="Unassigned required role")
    restricted = CapabilityDeclarationV4.model_validate(
        {
            **cap.model_dump(),
            "authorization_requirement": {
                **cap.authorization_requirement.model_dump(),
                "any_of_roles": [
                    {"resource_id": other_role.id, "version": other_role.updated_at.isoformat()}
                ],
            },
        }
    )
    with pytest.raises(AccessDeniedError):
        authority.require(subject, restricted, facts, uuid4())
    for target in (
        replace(facts, business_version_id=uuid4()),
        replace(facts, id=uuid4()),
        replace(facts, environment="PROD"),
    ):
        with pytest.raises(AccessDeniedError):
            authority.require(subject, cap, target, uuid4())
    store.replace_role_policies(
        PermissionDomain.BUSINESS,
        role.id,
        (replace(grant, id=uuid4()), replace(grant, id=uuid4(), effect=DecisionEffect.DENY)),
        expected_version=store.policy_snapshot().version,
        actor_id=user.id,
    )
    with pytest.raises(AccessDeniedError):
        authority.require(subject, cap, facts, uuid4())
    store.replace_role_policies(
        PermissionDomain.BUSINESS,
        role.id,
        (replace(grant, id=uuid4()),),
        expected_version=store.policy_snapshot().version,
        actor_id=user.id,
    )
    roles.revoke_assignment(role.id, assignment.id)
    with pytest.raises(AccessDeniedError):
        authority.require(subject, cap, facts, uuid4())


def test_a_requirement_without_roles_or_subjects_is_valid_default_rules() -> None:
    cap = CapabilityDeclarationV4.model_validate(
        {
            "id": str(uuid4()),
            "version": "1",
            "name": "Start",
            "kind": "Action",
            "semantics": "Start",
            "side_effects": "Writes",
            "intent": "sync",
            "authorization_requirement": {
                "resource_type": "business_capability",
                "action": "action",
                "scope": "all",
                "workflow_operation": "start",
            },
        }
    )
    requirement = cap.authorization_requirement
    assert requirement.any_of_roles == () and requirement.any_of_subjects == ()
    assert CapabilityDeclarationV4.model_validate(cap.model_dump()) == cap


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_default_rules_requirement_admits_a_granted_member_but_listed_roles_still_restrict(
    database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    identities.register_identity_provider(name="Default rules", issuer="https://s5.example.test")
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://s5.example.test", subject="member"
    )
    store = PostgresAccessRepository(database)
    store.bootstrap(user.id, trusted_issuer="https://s5.example.test")
    roles = BusinessRoleService(PostgresBusinessRoleRepository(database))
    role = roles.create_role(code="member", name="Member")
    roles.assign_user(role.id, user.id)

    def declaration(extra: dict[str, object]) -> CapabilityDeclarationV4:
        return CapabilityDeclarationV4.model_validate(
            {
                "id": str(uuid4()),
                "version": "1",
                "name": "Read",
                "kind": "Query",
                "semantics": "Read",
                "side_effects": "None",
                "intent": "sync",
                "authorization_requirement": {
                    "resource_type": "business_capability",
                    "action": "query",
                    "scope": "all",
                    **extra,
                },
            }
        )

    default_rules = declaration({})
    facts = ResourceFacts(
        "business_capability",
        PermissionDomain.BUSINESS,
        default_rules.id,
        environment="TEST",
        business_id=uuid4(),
        business_version_id=uuid4(),
    )
    grant = PermissionPolicy(
        uuid4(),
        role.id,
        PermissionDomain.BUSINESS,
        "query",
        "business_capability",
        DecisionEffect.ALLOW,
        environment="TEST",
        business_id=facts.business_id,
        business_version_id=facts.business_version_id,
    )
    store.replace_role_policies(
        PermissionDomain.BUSINESS,
        role.id,
        (grant,),
        expected_version=store.policy_snapshot().version,
        actor_id=user.id,
    )
    authority = BusinessCapabilityAuthorization(
        store,
        PostgresPrincipalDirectory(database),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    subject = Subject(user.id, SubjectKind.HUMAN)
    assert authority.require(subject, default_rules, facts, uuid4()).allowed
    other = roles.create_role(code="other", name="Unassigned")
    listed = declaration(
        {"any_of_roles": [{"resource_id": str(other.id), "version": other.updated_at.isoformat()}]}
    )
    with pytest.raises(AccessDeniedError):
        authority.require(subject, listed, facts, uuid4())
    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    with pytest.raises(AccessDeniedError):
        authority.require(stranger, default_rules, facts, uuid4())
