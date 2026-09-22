from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_http_deployment_is_test_only_authorized_intent_not_inline_engine_execution(
    secured: SecuredHttp, runtime_database: str
) -> None:
    versions = PostgresBusinessRepository(runtime_database)
    modeling = ModelingService(versions)
    data = structurally_ready_blueprint().model_dump(mode="json")
    data.update(schema_version="2", runtime_definition={"human_tasks": [], "status_mappings": []})
    business = modeling.create(
        Blueprint.model_validate(data), actor_id=secured.reader_id, trace_id=uuid4()
    )
    version = modeling.freeze(business.id, 1, actor_id=secured.reader_id, trace_id=uuid4())
    repo = PostgresRuntimeRepository(runtime_database)
    secured.app.state.runtime_service = RuntimeService(repo, versions)
    payload = {
        "business_id": str(business.id),
        "version_id": str(version.id),
        "environment": "TEST",
        "idempotency_key": "deploy-api",
    }
    url = "/v1/workflow-deployments"
    assert access_request(secured.app, "POST", url, payload)[0] == 401
    assert access_request(secured.app, "POST", url, payload, bearer("admin-token"))[0] == 403
    role = secured.roles.create_role(code="runtime-deployer", name="TEST deployer")
    secured.roles.assign_user(role.id, secured.reader_id)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        (
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                "deploy",
                "workflow_deployment",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        ),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    headers = bearer("reader-token")
    status, receipt = access_request(secured.app, "POST", url, payload, headers)
    assert status == 202 and isinstance(receipt, dict), receipt
    assert receipt["state"] == "pending"
    assert access_request(secured.app, "POST", url, payload, headers) == (202, receipt)
    assert access_request(
        secured.app, "GET", "/v1/runtime-commands/" + receipt["id"], headers=headers
    ) == (200, receipt)
    assert (
        access_request(secured.app, "POST", url, {**payload, "environment": "PROD"}, headers)[0]
        == 422
    )
    status, view = access_request(
        secured.app, "GET", url + "/" + receipt["target_id"], headers=headers
    )
    assert status == 200 and isinstance(view, dict)
    assert "artifact" not in view and view["definition_id"] is None
    assert len(repo.outbox()) == 1

    from uuid import UUID

    from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
    from agent_platform_api.role.service import BusinessRoleService

    dispatching = repo.advance(repo.receipt(UUID(receipt["id"])), "dispatching")
    repo.advance(
        dispatching, "succeeded", deployment_id="rest-deployment", definition_id="rest-definition"
    )
    start_body = {
        "deployment_id": receipt["target_id"],
        "source": "api",
        "idempotency_key": "start-api",
    }
    assert (
        access_request(secured.app, "POST", "/v1/business-instances", start_body, headers)[0] == 403
    )
    business_roles = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database))
    business_role = business_roles.create_role(code="runtime-user", name="Runtime user")
    business_roles.assign_user(business_role.id, secured.reader_id)
    secured.store.replace_role_policies(
        PermissionDomain.BUSINESS,
        business_role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                business_role.id,
                PermissionDomain.BUSINESS,
                action,
                "business_resource",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=business.id,
                business_version_id=version.id,
            )
            for action in ("read", "execute")
        ),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    status, started = access_request(
        secured.app, "POST", "/v1/business-instances", start_body, headers
    )
    assert status == 202 and isinstance(started, dict), started
    assert started["state"] == "pending"
    assert access_request(secured.app, "POST", "/v1/business-instances", start_body, headers) == (
        202,
        started,
    )
    status, instance = access_request(
        secured.app, "GET", "/v1/business-instances/" + started["target_id"], headers=headers
    )
    assert status == 200 and isinstance(instance, dict)
    assert instance["version_id"] == str(version.id) and instance["workflow_state"] == "starting"
    assert access_request(
        secured.app, "GET", "/v1/runtime-commands/" + started["id"], headers=headers
    ) == (200, started)
    assert (
        access_request(
            secured.app,
            "POST",
            "/v1/business-instances",
            {**start_body, "source": "conversation"},
            headers,
        )[0]
        == 422
    )
    status, invalid = access_request(
        secured.app,
        "POST",
        "/v1/business-instances",
        {**start_body, "source": "conversation"},
        headers,
    )
    assert status == 422 and isinstance(invalid, dict)
    assert invalid["failure"]["category"] == "non_retryable"
    assert invalid["failure"]["automatic_write_retry"] is False
    dispatching_start = repo.advance(repo.receipt(UUID(started["id"])), "dispatching")
    repo.advance(dispatching_start, "outcome_unknown", error_code="engine_timeout")
    status, uncertain = access_request(
        secured.app, "GET", "/v1/runtime-commands/" + started["id"], headers=headers
    )
    assert status == 200 and isinstance(uncertain, dict)
    assert uncertain["state"] == "outcome_unknown"
    assert uncertain["failure"] == {
        "code": "engine_timeout",
        "category": "reconciliation_needed",
        "recovery": "reconcile",
        "automatic_write_retry": False,
    }
