"""Isolated PG/ASGI regression: five exact-registry grants, no Provider or real material."""

import json
from collections.abc import Iterator
from dataclasses import dataclass, replace
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_credential_ingress import assert_private, request
from test_model_governance_domain import model
from test_model_governance_http import Scenario
from test_model_governance_http import scenario as scenario
from test_product_test_grant_plan import plan as shared_plan
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DataScope,
    DecisionEffect,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_credentials.store import MemoryCredentialStore
from agent_platform_api.persistence.model_credential_migrations import (
    ModelCredentialMigrationRunner,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]
SYNTHETIC_MATERIAL = "synthetic-grant-regression-ONLY"
ACTIONS = (
    ("model_credential", "read"),
    ("model_credential", "provision"),
    ("model_credential", "use"),
    ("model_credential", "revoke"),
    ("model_registry", "test_connection"),
)


def plan(registry_id: UUID) -> list[dict[str, object]]:
    return [
        {
            "resource_type": resource,
            "action": action,
            "effect": "allow",
            "scope": "explicit_resources",
            "resource_ids": [str(registry_id)],
            "environment": "TEST",
            "business_id": None,
            "business_version_id": None,
        }
        for resource, action in ACTIONS
    ]


def http(source: Scenario, method: str, path: str, payload=None, token="admin-token"):
    return access_request(source.secured.app, method, path, payload, bearer(token))


def replace_policies(source: Scenario, role_id: UUID, policies: list[dict[str, object]]):
    path = f"/v1/access/role-policies/platform/{role_id}"
    status, current = http(source, "GET", path)
    assert status == 200 and isinstance(current, dict)
    status, saved = http(
        source,
        "PUT",
        path,
        {"expected_version": current["policy_version"], "policies": policies},
    )
    assert status == 200 and isinstance(saved, dict), saved
    return saved


@dataclass
class GrantFixture:
    source: Scenario
    service: ModelCredentialService
    registry_id: UUID
    foreign_id: UUID
    original_policies: tuple
    original_role: object
    original_members: tuple
    role_id: UUID | None = None
    assignment_id: UUID | None = None

    def unchanged(self):
        store = self.source.secured.store
        assert (
            tuple(p for p in store.policy_snapshot().policies if p.role_id != self.role_id)
            == self.original_policies
        )
        assert self.source.secured.roles.get_role(self.source.role) == self.original_role
        assert self.source.secured.roles.list_assignments(self.source.role) == self.original_members
        assert len(self.original_members) == 2
        assert {a.platform_user_id for a in self.original_members} == {
            self.source.secured.admin_id,
            self.source.secured.reader_id,
        }
        assert self.service._transport is None and self.service._provider is None

    def install(self):
        status, created = http(
            self.source,
            "POST",
            "/v1/platform-roles",
            {
                "code": "synthetic-model-credential-exact",
                "name": "Synthetic model credential scope",
            },
        )
        assert status == 201 and isinstance(created, dict)
        self.role_id = UUID(str(created["id"]))
        saved = replace_policies(self.source, self.role_id, plan(self.registry_id))
        assert len(saved["policies"]) == 5
        status, assigned = http(
            self.source,
            "POST",
            f"/v1/platform-roles/{self.role_id}/assignments",
            {"platform_user_id": str(self.source.secured.admin_id)},
        )
        assert status == 201 and isinstance(assigned, dict)
        self.assignment_id = UUID(str(assigned["id"]))
        members = self.source.secured.roles.list_assignments(self.role_id)
        assert len(members) == 1 and members[0].platform_user_id == self.source.secured.admin_id
        self.unchanged()

    def advisory(self, resource: str, action: str, registry_id=None, token="admin-token"):
        status, decision = http(
            self.source,
            "POST",
            "/v1/access/decisions",
            {
                "resource_type": resource,
                "action": action,
                "resource_id": str(registry_id or self.registry_id),
            },
            token,
        )
        assert status == 200 and isinstance(decision, dict), decision
        return decision["decision"]

    def credential(
        self,
        suffix="/credential",
        *,
        method="GET",
        body=None,
        token="admin-token",
        registry_id=None,
    ):
        status, response, headers, _ = request(
            self.source.secured.app,
            path=f"/v1/model-registry/{registry_id or self.registry_id}{suffix}",
            method=method,
            token=token,
            chunks=(b"" if body is None else json.dumps(body).encode(),),
        )
        assert_private(headers)
        assert SYNTHETIC_MATERIAL not in json.dumps(response)
        return status, response

    def provision(self):
        return self.credential(
            method="POST",
            body={
                "expected_revision": 1,
                "secret": SYNTHETIC_MATERIAL,
                "reason": "Synthetic permission regression",
                "idempotency_key": str(uuid4()),
            },
        )


