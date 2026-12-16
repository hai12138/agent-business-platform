from uuid import UUID, uuid4

import pytest
from publication_fixtures import publication_scenario
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.main import create_app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_agent_http_uses_closed_configuration_and_current_independent_grants(
    agent_database: str,
) -> None:
    scenario = publication_scenario(agent_database)
    authority = scenario.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            SyntheticVerifier(),
            authority.authorization,
        )
    )
    app.state.agent_assembly = assembly_service(agent_database, scenario)
    headers = bearer("reader-token")
    config = {
        "name": "Exact capability helper",
        "model_policy": {
            "resource_id": str(uuid4()),
            "version": "test-policy/1",
        },
    }
    assert access_request(app, "POST", "/v1/agents", config)[0] == 401
    assert access_request(app, "POST", "/v1/agents", config, headers)[0] == 403
    grant_agent_authoring(agent_database, scenario)
    for forbidden in (
        "workflow",
        "permission",
        "actor_id",
        "businesses",
        "capabilities",
        "enabled",
    ):
        assert (
            access_request(app, "POST", "/v1/agents", {**config, forbidden: "forged"}, headers)[0]
            == 422
        )
    status, draft = access_request(app, "POST", "/v1/agents", config, headers)
    assert status == 201 and isinstance(draft, dict)
    identifier = str(draft["id"])
    base = "/v1/agents/" + identifier
    assert access_request(app, "GET", base, headers=headers) == (200, draft)
    assert access_request(app, "GET", "/v1/agents", headers=headers) == (200, [draft])
    assert (
        access_request(
            app, "POST", base + "/versions", {"expected_revision": 1, "confirmed": True}, headers
        )[0]
        == 409
    )
    scenario.services.testing.query(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    published = scenario.services.publications.publish(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    body = {
        "expected_revision": 1,
        "configuration": {**config, "publication_ids": [str(published.id)]},
    }
    status, revised = access_request(app, "PUT", base + "/draft", body, headers)
    assert status == 200 and isinstance(revised, dict) and revised["revision"] == 2
    assert access_request(app, "PUT", base + "/draft", body, headers)[0] == 409
    assert (
        access_request(
            app, "POST", base + "/versions", {"expected_revision": 2, "confirmed": False}, headers
        )[0]
        == 422
    )
    status, frozen = access_request(
        app, "POST", base + "/versions", {"expected_revision": 2, "confirmed": True}, headers
    )
    assert status == 201 and isinstance(frozen, dict)
    assert access_request(app, "GET", base + "/versions/" + str(frozen["id"]), headers=headers) == (
        200,
        frozen,
    )
    assert access_request(app, "GET", base + "/versions", headers=headers) == (200, [frozen])
    before = app.state.agent_assembly.repository.get(UUID(identifier))
    snapshot = scenario.access.policy_snapshot()
    policy = next(p for p in snapshot.policies if p.resource_type == "agent_definition")
    scenario.access.replace_role_policies(
        policy.domain,
        policy.role_id,
        (),
        expected_version=snapshot.version,
        actor_id=scenario.subject.id,
    )
    assert access_request(app, "GET", base, headers=headers)[0] == 403
    assert access_request(app, "GET", "/v1/agents", headers=headers) == (200, [])
    assert (
        access_request(app, "PUT", base + "/draft", {**body, "expected_revision": 2}, headers)[0]
        == 403
    )
    assert app.state.agent_assembly.repository.get(UUID(identifier)) == before
    schemas = app.openapi()["components"]["schemas"]
    assert schemas["AgentConfiguration"]["additionalProperties"] is False


def test_agent_delete_and_usages_pass_the_middleware_and_follow_the_update_and_read_grants(
    agent_database: str,
) -> None:
    scenario = publication_scenario(agent_database)
    authority = scenario.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            SyntheticVerifier(),
            authority.authorization,
        )
    )
    service = assembly_service(agent_database, scenario)
    service.repository.usages = lambda agent_id: ()  # type: ignore[method-assign]
    app.state.agent_assembly = service
    from agent_platform_api.agent.domain import AgentConfiguration
    from agent_platform_api.business.domain import ResourceReference

    created = service.repository.create(
        AgentConfiguration(
            name="To delete",
            model_policy=ResourceReference(resource_id=uuid4(), version="test-policy/1"),
        ),
        scenario.subject.id,
        uuid4(),
    )
    base = "/v1/agents/" + str(created.id)
    headers = bearer("reader-token")
    assert access_request(app, "DELETE", base)[0] == 401
    assert access_request(app, "GET", base + "/usages", headers=headers)[0] == 403
    assert access_request(app, "DELETE", base, headers=headers)[0] == 403
    grant_agent_authoring(agent_database, scenario)
    assert access_request(app, "GET", base + "/usages", headers=headers) == (200, [])
    assert access_request(app, "DELETE", base, headers=headers)[0] == 204
    assert access_request(app, "DELETE", base, headers=headers)[0] == 204
    assert access_request(app, "GET", "/v1/agents", headers=headers) == (200, [])
    assert access_request(app, "GET", base, headers=headers)[0] == 200
