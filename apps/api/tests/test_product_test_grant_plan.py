"""Approved finite TEST policy matrix through existing HTTP/PG and Casbin boundaries."""

from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DataScope,
    DecisionEffect,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def plan() -> list[dict[str, object]]:
    groups = (
        ("business_definition", ("create",), "all"),
        (
            "business_definition",
            ("read", "update", "propose", "confirm", "bind", "freeze"),
            "self_owned",
        ),
        ("agent_definition", ("read", "create", "update", "freeze"), "all"),
        ("model_registry", ("read", "create", "update", "disable"), "all"),
        ("model_policy", ("read", "create", "update"), "all"),
        ("knowledge_asset", ("read", "create", "update", "ingest"), "all"),
        ("file", ("read", "create"), "all"),
        ("plugin_manifest", ("read",), "all"),
    )
    return [
        dict(
            resource_type=resource,
            action=action,
            effect="allow",
            scope=scope,
            environment="TEST",
            resource_ids=[],
            business_id=None,
            business_version_id=None,
        )
        for resource, actions, scope in groups
        for action in actions
    ]


def test_exact_grant_readback_scope_denies_audit_and_revoke(secured: SecuredHttp) -> None:
    original = secured.store.policy_snapshot()
    admin = Subject(secured.admin_id, SubjectKind.HUMAN)
    tester = Subject(secured.reader_id, SubjectKind.HUMAN)
    status, created = access_request(
        secured.app,
        "POST",
        "/v1/platform-roles",
        {"code": "synthetic-product-test", "name": "Synthetic product TEST"},
        bearer("admin-token"),
    )
    assert status == 201 and isinstance(created, dict)
    role_id = UUID(str(created["id"]))
    path = f"/v1/access/role-policies/platform/{role_id}"
    status, before = access_request(secured.app, "GET", path, headers=bearer("admin-token"))
    assert status == 200 and isinstance(before, dict) and before["policies"] == []
    policies = plan()
    assert len(policies) == 25
    status, _ = access_request(
        secured.app,
        "PUT",
        path,
        {"expected_version": before["policy_version"], "policies": policies},
        bearer("admin-token"),
    )
    assert status == 200
    status, assigned = access_request(
        secured.app,
        "POST",
        f"/v1/platform-roles/{role_id}/assignments",
        {"platform_user_id": str(admin.id)},
        bearer("admin-token"),
    )
    assert status == 201 and isinstance(assigned, dict)
    status, saved = access_request(secured.app, "GET", path, headers=bearer("admin-token"))
    assert status == 200 and isinstance(saved, dict) and len(saved["policies"]) == 25
    snapshot = secured.store.policy_snapshot()
    assert tuple(p for p in snapshot.policies if p.role_id != role_id) == original.policies
    current = secured.access.directory.principal(admin)
    other = secured.access.directory.principal(tester)
    assert role_id in current.platform_roles and other.platform_roles == ()
    rules = tuple(p for p in snapshot.policies if p.role_id == role_id)
    assert len(rules) == 25

    def allowed(principal, action, resource, rules=snapshot.policies):
        return secured.access.authorization.authorize(
            AuthorizationContext(principal, action, resource),
            rules,
            policy_version=snapshot.version,
        ).allowed

    # Resources are synthetic typed facts; principals and policies are reread from real PG.
    for rule in rules:
        resource = ResourceFacts(
            rule.resource_type, PermissionDomain.PLATFORM, uuid4(), "TEST", owner=admin
        )
        assert allowed(current, rule.action, resource)
        assert not allowed(other, rule.action, resource)
        assert not allowed(current, rule.action, replace(resource, environment="PROD"))
        assert not allowed(
            current, rule.action, replace(resource, domain=PermissionDomain.BUSINESS)
        )
        if rule.scope is DataScope.SELF_OWNED:
            assert not allowed(current, rule.action, replace(resource, owner=tester))
            assert not allowed(current, rule.action, replace(resource, owner=None))
        denied = replace(rule, id=uuid4(), effect=DecisionEffect.DENY, scope=DataScope.ALL)
        assert not allowed(current, rule.action, resource, (*snapshot.policies, denied))
    for resource_type, action in (
        ("model_credential", "use"),
        ("model_credential", "provision"),
        ("model_registry", "test_connection"),
        ("business_publication", "publish"),
        ("plugin_manifest", "publish"),
        ("plugin_manifest", "create"),
    ):
        assert not allowed(
            current,
            action,
            ResourceFacts(resource_type, PermissionDomain.PLATFORM, uuid4(), "TEST", owner=admin),
        )
    audits = secured.store.list_audits()
    assert any(
        a.resource_type == "permission_policy" and a.action == "update" and a.allowed
        for a in audits
    )
    assert any(
        a.resource_type == "platform_role_assignment" and a.action == "assign" and a.allowed
        for a in audits
    )
    assignment_id = str(assigned["id"])
    status, _ = access_request(
        secured.app,
        "DELETE",
        f"/v1/platform-roles/{role_id}/assignments/{assignment_id}",
        headers=bearer("admin-token"),
    )
    assert status == 200
    revoked = secured.access.directory.principal(admin)
    assert role_id not in revoked.platform_roles
    assert all(
        not allowed(
            revoked,
            p.action,
            ResourceFacts(p.resource_type, PermissionDomain.PLATFORM, uuid4(), "TEST", owner=admin),
        )
        for p in rules
    )
    assert len(secured.roles.list_assignments(role_id)) == 1
    assert secured.roles.list_assignments(role_id)[0].status.value == "disabled"
    assert (
        len(tuple(p for p in secured.store.policy_snapshot().policies if p.role_id == role_id))
        == 25
    )
