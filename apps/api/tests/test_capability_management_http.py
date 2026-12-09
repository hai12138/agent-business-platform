from uuid import UUID, uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_integration_registry import integration_database as integration_database

from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_source_http_requires_independent_grant_and_records_current_actor(
    secured: SecuredHttp,
    integration_database: str,  # noqa: F811
) -> None:
    registry = IntegrationRegistry(PostgresIntegrationRepository(integration_database))
    secured.app.state.integration_registry = registry
    payload = {"name": "Controlled source", "kind": "rest"}
    assert access_request(secured.app, "POST", "/v1/data-sources", payload)[0] == 401
    assert (
        access_request(secured.app, "POST", "/v1/data-sources", payload, bearer("admin-token"))[0]
        == 403
    )
    role = secured.roles.create_role(code="source-manager", name="Source manager")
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
                "data_source",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("create", "read", "update", "disable")
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    status, created = access_request(
        secured.app, "POST", "/v1/data-sources", payload, bearer("reader-token")
    )
    assert status == 201, created
    assert isinstance(created, dict)
    source_id = UUID(created["id"])
    assert registry.events(source_id)[0].actor_id == secured.reader_id
    path = "/v1/data-sources/" + str(source_id)
    assert access_request(secured.app, "GET", path, headers=bearer("reader-token"))[0] == 200
    assert (
        access_request(
            secured.app,
            "POST",
            "/v1/data-sources",
            {**payload, "actor_id": str(secured.admin_id)},
            bearer("reader-token"),
        )[0]
        == 422
    )
    secured.identities.set_platform_user_status(secured.reader_id, LifecycleStatus.DISABLED)
    assert access_request(secured.app, "GET", path, headers=bearer("reader-token"))[0] == 401


def test_source_list_filters_exact_scope_and_binding_cannot_move_between_sources(
    secured: SecuredHttp,
    integration_database: str,  # noqa: F811
) -> None:
    registry = IntegrationRegistry(PostgresIntegrationRepository(integration_database))
    secured.app.state.integration_registry = registry
    source = registry.create_source(
        name="Visible", kind="rest", actor_id=secured.admin_id, trace_id=uuid4()
    )
    hidden = registry.create_source(
        name="Hidden", kind="rest", actor_id=secured.admin_id, trace_id=uuid4()
    )
    headers = bearer("reader-token")
    assert access_request(secured.app, "GET", "/v1/data-sources", headers=headers)[0] == 403
    role = secured.roles.create_role(code="limited-source", name="Limited source")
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
                "data_source",
                DecisionEffect.ALLOW,
                DataScope.EXPLICIT_RESOURCES,
                "TEST",
                (source.id,),
            )
            for action in ("read", "update", "disable")
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    status, result = access_request(secured.app, "GET", "/v1/data-sources", headers=headers)
    assert status == 200 and isinstance(result, list)
    assert [item["id"] for item in result] == [str(source.id)]
    assert (
        access_request(secured.app, "GET", "/v1/data-sources/" + str(hidden.id), headers=headers)[0]
        == 403
    )
    assert not secured.store.list_audits()[-1].allowed
    path = "/v1/data-sources/" + str(source.id)
    binding = {
        "id": str(uuid4()),
        "source_id": str(source.id),
        "kind": "rest",
        "revision": 1,
        "environment": "TEST",
        "origin": "http://127.0.0.1:18999",
        "path": "/query",
        "approved_addresses": ["127.0.0.1"],
    }
    assert access_request(secured.app, "POST", path + "/bindings", binding, headers)[0] == 201
    assert (
        access_request(
            secured.app,
            "POST",
            path + "/bindings",
            {
                **binding,
                "id": str(uuid4()),
                "environment": "PROD",
                "origin": "https://provider.example.test",
            },
            headers,
        )[0]
        == 422  # PROD is no longer a valid environment
    )
    assert (
        access_request(
            secured.app,
            "POST",
            path + "/bindings",
            {**binding, "revision": 2, "source_id": str(hidden.id)},
            headers,
        )[0]
        == 409
    )
    assert (
        access_request(
            secured.app,
            "POST",
            path + "/bindings",
            {**binding, "revision": 2, "password": "never-persist-this"},
            headers,
        )[0]
        == 422
    )
    assert len(registry.bindings(source.id)) == 1
    assert access_request(secured.app, "GET", path + "/bindings", headers=headers)[0] == 200
    assert (
        access_request(secured.app, "POST", path + "/disable", {"expected_revision": 1}, headers)[0]
        == 200
    )
    assert not registry.source(source.id).enabled and len(registry.bindings(source.id)) == 1
    assert (
        access_request(
            secured.app, "POST", path + "/bindings", {**binding, "revision": 2}, headers
        )[0]
        == 409
    )
