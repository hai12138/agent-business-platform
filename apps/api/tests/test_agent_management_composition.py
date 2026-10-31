"""Production management graph with persistent TEST facts and no admitted model/worker."""

from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest
from publication_fixtures import publication_scenario
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_agent_runtime_evidence import (
    agent_runtime_evidence_database as agent_runtime_evidence_database,
)
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api import main
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.persistence.agent_availability_migrations import (
    AgentAvailabilityMigrationRunner,
)
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_production_management_reads_current_facts_but_cannot_manufacture_runtime_admission(
    agent_runtime_evidence_database: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dsn = agent_runtime_evidence_database
    source = publication_scenario(dsn, environment="TEST")
    owner = source.subject
    source.services.testing.query(source.candidate.id, subject=owner, trace_id=uuid4())
    publication = source.services.publications.publish(
        source.candidate.id,
        subject=owner,
        trace_id=uuid4(),
    )
    grant_agent_authoring(dsn, source)
    assembly = assembly_service(dsn, source)
    agent = assembly.create(
        AgentConfiguration(
            name="Unadmitted model",
            instruction="Read the explicit capability only.",
            publication_ids=(publication.id,),
            model_policy=ResourceReference(resource_id=uuid4(), version="unadmitted/1"),
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    frozen = assembly.freeze(agent.id, agent.revision, subject=owner, trace_id=uuid4())
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    role = roles.create_role(code="management-test", name="Explicit management TEST")
    roles.assign_user(role.id, owner.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("read", "test", "deploy", "disable")
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=owner.id,
    )
    authority = source.services.publications.authority
    access = AccessApplication(
        authority.repository,
        authority.directory,
        SyntheticVerifier(),
        authority.authorization,
        environment="TEST",
    )
    monkeypatch.setenv("PLATFORM_DATABASE_URL", dsn)
    monkeypatch.delenv("PLATFORM_CAPABILITY_RUNTIME", raising=False)
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: access)
    default = main.create_production_app()
    assert not hasattr(default.state, "agent_runtime_services")
    application = main.create_production_app(agent_runtime_management_enabled=True)
    services = application.state.agent_runtime_services
    assert application.state.agent_entry is services.entry
    assert application.state.conversation_service is services.conversations
    assert application.state.conversation_turns is services.turns
    assert services.entry.availability is services.availability
    assert services.conversations.entry is services.entry
    assert not hasattr(application.state, "gateway_forward_verifier")
    config = application.state.agent_runtime_administration.configure(
        agent.id,
        frozen.id,
        0,
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web",),
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    runner = AgentAvailabilityMigrationRunner(dsn)
    runner.up()
    try:
        base = f"/v1/agent-runtime-configurations/{config.id}"
        headers = bearer("reader-token")
        assert access_request(application, "GET", base + "/availability", headers=headers) == (
            200,
            None,
        )
        assert access_request(application, "GET", "/v1/agent-runtime-entries", headers=headers) == (
            200,
            [],
        )
        assert access_request(application, "GET", base + "/availability")[0] == 401
        key = "no-model-no-claim"
        payload = {
            "expected_configuration_revision": config.revision,
            "channel": "web",
            "user_input": "Read my work",
            "idempotency_key": key,
        }
        for _ in range(2):
            status, body = access_request(application, "POST", base + "/tests", payload, headers)
            assert status == 409 and isinstance(body, dict)
            assert body["code"] == "agent_model_policy_unresolved"
        assert services.testing.repository.existing(config.id, owner.id, key) is None
        status, _ = access_request(
            application,
            "POST",
            base + "/deploy",
            {
                "expected_configuration_revision": config.revision,
                "expected_availability_revision": 0,
                "result_id": str(uuid4()),
            },
            headers,
        )
        assert status == 404
        assert services.availability.repository.find(config.id) is None
        assert services.availability.repository.events(config.id) == ()
        with psycopg.connect(dsn) as connection:
            for table in (
                "runtime_test_claims",
                "runtime_test_attempts",
                "runtime_test_results",
                "runtime_availability",
                "runtime_availability_outbox",
            ):
                from psycopg import sql

                assert connection.execute(
                    sql.SQL("SELECT count(*) FROM platform_agent.{}").format(sql.Identifier(table))
                ).fetchone() == (0,)
        snapshot = source.access.policy_snapshot()
        source.access.replace_role_policies(
            PermissionDomain.PLATFORM,
            role.id,
            tuple(
                replace(p, id=uuid4())
                for p in snapshot.policies
                if p.role_id == role.id and p.action != "read"
            ),
            expected_version=snapshot.version,
            actor_id=owner.id,
        )
        assert access_request(application, "GET", base + "/availability", headers=headers)[0] == 403
        assert assembly.repository.version(agent.id, frozen.id) == frozen
    finally:
        runner.down()
