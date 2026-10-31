"""Fixed local TEST admin plan through public ASGI/PG APIs, no real Provider."""

import json
from dataclasses import replace
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_credential_grant_plan import GrantFixture, http, replace_policies
from test_model_credential_grant_plan import grants as grants
from test_model_governance_domain import model
from test_model_governance_http import scenario as scenario
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.catalog import ACTION_CATALOG, ADMIN_ACTIONS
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
PLAN = json.loads(
    (Path(__file__).parents[2] / "web/src/data/local-test-admin-plan.json").read_text()
)


# Immutable 111-action plan approved before the independent Human-profile extension.
# Source: local-test-admin-plan.json at 277bb3ae33996d31484e135954c725676b57277d.
# Catalog growth cannot silently authorize additional local installation grants.
_APPROVED_PLAN_ACTIONS = (
    ("platform_user", ("read", "create", "update")),
    ("identity_provider", ("read", "create", "update")),
    ("identity_binding", ("read", "create", "delete")),
    ("service_identity", ("read", "create", "update")),
    ("service_identity_binding", ("read", "create", "delete")),
    ("organization", ("read", "create", "update")),
    ("organization_unit", ("read", "create", "update", "delete")),
    ("organization_membership", ("read", "create", "update")),
    ("external_organization_binding", ("read", "create")),
    ("platform_role", ("read", "create", "update", "delete")),
    ("business_role", ("read", "create", "update", "delete")),
    ("platform_role_assignment", ("read", "assign", "revoke")),
    ("business_role_assignment", ("read", "assign", "revoke")),
    ("service_role_assignment", ("read", "assign", "revoke")),
    ("permission_policy", ("read", "update")),
    ("business_definition", ("read", "create", "update", "propose", "confirm", "bind", "freeze")),
    ("business_publication", ("read", "test", "publish", "disable")),
    ("agent_definition", ("read", "create", "update", "freeze")),
    ("agent_test_runtime", ("read", "test", "deploy", "disable")),
    ("data_source", ("read", "create", "update", "disable", "discover")),
    (
        "enterprise_capability",
        ("read", "create", "update", "review", "test", "publish", "disable", "deprecate"),
    ),
    ("data_egress_policy", ("read", "update")),
    ("model_registry", ("read", "create", "update", "disable", "test_connection")),
    ("model_credential", ("read", "provision", "use", "revoke")),
    ("model_policy", ("read", "create", "update")),
    ("notification_channel", ("read", "create", "update", "publish", "disable")),
    ("plugin_manifest", ("read", "create", "update", "publish", "disable")),
    ("file", ("read", "create", "disable")),
    ("knowledge_asset", ("read", "create", "update", "ingest", "disable")),
    ("workflow_deployment", ("deploy",)),
)
_PROFILE_ACTIONS = {("platform_user_profile", action) for action in ("read", "update")}
# Approved catalog extensions remain outside the immutable 111-action grant plan.
# ACCESS_CONTROL_BASELINE: V1 menu/admin, model re-enable, and CR-K01-BPP-001.
_LATER_ACTIONS = _PROFILE_ACTIONS | {
    ("menu_models", "access"),
    ("installation_admin", "access"),
    ("model_registry", "enable"),
    # Explicitly approved CR-RAGFLOW-RC2 D1; never inherited by the old plan.
    ("knowledge_asset", "retrieve"),
    ("knowledge_asset", "publish"),
    *(('business_policy_management', action) for action in
      ("read", "create", "update", "disable", "enable")),
}


def plan():
    return [
        {
            "resource_type": group["resource_type"],
            "action": action,
            "effect": "allow",
            "scope": "all",
            "resource_ids": [],
            "environment": "TEST",
            "business_id": None,
            "business_version_id": None,
        }
        for group in PLAN
        for action in group["actions"]
    ]


def install(v: GrantFixture):
    status, role = http(
        v.source,
        "POST",
        "/v1/platform-roles",
        {"code": "synthetic-fixed-test-admin", "name": "Synthetic fixed TEST admin"},
    )
    assert status == 201 and isinstance(role, dict)
    v.role_id = UUID(str(role["id"]))
    saved = replace_policies(v.source, v.role_id, plan())
    assert len(saved["policies"]) == 111
    status, assignment = http(
        v.source,
        "POST",
        f"/v1/platform-roles/{v.role_id}/assignments",
        {"platform_user_id": str(v.source.secured.admin_id)},
    )
    assert status == 201 and isinstance(assignment, dict)
    v.assignment_id = UUID(str(assignment["id"]))
    v.unchanged()


