from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_v4_contract import requirement_payload

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_v4_http_requires_explicit_modeling_authority_and_confirmation(
    secured: SecuredHttp,
    modeling_database: str,
) -> None:
    secured.app.state.modeling_service = ModelingService(
        PostgresBusinessRepository(modeling_database),
        catalog=PostgresModelingResourceCatalog(modeling_database),
    )
    role = secured.roles.create_role(code="author", name="Author")
    secured.roles.assign_user(role.id, secured.reader_id)
    policies = tuple(
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            action,
            "business_definition",
            DecisionEffect.ALLOW,
        )
        for action in ("create", "read", "propose", "confirm", "freeze")
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        policies,
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    roles = BusinessRoleService(PostgresBusinessRoleRepository(modeling_database))
    reader = roles.create_role(code="business-reader", name="Business reader")
    headers = bearer("reader-token")
    blueprint = {
        **structurally_ready_blueprint().model_dump(mode="json"),
        "schema_version": "4",
        "runtime_definition": {},
    }
    status, business = access_request(
        secured.app, "POST", "/v1/businesses", {"blueprint": blueprint}, headers
    )
    assert status == 201 and isinstance(business, dict), business
    path = "/v1/businesses/" + business["id"]
    cap = requirement_payload()["capabilities"][0]
    cap["authorization_requirement"]["any_of_roles"] = [
        {"resource_id": str(reader.id), "version": reader.updated_at.isoformat()}
    ]
    body = {
        "expected_revision": 1,
        "interview": {
            "statement": "Propose, never grant",
            "operations": [{"kind": "set_capabilities", "value": [cap]}],
        },
    }
    assert (
        access_request(secured.app, "POST", path + "/proposals", body, bearer("admin-token"))[0]
        == 403
    )
    status, proposed = access_request(secured.app, "POST", path + "/proposals", body, headers)
    assert status == 201 and isinstance(proposed, dict), proposed
    assert proposed["diff"][0]["section"] == "capabilities"
    assert (
        access_request(
            secured.app,
            "POST",
            path + "/proposals/" + proposed["id"] + "/confirm",
            {"expected_revision": 1},
            headers,
        )[0]
        == 200
    )
    status, frozen = access_request(
        secured.app, "POST", path + "/versions", {"expected_revision": 2}, headers
    )
    assert status == 201 and isinstance(frozen, dict), frozen
    assert frozen["blueprint"]["schema_version"] == "4"
    assert frozen["status"] == "Frozen"
    assert not any(
        p.resource_type == "business_capability" for p in secured.store.policy_snapshot().policies
    )
    cap["authorization"] = {"resource_id": str(uuid4()), "version": "1"}
    assert access_request(secured.app, "POST", path + "/proposals", body, headers)[0] == 422
    schema = secured.app.openapi()["components"]["schemas"]
    assert "CapabilityAuthorizationRequirement" in schema


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_description_change_through_the_wizard_proposal_calls_keeps_test_readiness(
    secured: SecuredHttp,
    modeling_database: str,
) -> None:
    secured.app.state.modeling_service = ModelingService(
        PostgresBusinessRepository(modeling_database),
        catalog=PostgresModelingResourceCatalog(modeling_database),
    )
    role = secured.roles.create_role(code="author", name="Author")
    secured.roles.assign_user(role.id, secured.reader_id)
    policies = tuple(
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            action,
            "business_definition",
            DecisionEffect.ALLOW,
        )
        for action in ("create", "read", "propose", "confirm", "freeze")
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        policies,
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    roles = BusinessRoleService(PostgresBusinessRoleRepository(modeling_database))
    reader = roles.create_role(code="business-reader", name="Business reader")
    headers = bearer("reader-token")
    blueprint = {
        **structurally_ready_blueprint().model_dump(mode="json"),
        "schema_version": "4",
        "runtime_definition": {},
    }
    status, business = access_request(
        secured.app, "POST", "/v1/businesses", {"blueprint": blueprint}, headers
    )
    assert status == 201 and isinstance(business, dict), business
    path = "/v1/businesses/" + business["id"]
    cap = requirement_payload()["capabilities"][0]
    cap["authorization_requirement"]["any_of_roles"] = [
        {"resource_id": str(reader.id), "version": reader.updated_at.isoformat()}
    ]

    def propose(revision: int, capability: dict, statement: str) -> dict:  # type: ignore[type-arg]
        # Same body as the wizard capability save: business-api propose().
        body = {
            "expected_revision": revision,
            "interview": {
                "statement": statement,
                "operations": [{"kind": "set_capabilities", "value": [capability]}],
            },
        }
        status, proposed = access_request(secured.app, "POST", path + "/proposals", body, headers)
        assert status == 201 and isinstance(proposed, dict), proposed
        return proposed

    def confirm(revision: int, proposal: dict) -> dict:  # type: ignore[type-arg]
        status, result = access_request(
            secured.app,
            "POST",
            path + "/proposals/" + proposal["id"] + "/confirm",
            {"expected_revision": revision},
            headers,
        )
        assert status == 200 and isinstance(result, dict), result
        return result

    confirm(1, propose(1, cap, "明确声明业务能力"))
    status, current = access_request(secured.app, "GET", path, headers=headers)
    assert status == 200 and isinstance(current, dict)
    stored = current["blueprint"]["capabilities"][0]
    assert stored["semantics"] == cap["semantics"]

    changed = {**stored, "semantics": "在测试修复后更清晰的业务含义", "version": "2"}
    proposal = propose(current["revision"], changed, "测试修复：更新能力描述")
    assert proposal["diff"][0]["section"] == "capabilities"
    result = confirm(current["revision"], proposal)
    assert result["revision"] == current["revision"] + 1
    status, after = access_request(secured.app, "GET", path, headers=headers)
    assert status == 200 and isinstance(after, dict)
    saved = after["blueprint"]["capabilities"][0]
    assert saved["semantics"] == "在测试修复后更清晰的业务含义" and saved["version"] == "2"
    assert saved["id"] == stored["id"] and saved["name"] == stored["name"]
    status, readiness = access_request(secured.app, "GET", path + "/readiness", headers=headers)
    assert status == 200 and isinstance(readiness, dict)
    assert readiness["test_ready"] is True and readiness["production_ready"] is False
    status, frozen = access_request(
        secured.app, "POST", path + "/versions", {"expected_revision": after["revision"]}, headers
    )
    assert status == 201 and isinstance(frozen, dict), frozen
    assert frozen["readiness"]["test_ready"] is True
    assert frozen["blueprint"]["capabilities"][0]["semantics"] == "在测试修复后更清晰的业务含义"
