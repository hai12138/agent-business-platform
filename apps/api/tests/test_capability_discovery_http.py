import json
from uuid import UUID, uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_discovery import discovery_database as discovery_database
from test_integration_registry import integration_database as integration_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.capability.domain import CapabilityState
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.main import create_app
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_authenticated_openapi_discovery_only_creates_deduplicated_detected_candidates(
    secured: SecuredHttp,
    discovery_database: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PLATFORM_DATABASE_URL", discovery_database)
    app = create_app(access_application=secured.access)
    sources = IntegrationRegistry(PostgresIntegrationRepository(discovery_database))
    registry = CapabilityRegistry(PostgresCapabilityRepository(discovery_database))
    source = sources.create_source(
        name="Documentation", kind="rest", actor_id=secured.admin_id, trace_id=uuid4()
    )
    path = "/v1/data-sources/" + str(source.id) + "/discovery"
    body = {
        "document": {
            "openapi": "3.0.3",
            "info": {"description": "private-specimen-not-for-storage"},
            "paths": {
                "/inventory": {"get": {"operationId": "readInventory"}},
                "/effects": {"post": {"operationId": "applyEffect"}},
            },
        }
    }
    headers = bearer("reader-token")
    assert access_request(app, "POST", path + "/openapi", body, headers)[0] == 403
    assert registry.list() == ()
    role = secured.roles.create_role(code="discoverer", name="Discoverer")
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
                resource,
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action, resource in (
                ("discover", "data_source"),
                ("read", "data_source"),
                ("create", "enterprise_capability"),
            )
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    status, result = access_request(app, "POST", path + "/openapi", body, headers)
    assert status == 200 and isinstance(result, dict), result
    assert result["actor_id"] == str(secured.reader_id)
    assert len(result["candidates"]) == 2
    assert "private-specimen-not-for-storage" not in json.dumps(result)
    assert access_request(app, "POST", path + "/openapi", body, headers) == (200, result)
    assert access_request(app, "GET", path, headers=headers) == (200, [result])
    for candidate in result["candidates"]:
        value = registry.get(UUID(candidate["capability_id"]))
        assert value.state is CapabilityState.DETECTED and value.contract is None
    assert (
        access_request(
            app,
            "POST",
            path + "/openapi",
            {
                "document": {
                    "openapi": "3.0.3",
                    "paths": {"/external": {"$ref": "https://not-fetched.example.test/spec"}},
                }
            },
            headers,
        )[0]
        == 409
    )
    assert len(registry.list()) == 2
