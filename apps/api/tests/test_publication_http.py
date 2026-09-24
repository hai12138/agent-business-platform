from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_business_v4_contract import requirement_payload
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.composition import build_publication_services
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.proposals import Interview
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_publication_http_requires_independent_grants_and_executed_evidence(
    secured: SecuredHttp,
    publication_database: str,
) -> None:
    dsn = publication_database
    modeling = ModelingService(
        PostgresBusinessRepository(dsn), catalog=PostgresModelingResourceCatalog(dsn)
    )
    services = build_publication_services(dsn, modeling, secured.access)
    secured.app.state.publication_services = services
    business_roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    role = business_roles.create_role(code="publication-reader", name="Reader")
    business_roles.assign_user(role.id, secured.reader_id)
    draft = modeling.create(
        Blueprint.model_validate(
            {
                **structurally_ready_blueprint().model_dump(mode="json"),
                "schema_version": "4",
                "runtime_definition": {},
            }
        ),
        actor_id=secured.reader_id,
        trace_id=uuid4(),
    )
    cap = requirement_payload()["capabilities"][0]
    cap["authorization_requirement"]["any_of_roles"] = [
        {"resource_id": str(role.id), "version": role.updated_at.isoformat()}
    ]
    proposal = modeling.propose(
        draft.id,
        1,
        Interview.model_validate(
            {
                "statement": "Read instances",
                "operations": [{"kind": "set_capabilities", "value": [cap]}],
            }
        ),
        actor_id=secured.reader_id,
        trace_id=uuid4(),
    )
    accepted = modeling.confirm(
        draft.id, proposal.id, 1, actor_id=secured.reader_id, trace_id=uuid4()
    )
    version = modeling.freeze(
        draft.id, accepted.revision, actor_id=secured.reader_id, trace_id=uuid4()
    )
    prefix = "/v1/business-capability-publications"
    mapping = {
        "business_id": str(draft.id),
        "business_version_id": str(version.id),
        "capability_id": cap["id"],
        "operation": "instances",
    }
    headers = bearer("reader-token")
    assert access_request(secured.app, "POST", prefix + "/candidates", mapping)[0] == 401
    assert (
        access_request(secured.app, "POST", prefix + "/candidates", mapping, bearer("admin-token"))[
            0
        ]
        == 403
    )
    assert access_request(secured.app, "POST", prefix + "/candidates", mapping, headers)[0] == 403
    publisher = secured.roles.create_role(code="publisher", name="TEST publisher")
    secured.roles.assign_user(publisher.id, secured.reader_id)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        publisher.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                publisher.id,
                PermissionDomain.PLATFORM,
                action,
                "business_publication",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("read", "test", "publish", "disable")
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    status, candidate = access_request(
        secured.app, "POST", prefix + "/candidates", mapping, headers
    )
    assert status == 201 and isinstance(candidate, dict), candidate
    path = prefix + "/candidates/" + candidate["id"]
    assert access_request(secured.app, "GET", path, headers=headers)[0] == 200
    assert (
        access_request(secured.app, "POST", path + "/publish", {"confirmed": True}, headers)[0]
        == 409
    )
    assert access_request(secured.app, "POST", path + "/tests", {"passed": True}, headers)[0] == 422
    assert access_request(secured.app, "POST", path + "/tests", {}, headers)[0] == 403
    secured.store.replace_role_policies(
        PermissionDomain.BUSINESS,
        role.id,
        (
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.BUSINESS,
                "query",
                "business_capability",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=draft.id,
                business_version_id=version.id,
            ),
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    status, tested = access_request(secured.app, "POST", path + "/tests", {}, headers)
    assert status == 201 and isinstance(tested, dict) and tested["state"] == "passed", tested
    assert (
        access_request(secured.app, "POST", path + "/publish", {"confirmed": False}, headers)[0]
        == 422
    )
    status, published = access_request(
        secured.app, "POST", path + "/publish", {"confirmed": True}, headers
    )
    assert status == 201 and isinstance(published, dict), published
    assert published["test_id"] == tested["id"]
    path = prefix + "/" + published["id"]
    assert access_request(secured.app, "GET", path, headers=bearer("admin-token"))[0] == 403
    status, disabled = access_request(
        secured.app, "POST", path + "/disable", {"confirmed": True}, headers
    )
    assert status == 200 and isinstance(disabled, dict) and disabled["enabled"] is False, disabled
    assert access_request(secured.app, "GET", path, headers=headers) == (200, disabled)
    assert modeling.version(draft.id, version.id) == version
    assert "CapabilityMapping" in secured.app.openapi()["components"]["schemas"]
