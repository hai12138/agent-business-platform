from uuid import uuid4

import pytest
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import AssemblyIntegrityScenario
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.entry import AgentRuntimeAdministration
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.main import create_app
from agent_platform_api.persistence.agent_entry_repository import PostgresAgentEntryRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_runtime_configuration_http_rejects_client_evidence_and_rechecks_grants(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario
) -> None:
    scenario = assembled_agent
    source = scenario.source
    authority = scenario.service.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        )
    )
    app.state.agent_runtime_administration = AgentRuntimeAdministration(
        PostgresAgentEntryRepository(entry_database),
        scenario.service.repository,
        authority,
        PostgresBusinessRoleRepository(entry_database),
    )
    url = f"/v1/agents/{scenario.draft.id}/versions/{scenario.frozen.id}/runtime-configuration"
    headers = bearer("reader-token")
    body = {
        "expected_revision": 0,
        "policy": {
            "access": {"kind": "users", "user_ids": [str(source.subject.id)]},
            "test_audience_user_ids": [str(source.subject.id)],
            "channels": ["web"],
        },
    }
    assert access_request(app, "PUT", url, body)[0] == 401
    assert access_request(app, "PUT", url, body, headers)[0] == 403
    roles = PlatformRoleService(PostgresPlatformRoleRepository(entry_database))
    manager = roles.create_role(code="http-runtime-manager", name="Explicit TEST manager")
    roles.assign_user(manager.id, source.subject.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        manager.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                manager.id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("read", "deploy")
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=source.subject.id,
    )
    status, config = access_request(app, "PUT", url, body, headers)
    assert status == 200 and isinstance(config, dict)
    identifier = config["id"]
    assert config["agent_version_id"] == str(scenario.frozen.id) and config["revision"] == 1
    for forbidden in ("passed", "enabled", "test_evidence_id", "actor_id", "environment"):
        assert access_request(app, "PUT", url, {**body, forbidden: "forged"}, headers)[0] == 422
    assert access_request(app, "PUT", url, body, headers)[0] == 409
    assert access_request(
        app, "GET", f"/v1/agent-runtime-configurations/{identifier}", headers=headers
    ) == (200, config)
    assert access_request(
        app, "GET", f"/v1/agent-runtime-configurations/{identifier}/revisions", headers=headers
    ) == (200, [config])
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        manager.id,
        (),
        expected_version=source.access.policy_snapshot().version,
        actor_id=source.subject.id,
    )
    assert (
        access_request(
            app, "GET", f"/v1/agent-runtime-configurations/{identifier}", headers=headers
        )[0]
        == 403
    )
    assert access_request(app, "PUT", url, {**body, "expected_revision": 1}, headers)[0] == 403
    schemas = app.openapi()["components"]["schemas"]
    assert schemas["ConfigureAgentRuntime"]["additionalProperties"] is False
    assert schemas["AgentEntryPolicy"]["additionalProperties"] is False
    assert "passed" not in schemas["ConfigureAgentRuntime"]["properties"]
