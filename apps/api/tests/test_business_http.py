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
    assert (
        access_request(
            secured.app,
            "GET",
            resource + "/resources/business_role",
            headers=bearer("reader-token"),
        )[0]
        == 200
    )
    secured.identities.set_platform_user_status(secured.reader_id, LifecycleStatus.DISABLED)
    assert access_request(secured.app, "GET", resource, headers=bearer("reader-token"))[0] == 401


def test_business_http_scopes_nested_proposals_and_rejects_invalid_commands(
    secured: SecuredHttp,
    modeling_database: str,
) -> None:
    from agent_platform_api.authorization.domain import DataScope
    from agent_platform_api.business.domain import Blueprint, Metadata

    service = ModelingService(PostgresBusinessRepository(modeling_database))
    secured.app.state.modeling_service = service
    role = secured.roles.create_role(code="scoped-modeler", name="Scoped modeler")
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
                scope=DataScope.ALL if action == "create" else DataScope.SELF_OWNED,
            )
            for action in ("create", "read", "update", "propose", "confirm", "bind", "freeze")
        ),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    owned = service.create(
        Blueprint(metadata=Metadata(name="Mine", purpose="Self scope")),
        actor_id=secured.reader_id,
        trace_id=uuid4(),
    )
    other = service.create(
        Blueprint(metadata=Metadata(name="Hidden", purpose="Other owner")),
        actor_id=secured.admin_id,
        trace_id=uuid4(),
    )
    base = "/v1/businesses/" + str(owned.id)
    headers = bearer("reader-token")
    assert (
        access_request(secured.app, "GET", "/v1/businesses/" + str(other.id), headers=headers)[0]
        == 403
    )
    status, listed = access_request(secured.app, "GET", "/v1/businesses", headers=headers)
    assert status == 200 and isinstance(listed, list)
    assert [item["id"] for item in listed] == [str(owned.id)]
    status, pending = access_request(
        secured.app,
        "POST",
        base + "/proposals",
        {
            "expected_revision": 1,
            "interview": {
                "statement": "Rename",
                "operations": [
                    {
                        "kind": "set_metadata",
                        "value": {"name": "Revised", "purpose": "Explicit change"},
                    },
                ],
            },
        },
        headers,
    )
    assert status == 201 and isinstance(pending, dict)
    another = service.create(
        Blueprint(metadata=Metadata(name="Also mine", purpose="Parent boundary")),
        actor_id=secured.reader_id,
        trace_id=uuid4(),
    )
    assert (
        access_request(
            secured.app,
            "GET",
            "/v1/businesses/" + str(another.id) + "/proposals/" + str(pending["id"]),
            headers=headers,
        )[0]
        == 404
    )
    assert access_request(secured.app, "GET", base + "/proposals", headers=headers)[0] == 200
    assert (
        access_request(
            secured.app,
            "POST",
            base + "/proposals/" + str(pending["id"]) + "/reject",
            headers=headers,
        )[0]
        == 200
    )
    assert (
        access_request(
            secured.app,
            "POST",
            base + "/proposals/" + str(pending["id"]) + "/confirm",
            {"expected_revision": 1},
            headers,
        )[0]
        == 422
    )
    assert (
        access_request(
            secured.app,
            "POST",
            base + "/proposals",
            {
                "expected_revision": 1,
                "interview": {
                    "statement": "Invalid field",
                    "operations": [
                        {
                            "kind": "set_rules",
                            "value": [
                                {
                                    "id": str(uuid4()),
                                    "name": "Orphan",
                                    "group": "entry",
                                    "conditions": [
                                        {"field_id": str(uuid4()), "operator": "present"}
                                    ],
                                    "decision": "accept",
                                }
                            ],
                        },
                    ],
                },
            },
            headers,
        )[0]
        == 422
    )
    assert service.get(owned.id).revision == 1
    assert (
        access_request(secured.app, "POST", base + "/versions", {"expected_revision": 1}, headers)[
            0
        ]
        == 422
    )
    assert access_request(secured.app, "POST", base + "/publish", {}, headers)[0] == 403