@pytest.fixture
def grants(scenario: Scenario) -> Iterator[GrantFixture]:
    """Set up pre-existing 25 shared policies/two members before scoped operation."""
    source = scenario
    replace_policies(source, source.role, shared_plan())
    status, _ = http(
        source,
        "POST",
        f"/v1/platform-roles/{source.role}/assignments",
        {"platform_user_id": str(source.secured.admin_id)},
    )
    assert status == 201
    records = []
    for name in ("Exact synthetic Registry", "Foreign synthetic Registry"):
        status, record = http(
            source,
            "POST",
            "/v1/model-registry",
            {
                "configuration": model().model_copy(update={"name": name}).model_dump(mode="json"),
                "reason": "Synthetic setup",
            },
        )
        assert status == 201 and isinstance(record, dict), record
        records.append(UUID(str(record["id"])))
    runner = ModelCredentialMigrationRunner(source.dsn)
    runner.up()
    service = ModelCredentialService(
        PostgresCredentialRepository(source.dsn),
        PlatformCredentialAuthority(source.secured.access),
        MemoryCredentialStore(),
    )
    source.secured.app.state.model_credentials = service
    assert len(records) == 2
    registry_id, foreign_id = records
    value = GrantFixture(
        source,
        service,
        registry_id,
        foreign_id,
        source.secured.store.policy_snapshot().policies,
        source.secured.roles.get_role(source.role),
        source.secured.roles.list_assignments(source.role),
    )
    try:
        yield value
    finally:
        runner.down()


def test_exact_five_http_policy_matrix_keeps_shared_role_and_denies_other_scopes(
    grants: GrantFixture,
):
    v = grants
    v.install()
    assert v.role_id is not None
    secured = v.source.secured
    snapshot = secured.store.policy_snapshot()
    rules = tuple(p for p in snapshot.policies if p.role_id == v.role_id)
    assert len(rules) == 5
    assert {(p.resource_type, p.action) for p in rules} == set(ACTIONS)
    admin = secured.access.directory.principal(Subject(secured.admin_id, SubjectKind.HUMAN))
    tester = secured.access.directory.principal(Subject(secured.reader_id, SubjectKind.HUMAN))
    assert v.role_id in admin.platform_roles and v.role_id not in tester.platform_roles

    def allowed(principal, action, resource, policies=snapshot.policies):
        return secured.access.authorization.authorize(
            AuthorizationContext(principal, action, resource),
            policies,
            policy_version=snapshot.version,
        ).allowed

    for rule in rules:
        assert rule.domain is PermissionDomain.PLATFORM
        assert rule.effect is DecisionEffect.ALLOW
        assert rule.scope is DataScope.EXPLICIT_RESOURCES
        assert rule.resource_ids == (v.registry_id,)
        assert rule.environment == "TEST"
        resource = ResourceFacts(
            rule.resource_type, PermissionDomain.PLATFORM, v.registry_id, "TEST"
        )
        assert allowed(admin, rule.action, resource)
        assert not allowed(tester, rule.action, resource)
        assert not allowed(admin, rule.action, replace(resource, id=v.foreign_id))
        assert not allowed(admin, rule.action, replace(resource, environment="PROD"))
        assert not allowed(admin, rule.action, replace(resource, domain=PermissionDomain.BUSINESS))
        explicit_deny = replace(rule, id=uuid4(), effect=DecisionEffect.DENY)
        assert not allowed(admin, rule.action, resource, (*snapshot.policies, explicit_deny))
        assert v.advisory(rule.resource_type, rule.action, token="reader-token") == "deny"
        assert v.advisory(rule.resource_type, rule.action, registry_id=v.foreign_id) == "deny"
    # No child exists: present policy is not an executable credential or Provider grant.
    expected = {"read": "allow", "provision": "allow", "use": "deny", "revoke": "deny"}
    for action, effect in expected.items():
        assert v.advisory("model_credential", action) == effect
    assert v.advisory("model_registry", "test_connection") == "deny"
    assert v.credential()[1]["status"] == "missing"
    assert v.credential(token="reader-token")[0] == 403
    assert v.credential(registry_id=v.foreign_id)[0] == 403
    v.unchanged()


