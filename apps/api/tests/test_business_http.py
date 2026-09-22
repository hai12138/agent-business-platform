from uuid import uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_business_api_requires_explicit_modeling_grant_and_current_human(
    secured: SecuredHttp,
    modeling_database: str,
) -> None:
    secured.app.state.modeling_service = ModelingService(
        PostgresBusinessRepository(modeling_database)
    )
    payload = {"blueprint": {"metadata": {"name": "API business", "purpose": "Real modeling"}}}
    assert access_request(secured.app, "POST", "/v1/businesses", payload)[0] == 401
    assert (
        access_request(
            secured.app,
            "POST",
            "/v1/businesses",
            payload,
            bearer("admin-token"),
        )[0]
        == 403
    )
    role = secured.roles.create_role(code="model-author", name="Model author")
    secured.roles.assign_user(role.id, secured.reader_id)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                action,
                "business_definition",
                DecisionEffect.ALLOW,
            )
            for action in ("create", "read", "update", "propose", "confirm", "bind", "freeze")
        ),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    status, body = access_request(
        secured.app,
        "POST",
        "/v1/businesses",
        payload,
        bearer("reader-token"),
    )
    assert status == 201, body
    assert isinstance(body, dict)
    assert body["owner_id"] == str(secured.reader_id)
    assert body["revision"] == 1
    resource = "/v1/businesses/" + str(body["id"])
    assert access_request(secured.app, "GET", resource, headers=bearer("reader-token"))[0] == 200
    secured.identities.set_platform_user_status(secured.reader_id, LifecycleStatus.DISABLED)
    assert access_request(secured.app, "GET", resource, headers=bearer("reader-token"))[0] == 401
