from uuid import UUID, uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.capability.egress import EgressService
from agent_platform_api.capability.egress import TestEgressRequest as CatalogEgressRequest
from agent_platform_api.main import create_app
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_egress_http_requires_independent_grants_and_tightening_is_immediate(
    secured: SecuredHttp, authority_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PLATFORM_DATABASE_URL", authority_database)
    app = create_app(access_application=secured.access)
    repository = PostgresEgressRepository(authority_database)
    identifier, source = uuid4(), uuid4()
    policy = {
        "id": str(identifier),
        "revision": 1,
        "scope": "platform",
        "environment": "TEST",
        "destinations": [str(source)],
        "classifications": ["Internal"],
    }
    payload = {"expected_revision": None, "policy": policy}
    path = "/v1/data-egress-policies/" + str(identifier)
    headers = bearer("reader-token")
    assert access_request(app, "PUT", path, payload, bearer("admin-token"))[0] == 403
    role = secured.roles.create_role(code="egress-manager", name="Egress manager")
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
                "data_egress_policy",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("read", "update")
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    status, created = access_request(app, "PUT", path, payload, headers)
    assert status == 200 and isinstance(created, dict), created
    request = CatalogEgressRequest(destination_id=source, classifications=("Internal",))
    assert EgressService().decide_test(request, repository.policies()).allowed
    assert repository.events()[0]["actor_id"] == str(secured.reader_id)
    assert access_request(app, "GET", path, headers=headers) == (200, created)
    status, listed = access_request(app, "GET", "/v1/data-egress-policies", headers=headers)
    assert status == 200 and isinstance(listed, list) and len(listed) == 1
    assert UUID(listed[0]["id"]) == identifier
    assert access_request(app, "PUT", path, payload, headers)[0] == 409
    assert (
        access_request(
            app,
            "PUT",
            path,
            {
                "expected_revision": 1,
                "policy": {**policy, "revision": 2, "environment": "PROD"},
            },
            headers,
        )[0]
        == 422  # PROD is no longer a valid environment
    )
    assert (
        access_request(
            app,
            "PUT",
            path,
            {
                "expected_revision": 1,
                "policy": {**policy, "revision": 2, "enabled": False},
            },
            headers,
        )[0]
        == 200
    )
    assert not EgressService().decide_test(request, repository.policies()).allowed
    assert len(repository.events()) == 2
    assert access_request(app, "DELETE", path, headers=headers)[0] == 403