@pytest.mark.parametrize("restriction", ["missing_use", "self_use", "explicit_deny_use"])
def test_initial_provision_still_requires_explicit_use_without_prospective_ownership(
    grants: GrantFixture, restriction: str
):
    v = grants
    v.install()
    assert v.role_id is not None
    policies = plan(v.registry_id)
    if restriction == "missing_use":
        policies = [p for p in policies if p["action"] != "use"]
    elif restriction == "self_use":
        policies = [
            dict(p, scope="self_owned", resource_ids=[]) if p["action"] == "use" else p
            for p in policies
        ]
    else:
        policies.append(dict(next(p for p in policies if p["action"] == "use"), effect="deny"))
    replace_policies(v.source, v.role_id, policies)
    assert v.advisory("model_credential", "read") == "allow"
    assert v.advisory("model_credential", "provision") == "deny"
    assert v.advisory("model_credential", "use") == "deny"
    assert v.provision()[0] == 403
    assert v.credential()[1]["status"] == "missing"
    assert v.source.service.repository.get("registry", v.registry_id).revision == 1
    assert isinstance(v.service.store, MemoryCredentialStore)
    assert v.service.store._entries == {}
    with psycopg.connect(v.source.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.owner"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.command_receipt"
        ).fetchone() == (0,)
    v.unchanged()


def test_scoped_first_provision_revoke_and_assignment_revocation_preserve_original_access(
    grants: GrantFixture,
):
    v = grants
    v.install()
    assert v.role_id is not None
    status, staged = v.provision()
    assert status == 201 and staged["status"] == "unavailable", staged
    status, current = v.credential()
    assert status == 200 and current["status"] == "available"
    assert current["test_admission"] == "unconfigured"
    assert current["owner_id"] == str(v.source.secured.admin_id)
    for resource, action in ACTIONS:
        assert v.advisory(resource, action) == "allow"
        assert v.advisory(resource, action, token="reader-token") == "deny"
        assert v.advisory(resource, action, registry_id=v.foreign_id) == "deny"
    assert v.credential(token="reader-token")[0] == 403
    status, revoked = v.credential(
        "/credential/revoke",
        method="POST",
        body={
            "expected_revision": 2,
            "generation": current["generation"],
            "reason": "Synthetic revoke",
            "idempotency_key": str(uuid4()),
        },
    )
    assert status == 200 and revoked["status"] == "revoked" and revoked["registry_revision"] == 3
    status, _ = http(
        v.source,
        "DELETE",
        f"/v1/platform-roles/{v.role_id}/assignments/{v.assignment_id}",
    )
    assert status == 200
    for resource, action in ACTIONS:
        assert v.advisory(resource, action) == "deny"
    assert v.credential()[0] == 403
    assert v.advisory("model_registry", "read") == "allow"
    assert v.advisory("model_registry", "read", token="reader-token") == "allow"
    retained = v.source.secured.roles.list_assignments(v.role_id)
    assert len(retained) == 1 and retained[0].status.value == "disabled"
    assert (
        len(
            [p for p in v.source.secured.store.policy_snapshot().policies if p.role_id == v.role_id]
        )
        == 5
    )
    assert any(
        a.resource_type == "platform_role_assignment" and a.action == "assign" and a.allowed
        for a in v.source.secured.store.list_audits()
    )
    with psycopg.connect(v.source.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.connection_test"
        ).fetchone() == (0,)
        for table in (
            "owner",
            "generation",
            "binding_revision",
            "command_receipt",
            "outbox",
        ):
            rows = connection.execute(
                "SELECT to_jsonb(t)::text FROM platform_model_credentials." + table + " t"
            ).fetchall()
            assert SYNTHETIC_MATERIAL not in str(rows)
    v.unchanged()