def test_fixed_plan_stays_frozen_and_preserves_tester_deny_and_environment(grants):
    v = grants
    expected = {
        (resource_type, action)
        for resource_type, actions in _APPROVED_PLAN_ACTIONS
        for action in actions
    }
    catalog = {
        (row.resource_type, row.action)
        for row in ACTION_CATALOG
        if row.domain is PermissionDomain.PLATFORM
    }
    actual = {(p["resource_type"], p["action"]) for p in plan()}
    assert actual == expected and len(actual) == len(plan()) == 111 and len(PLAN) == 30
    assert catalog == expected | _LATER_ACTIONS
    assert actual.isdisjoint(_LATER_ACTIONS)
    assert {(row.resource_type, row.action) for row in ADMIN_ACTIONS}.isdisjoint(_LATER_ACTIONS)
    install(v)
    secured = v.source.secured
    snapshot = secured.store.policy_snapshot()
    rules = tuple(p for p in snapshot.policies if p.role_id == v.role_id)
    assert len(rules) == 111
    admin = secured.access.directory.principal(Subject(secured.admin_id, SubjectKind.HUMAN))
    tester = secured.access.directory.principal(Subject(secured.reader_id, SubjectKind.HUMAN))
    assert v.role_id in admin.platform_roles and v.role_id not in tester.platform_roles
    members = secured.roles.list_assignments(v.role_id)
    assert len(members) == 1 and members[0].platform_user_id == secured.admin_id

    def allowed(principal, action, resource, policies):
        return secured.access.authorization.authorize(
            AuthorizationContext(principal, action, resource),
            policies,
            policy_version=snapshot.version,
        ).allowed

    for resource_type, action in _LATER_ACTIONS:
        resource = ResourceFacts(resource_type, PermissionDomain.PLATFORM, uuid4(), "TEST")
        assert not allowed(admin, action, resource, rules)

    for rule in rules:
        assert rule.domain is PermissionDomain.PLATFORM
        assert rule.scope is DataScope.ALL and rule.resource_ids == ()
        assert rule.environment == "TEST" and rule.effect is DecisionEffect.ALLOW
        resource = ResourceFacts(rule.resource_type, PermissionDomain.PLATFORM, uuid4(), "TEST")
        # New IDs of the same supported type are covered; another environment/domain is not.
        assert allowed(admin, rule.action, resource, rules)
        assert not allowed(admin, rule.action, replace(resource, environment="PROD"), rules)
        assert not allowed(
            admin, rule.action, replace(resource, domain=PermissionDomain.BUSINESS), rules
        )
        assert not allowed(admin, "future_action", resource, rules)
        assert not allowed(
            admin, rule.action, replace(resource, resource_type="future_type"), rules
        )
        explicit_deny = replace(rule, id=uuid4(), effect=DecisionEffect.DENY)
        assert not allowed(admin, rule.action, resource, (*rules, explicit_deny))
        assert allowed(tester, rule.action, resource, snapshot.policies) == allowed(
            tester, rule.action, resource, v.original_policies
        )
    v.unchanged()


def test_new_model_credential_ingress_remains_human_owned_and_assignment_revocable(grants):
    v = grants
    install(v)
    # Registry created after the role was installed is covered without a per-model grant.
    status, record = http(
        v.source,
        "POST",
        "/v1/model-registry",
        {
            "configuration": model()
            .model_copy(update={"name": "Later TEST model"})
            .model_dump(mode="json"),
            "reason": "Synthetic later Registry",
        },
    )
    assert status == 201 and isinstance(record, dict)
    v.registry_id = UUID(str(record["id"]))
    assert v.advisory("model_credential", "provision") == "allow"
    assert v.advisory("model_credential", "use") == "deny"  # no child yet
    assert v.provision()[0] == 201
    assert v.credential()[0] == 200
    assert v.credential(token="reader-token")[0] == 403
    assert v.credential(token="service-token")[0] in {401, 403}
    # Even equal ALL policies on tester do not transfer the administrator's secret ownership.
    status, assigned = http(
        v.source,
        "POST",
        f"/v1/platform-roles/{v.role_id}/assignments",
        {"platform_user_id": str(v.source.secured.reader_id)},
    )
    assert status == 201 and isinstance(assigned, dict)
    assert v.credential(token="reader-token")[0] == 403
    assert (
        http(v.source, "DELETE", f"/v1/platform-roles/{v.role_id}/assignments/{assigned['id']}")[0]
        == 200
    )
    assert (
        http(v.source, "DELETE", f"/v1/platform-roles/{v.role_id}/assignments/{v.assignment_id}")[0]
        == 200
    )
    assert v.credential()[0] == 403
    assert v.service._transport is None and v.service._provider is None
    with psycopg.connect(v.source.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.connection_test"
        ).fetchone() == (0,)
    v.unchanged()
