"""Agent TEST evidence requires actual pinned Gateway delivery, not an uploaded receipt."""

import secrets
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from agent_platform_api.agent.entry import AgentEntryService
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.agent.invocations import AgentInvocationService
from agent_platform_api.agent.model_policy import (
    AgentTestModelBinding,
    AgentTestModelPolicies,
)
from agent_platform_api.agent.publication import QueryInput
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.runtime_evidence import AgentRuntimeTesting
from agent_platform_api.agent.runtime_evidence_domain import (
    AgentRuntimeTestClaim,
    AgentRuntimeTestRequest,
)
from agent_platform_api.agent.runtime_evidence_worker import AgentRuntimeTestWorker
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.main import create_app
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.agent_runtime_evidence_repository import (
    PostgresAgentRuntimeEvidenceRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from agent_platform_api.runtime.query_models import InstancePage
from fastapi import Request, Response
from test_access_http import SyntheticVerifier
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocations import (
    agent_invocation_database as agent_invocation_database,
)
from test_agent_router_security import RecordingIntent, RouterScenario, make_router_scenario
from test_agent_runtime_evidence import (
    agent_runtime_evidence_database as agent_runtime_evidence_database,
)
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_platform_integration import (
    http_json,
    live_gateway_for_capability,
    live_platform,
)
from test_platform_integration import (
    installed_forwarding_gateway as installed_forwarding_gateway,
)
from test_runtime_postgres import runtime_database as runtime_database

pytestmark = pytest.mark.integration


@dataclass(frozen=True)
class LiveAgentRuntimeTest:
    scenario: RouterScenario
    model: RecordingIntent
    policies: AgentTestModelPolicies
    testing: AgentRuntimeTesting
    claim: AgentRuntimeTestClaim
    worker: AgentRuntimeTestWorker
    gateway_endpoint: str
    forwarded: list[tuple[str, str, str, int]]


@pytest.fixture
def live_agent_runtime_test(
    agent_runtime_evidence_database: str,
    entry_authority: EntryAuthorityScenario,
    installed_forwarding_gateway: Path,
    tmp_path: Path,
) -> Iterator[LiveAgentRuntimeTest]:
    scenario = make_router_scenario(
        agent_runtime_evidence_database,
        entry_authority,
        entry_authority.assembly.frozen,
    )
    source = entry_authority.assembly.source
    owner, version = source.other, entry_authority.assembly.frozen
    configuration = entry_authority.administration.repository.get(
        scenario.conversation.configuration_id
    )
    policy = version.configuration.model_policy
    assert policy is not None
    model = RecordingIntent()
    policies = AgentTestModelPolicies(
        (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
    )
    evidence_repository = PostgresAgentRuntimeEvidenceRepository(agent_runtime_evidence_database)
    testing = AgentRuntimeTesting(
        evidence_repository,
        entry_authority.entry,
        scenario.queries.publications,
        policies,
    )
    claim = testing.request(
        configuration.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configuration.revision,
            channel="web",
            user_input="Show my current work",
            idempotency_key="actual-query-gateway-agent-test",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    turns = ConversationTurns(
        PostgresTurnRepository(agent_runtime_evidence_database), scenario.conversations
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(agent_runtime_evidence_database),
        turns,
        AgentRouter(
            scenario.conversations,
            scenario.queries,
            policies.resolve(
                policy,
                pool="agent_runtime",
                task="intent_classification",
                environment="TEST",
            ),
        ),
        model_evidence="test_adapter",
    )
    invocations = AgentInvocationService(
        PostgresAgentInvocationRepository(agent_runtime_evidence_database),
        routing,
        scenario.queries,
    )
    authority = entry_authority.assembly.service.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            SyntheticVerifier(),
            authority.authorization,
        )
    )
    context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
    assert context_key != forward_key
    app.state.agent_invocations = invocations
    app.state.gateway_forward_verifier = GatewayForwardVerifier(forward_key)
    forwarded: list[tuple[str, str, str, int]] = []

    @app.middleware("http")
    async def observe_public_callback(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if request.method == "POST" and request.url.path == "/internal/agent-invocations/execute":
            forwarded.append(
                (
                    request.headers.get("x-platform-execution-id", ""),
                    request.headers.get("x-platform-trace-id", ""),
                    request.headers.get("x-platform-invocation-mode", ""),
                    response.status_code,
                )
            )
        return response

    with (
        live_platform(app) as platform_endpoint,
        live_gateway_for_capability(
            installed_forwarding_gateway,
            tmp_path,
            platform_endpoint,
            context_key,
            forward_key,
            version.capabilities[0],
            "query",
        ) as gateway_endpoint,
    ):
        worker = AgentRuntimeTestWorker(testing, invocations, gateway_endpoint, context_key)
        yield LiveAgentRuntimeTest(
            scenario, model, policies, testing, claim, worker, gateway_endpoint, forwarded
        )


def test_agent_test_worker_records_actual_query_gateway_evidence_without_enabling_runtime(
    live_agent_runtime_test: LiveAgentRuntimeTest,
) -> None:
    live = live_agent_runtime_test
    scenario, worker, claim = live.scenario, live.worker, live.claim
    entry_authority, model = scenario.authority, live.model
    owner, version = entry_authority.assembly.source.other, entry_authority.assembly.frozen
    configuration = entry_authority.administration.repository.get(claim.configuration_id)
    evidence_repository, invocations = live.testing.repository, worker.invocations
    routing, forwarded = invocations.routing, live.forwarded
    gateway_endpoint = live.gateway_endpoint
    runtime = scenario.queries.queries.human.runtime
    original_facts = (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    )
    assert model.contexts == []

    result = worker.run(claim.id)

    assert result.state == "passed" and result.claim_id == claim.id
    assert result.claim_hash == claim.integrity_hash
    assert result.model_evidence_hash == claim.model_evidence_hash
    assert result.coverage.kind == "selected_query"
    assert result.coverage.capability == version.capabilities[0]
    assert result.coverage.channel == "web"
    assert result.gateway_version == "1.1.0"
    assert (
        result.gateway_payload_sha256
        == "fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05"
    )
    attempt = evidence_repository.attempt(claim.id)
    assert attempt is not None and attempt.claim_id == claim.id
    assert (attempt.conversation_id, attempt.turn_id) == (
        result.conversation_id,
        result.turn_id,
    )
    assert result.conversation_id != scenario.conversation.id
    conversation = scenario.conversations.get(
        result.conversation_id, subject=owner, trace_id=uuid4()
    )
    assert conversation.mode == "candidate_test" and conversation.owner_id == owner.id
    assert (conversation.entry_revision, conversation.entry_digest) == (
        configuration.revision,
        configuration.digest,
    )
    response = routing.get(result.conversation_id, result.turn_id, subject=owner, trace_id=uuid4())
    assert response.id == result.response_id
    invocation = invocations.repository.get(result.invocation_id)
    assert (
        invocation.conversation_id,
        invocation.turn_id,
        invocation.response_id,
    ) == (result.conversation_id, result.turn_id, result.response_id)
    receipt = invocations.receipt(invocation.id, subject=owner, trace_id=uuid4())
    assert (result.execution_id, result.receipt_ref) == (
        receipt.execution_id,
        receipt.result_ref,
    )
    assert isinstance(receipt.result.data, InstancePage) and receipt.result.data.items == ()
    assert result.receipt_hash == snapshot_hash(receipt.model_dump(mode="json"))
    assert forwarded == [(str(invocation.execution_id), str(invocation.trace_id), "query", 200)]
    assert len(model.contexts) == 1
    assert model.contexts[0].layers[5].text == claim.user_input
    assert evidence_repository.result(claim.id) == result
    events = evidence_repository.events(claim.id)
    assert events[-1].operation == "runtime.test_passed"
    assert worker.run(claim.id) == result
    assert evidence_repository.events(claim.id) == events
    assert len(model.contexts) == len(forwarded) == 1
    assert http_json(gateway_endpoint + "/health")["active_executions"] == 0
    with pytest.raises(AccessDeniedError):
        entry_authority.entry.require_entry(
            configuration.id, "web", subject=owner, trace_id=uuid4()
        )
    assert (
        runtime.list_instances(),
        runtime.pending_commands(),
        runtime.outbox(),
    ) == original_facts
    assert evidence_repository.claim(claim.id) == claim
    assert entry_authority.administration.repository.get(configuration.id) == configuration


def test_actual_agent_test_requires_explicit_deploy_without_delegating_tester_grants(
    agent_runtime_evidence_database: str, live_agent_runtime_test: LiveAgentRuntimeTest
) -> None:
    from agent_platform_api.agent.availability import AgentRuntimeAvailability
    from agent_platform_api.agent.availability_domain import AgentRuntimeDeployRequest
    from agent_platform_api.persistence.agent_availability_migrations import (
        AgentAvailabilityMigrationRunner,
    )
    from agent_platform_api.persistence.agent_availability_repository import (
        PostgresAgentAvailabilityRepository,
    )

    live = live_agent_runtime_test
    authority = live.scenario.authority
    source, claim = authority.assembly.source, live.claim
    audience, deployer = source.other, source.subject
    configuration = authority.administration.repository.get(claim.configuration_id)
    result = live.worker.run(claim.id)
    receipt = live.worker.invocations.repository.receipt(result.invocation_id)
    assert receipt is not None
    assert live.forwarded == [(str(receipt.execution_id), str(receipt.trace_id), "query", 200)]
    assert result.state == "passed" and result.coverage.kind == "selected_query"
    evidence_events = live.testing.repository.events(claim.id)
    # Historical passing evidence survives revocation, but its tester grants cannot be
    # used by deployment or an ordinary audience request.
    assignment = next(
        assignment
        for assignment in authority.platform_roles.list_user_assignments(audience.id)
        if assignment.role_id == authority.manager_id
    )
    authority.platform_roles.revoke_assignment(authority.manager_id, assignment.id)
    business_assignment = next(
        assignment
        for assignment in authority.business_roles.list_user_assignments(audience.id)
        if assignment.role_id == source.role_id
    )
    authority.business_roles.revoke_assignment(source.role_id, business_assignment.id)
    policies_before = source.access.policy_snapshot()
    platform_assignments = authority.platform_roles.list_user_assignments(audience.id)
    business_assignments = authority.business_roles.list_user_assignments(audience.id)
    runner = AgentAvailabilityMigrationRunner(agent_runtime_evidence_database)
    runner.up()
    try:
        repository = PostgresAgentAvailabilityRepository(agent_runtime_evidence_database)
        availability = AgentRuntimeAvailability(
            repository,
            authority.administration,
            live.testing.repository,
            live.worker.invocations.repository,
            live.scenario.queries.publications,
            live.policies,
        )
        entry = AgentEntryService(authority.administration, availability)
        with pytest.raises(AccessDeniedError):
            entry.require_entry(configuration.id, "web", subject=audience, trace_id=uuid4())
        request = AgentRuntimeDeployRequest(
            expected_configuration_revision=configuration.revision,
            expected_availability_revision=0,
            result_id=result.id,
        )
        with pytest.raises(AccessDeniedError):
            availability.deploy(configuration.id, request, subject=audience, trace_id=uuid4())
        assert repository.find(configuration.id) is None

        deployed = availability.deploy(
            configuration.id, request, subject=deployer, trace_id=uuid4()
        )

        assert deployed.enabled and deployed.environment == "TEST" and deployed.revision == 1
        assert (deployed.configuration_id, deployed.configuration_revision) == (
            configuration.id,
            configuration.revision,
        )
        assert deployed.configuration_digest == configuration.digest
        assert (deployed.result_id, deployed.result_hash) == (result.id, result.integrity_hash)
        assert repository.find(configuration.id) == deployed
        assert repository.history(configuration.id) == (deployed,)
        events = repository.events(configuration.id)
        assert len(events) == 1 and events[0].operation == "runtime.deployed"
        admitted = entry.require_entry(configuration.id, "web", subject=audience, trace_id=uuid4())
        assert admitted.mode == "runtime" and admitted.subject == audience
        assert admitted.configuration == configuration
        with pytest.raises(AccessDeniedError):
            entry.require_test_entry(configuration.id, "web", subject=audience, trace_id=uuid4())
        with pytest.raises(AccessDeniedError):
            live.scenario.queries.query(
                authority.assembly.publication.id,
                QueryInput(),
                subject=audience,
                trace_id=uuid4(),
            )
        assert source.access.policy_snapshot() == policies_before
        assert authority.platform_roles.list_user_assignments(audience.id) == platform_assignments
        assert authority.business_roles.list_user_assignments(audience.id) == business_assignments
        assert live.testing.repository.result(claim.id) == result
        assert live.testing.repository.events(claim.id) == evidence_events
        assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
        assert len(live.model.contexts) == len(live.forwarded) == 1
        assert authority.administration.repository.get(configuration.id) == configuration
    finally:
        runner.down()


def test_independent_disable_closes_broken_runtime_and_retains_evidence_and_history(
    agent_runtime_evidence_database: str, live_agent_runtime_test: LiveAgentRuntimeTest
) -> None:
    from agent_platform_api.agent.availability import AgentRuntimeAvailability
    from agent_platform_api.agent.availability_domain import (
        AgentRuntimeDeployRequest,
        AgentRuntimeDisableRequest,
    )
    from agent_platform_api.persistence.agent_availability_migrations import (
        AgentAvailabilityMigrationRunner,
    )
    from agent_platform_api.persistence.agent_availability_repository import (
        PostgresAgentAvailabilityRepository,
    )

    live = live_agent_runtime_test
    authority, claim = live.scenario.authority, live.claim
    source = authority.assembly.source
    actor = source.other
    configuration = authority.administration.repository.get(claim.configuration_id)
    result = live.worker.run(claim.id)
    evidence_events = live.testing.repository.events(claim.id)
    receipt = live.worker.invocations.repository.receipt(result.invocation_id)
    assert receipt is not None and len(live.forwarded) == 1
    runner = AgentAvailabilityMigrationRunner(agent_runtime_evidence_database)
    runner.up()
    try:
        repository = PostgresAgentAvailabilityRepository(agent_runtime_evidence_database)
        availability = AgentRuntimeAvailability(
            repository,
            authority.administration,
            live.testing.repository,
            live.worker.invocations.repository,
            live.scenario.queries.publications,
            live.policies,
        )
        deployed = availability.deploy(
            configuration.id,
            AgentRuntimeDeployRequest(
                expected_configuration_revision=configuration.revision,
                expected_availability_revision=0,
                result_id=result.id,
            ),
            subject=source.subject,
            trace_id=uuid4(),
        )
        deployed_events = repository.events(configuration.id)
        assert (
            AgentEntryService(authority.administration, availability)
            .require_entry(configuration.id, "web", subject=actor, trace_id=uuid4())
            .mode
            == "runtime"
        )
        disabled_publication = live.scenario.queries.publications.disable(
            authority.assembly.publication.id, subject=source.subject, trace_id=uuid4()
        )
        assert not disabled_publication.enabled
        unavailable = AgentRuntimeAvailability(
            repository,
            authority.administration,
            live.testing.repository,
            live.worker.invocations.repository,
            live.scenario.queries.publications,
            AgentTestModelPolicies(()),
        )
        entry = AgentEntryService(authority.administration, unavailable)
        with pytest.raises(AgentError, match="agent_model_policy_unresolved"):
            entry.require_entry(configuration.id, "web", subject=actor, trace_id=uuid4())
        # Retain only deploy first: that authority must never imply permission to disable.
        source.access.replace_role_policies(
            PermissionDomain.PLATFORM,
            authority.manager_id,
            (
                PermissionPolicy(
                    uuid4(),
                    authority.manager_id,
                    PermissionDomain.PLATFORM,
                    "deploy",
                    "agent_test_runtime",
                    DecisionEffect.ALLOW,
                    environment="TEST",
                ),
            ),
            expected_version=source.access.policy_snapshot().version,
            actor_id=source.subject.id,
        )
        request = AgentRuntimeDisableRequest(expected_availability_revision=deployed.revision)
        with pytest.raises(AccessDeniedError):
            unavailable.disable(configuration.id, request, subject=actor, trace_id=uuid4())
        assert repository.find(configuration.id) == deployed
        assert repository.events(configuration.id) == deployed_events
        # Independent disable is sufficient even without deploy/test or resolved dependencies.
        source.access.replace_role_policies(
            PermissionDomain.PLATFORM,
            authority.manager_id,
            (
                PermissionPolicy(
                    uuid4(),
                    authority.manager_id,
                    PermissionDomain.PLATFORM,
                    "disable",
                    "agent_test_runtime",
                    DecisionEffect.ALLOW,
                    environment="TEST",
                ),
            ),
            expected_version=source.access.policy_snapshot().version,
            actor_id=source.subject.id,
        )
        with pytest.raises(AgentError, match="agent_availability_revision_conflict"):
            unavailable.disable(
                configuration.id,
                AgentRuntimeDisableRequest(expected_availability_revision=deployed.revision + 1),
                subject=actor,
                trace_id=uuid4(),
            )
        assert repository.find(configuration.id) == deployed
        assert repository.events(configuration.id) == deployed_events

        disabled = unavailable.disable(configuration.id, request, subject=actor, trace_id=uuid4())

        assert not disabled.enabled and disabled.revision == deployed.revision + 1
        assert disabled.actor_id == actor.id
        assert (
            disabled.claim_id,
            disabled.claim_hash,
            disabled.result_id,
            disabled.result_hash,
        ) == (deployed.claim_id, deployed.claim_hash, deployed.result_id, deployed.result_hash)
        assert disabled.capabilities == deployed.capabilities
        assert repository.find(configuration.id) == disabled
        assert repository.history(configuration.id) == (deployed, disabled)
        events = repository.events(configuration.id)
        assert events[:-1] == deployed_events
        assert events[-1].operation == "runtime.disabled" and events[-1].actor_id == actor.id
        with pytest.raises(AccessDeniedError):
            entry.require_entry(configuration.id, "web", subject=actor, trace_id=uuid4())
        assert live.testing.repository.claim(claim.id) == claim
        assert live.testing.repository.result(claim.id) == result
        assert live.testing.repository.events(claim.id) == evidence_events
        assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
        assert (
            live.scenario.queries.publications.repository.publication(disabled_publication.id)
            == disabled_publication
        )
        assert authority.administration.repository.get(configuration.id) == configuration
        assert len(live.model.contexts) == len(live.forwarded) == 1
    finally:
        runner.down()


def test_availability_migration_roundtrip_and_unknown_reference_rollback_preserve_sources(
    agent_runtime_evidence_database: str, live_agent_runtime_test: LiveAgentRuntimeTest
) -> None:
    from agent_platform_api.agent.availability import AgentRuntimeAvailability
    from agent_platform_api.agent.availability_domain import AgentRuntimeDeployRequest
    from agent_platform_api.persistence.agent_availability_migrations import (
        AgentAvailabilityMigrationRunner,
    )
    from agent_platform_api.persistence.agent_availability_repository import (
        PostgresAgentAvailabilityRepository,
    )

    live = live_agent_runtime_test
    authority, claim = live.scenario.authority, live.claim
    configuration = authority.administration.repository.get(claim.configuration_id)
    configuration_history = authority.administration.repository.history(configuration.id)
    result = live.worker.run(claim.id)
    evidence_events = live.testing.repository.events(claim.id)
    receipt = live.worker.invocations.repository.receipt(result.invocation_id)
    assert receipt is not None and len(live.forwarded) == 1
    runner = AgentAvailabilityMigrationRunner(agent_runtime_evidence_database)
    repository = PostgresAgentAvailabilityRepository(agent_runtime_evidence_database)
    assert not runner.is_applied()
    runner.up()
    try:
        runner.up()
        assert runner.is_applied()
        assert repository.find(configuration.id) is None
        runner.down()
        assert not runner.is_applied()
        assert live.testing.repository.claim(claim.id) == claim
        assert live.testing.repository.result(claim.id) == result
        assert live.testing.repository.events(claim.id) == evidence_events
        assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
        assert authority.administration.repository.get(configuration.id) == configuration
        runner.up()
        assert runner.is_applied()
        assert repository.find(configuration.id) is None
        availability = AgentRuntimeAvailability(
            repository,
            authority.administration,
            live.testing.repository,
            live.worker.invocations.repository,
            live.scenario.queries.publications,
            live.policies,
        )
        deployed = availability.deploy(
            configuration.id,
            AgentRuntimeDeployRequest(
                expected_configuration_revision=configuration.revision,
                expected_availability_revision=0,
                result_id=result.id,
            ),
            subject=authority.assembly.source.subject,
            trace_id=uuid4(),
        )
        events = repository.events(configuration.id)
        with psycopg.connect(agent_runtime_evidence_database) as connection:
            connection.execute(
                "CREATE TABLE platform_business.agent_availability_rollback_probe "
                "(configuration_id uuid REFERENCES "
                "platform_agent.runtime_availability(configuration_id))"
            )
            connection.execute(
                "INSERT INTO platform_business.agent_availability_rollback_probe "
                "(configuration_id) VALUES (%s)",
                (configuration.id,),
            )
        try:
            with pytest.raises(psycopg.errors.DependentObjectsStillExist):
                runner.down()
            assert runner.is_applied()
            assert repository.find(configuration.id) == deployed
            assert repository.history(configuration.id) == (deployed,)
            assert repository.events(configuration.id) == events
            assert live.testing.repository.claim(claim.id) == claim
            assert live.testing.repository.result(claim.id) == result
            assert live.testing.repository.events(claim.id) == evidence_events
            assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
            assert authority.administration.repository.get(configuration.id) == configuration
            assert (
                authority.administration.repository.history(configuration.id)
                == configuration_history
            )
            assert (
                AgentEntryService(authority.administration, availability)
                .require_entry(
                    configuration.id,
                    "web",
                    subject=authority.assembly.source.other,
                    trace_id=uuid4(),
                )
                .mode
                == "runtime"
            )
        finally:
            with psycopg.connect(agent_runtime_evidence_database) as connection:
                connection.execute("DROP TABLE platform_business.agent_availability_rollback_probe")
    finally:
        runner.down()
    assert not runner.is_applied()
    assert live.testing.repository.result(claim.id) == result
    assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
    assert authority.administration.repository.history(configuration.id) == configuration_history


def test_configuration_change_denies_entry_and_redeployment_using_old_actual_test_result(
    agent_runtime_evidence_database: str, live_agent_runtime_test: LiveAgentRuntimeTest
) -> None:
    from agent_platform_api.agent.availability import AgentRuntimeAvailability
    from agent_platform_api.agent.availability_domain import AgentRuntimeDeployRequest
    from agent_platform_api.persistence.agent_availability_migrations import (
        AgentAvailabilityMigrationRunner,
    )
    from agent_platform_api.persistence.agent_availability_repository import (
        PostgresAgentAvailabilityRepository,
    )

    live = live_agent_runtime_test
    authority, claim = live.scenario.authority, live.claim
    source = authority.assembly.source
    configuration = authority.administration.repository.get(claim.configuration_id)
    result = live.worker.run(claim.id)
    evidence_events = live.testing.repository.events(claim.id)
    receipt = live.worker.invocations.repository.receipt(result.invocation_id)
    assert receipt is not None and len(live.forwarded) == 1
    runner = AgentAvailabilityMigrationRunner(agent_runtime_evidence_database)
    runner.up()
    try:
        repository = PostgresAgentAvailabilityRepository(agent_runtime_evidence_database)
        availability = AgentRuntimeAvailability(
            repository,
            authority.administration,
            live.testing.repository,
            live.worker.invocations.repository,
            live.scenario.queries.publications,
            live.policies,
        )
        deployed = availability.deploy(
            configuration.id,
            AgentRuntimeDeployRequest(
                expected_configuration_revision=configuration.revision,
                expected_availability_revision=0,
                result_id=result.id,
            ),
            subject=source.subject,
            trace_id=uuid4(),
        )
        entry = AgentEntryService(authority.administration, availability)
        assert (
            entry.require_entry(
                configuration.id, "web", subject=source.other, trace_id=uuid4()
            ).mode
            == "runtime"
        )
        events = repository.events(configuration.id)
        changed = authority.administration.configure(
            configuration.agent_id,
            configuration.agent_version_id,
            configuration.revision,
            configuration.policy.model_copy(update={"channels": ("web", "h5")}),
            subject=source.subject,
            trace_id=uuid4(),
        )
        assert changed.revision == configuration.revision + 1

        with pytest.raises(AccessDeniedError):
            entry.require_entry(configuration.id, "web", subject=source.other, trace_id=uuid4())
        with pytest.raises(AgentError, match="agent_runtime_revision_conflict"):
            availability.deploy(
                configuration.id,
                AgentRuntimeDeployRequest(
                    expected_configuration_revision=configuration.revision,
                    expected_availability_revision=deployed.revision,
                    result_id=result.id,
                ),
                subject=source.subject,
                trace_id=uuid4(),
            )
        with pytest.raises(AgentError, match="agent_availability_source_mismatch"):
            availability.deploy(
                configuration.id,
                AgentRuntimeDeployRequest(
                    expected_configuration_revision=changed.revision,
                    expected_availability_revision=deployed.revision,
                    result_id=result.id,
                ),
                subject=source.subject,
                trace_id=uuid4(),
            )

        assert repository.find(configuration.id) == deployed
        assert repository.history(configuration.id) == (deployed,)
        assert repository.events(configuration.id) == events
        assert authority.administration.repository.get(configuration.id) == changed
        assert authority.administration.repository.history(configuration.id) == (
            configuration,
            changed,
        )
        assert live.testing.repository.claim(claim.id) == claim
        assert live.testing.repository.result(claim.id) == result
        assert live.testing.repository.events(claim.id) == evidence_events
        assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
        assert len(live.model.contexts) == len(live.forwarded) == 1
    finally:
        runner.down()


def test_availability_outbox_failure_rolls_back_deployment_and_retains_real_test_evidence(
    agent_runtime_evidence_database: str, live_agent_runtime_test: LiveAgentRuntimeTest
) -> None:
    from agent_platform_api.agent.availability import AgentRuntimeAvailability
    from agent_platform_api.agent.availability_domain import AgentRuntimeDeployRequest
    from agent_platform_api.persistence.agent_availability_migrations import (
        AgentAvailabilityMigrationRunner,
    )
    from agent_platform_api.persistence.agent_availability_repository import (
        PostgresAgentAvailabilityRepository,
    )

    live = live_agent_runtime_test
    authority, claim = live.scenario.authority, live.claim
    source = authority.assembly.source
    configuration = authority.administration.repository.get(claim.configuration_id)
    result = live.worker.run(claim.id)
    evidence_events = live.testing.repository.events(claim.id)
    receipt = live.worker.invocations.repository.receipt(result.invocation_id)
    assert receipt is not None and len(live.forwarded) == 1
    runner = AgentAvailabilityMigrationRunner(agent_runtime_evidence_database)
    runner.up()
    try:
        repository = PostgresAgentAvailabilityRepository(agent_runtime_evidence_database)
        availability = AgentRuntimeAvailability(
            repository,
            authority.administration,
            live.testing.repository,
            live.worker.invocations.repository,
            live.scenario.queries.publications,
            live.policies,
        )
        request = AgentRuntimeDeployRequest(
            expected_configuration_revision=configuration.revision,
            expected_availability_revision=0,
            result_id=result.id,
        )
        with psycopg.connect(agent_runtime_evidence_database) as connection:
            connection.execute(
                "ALTER TABLE platform_agent.runtime_availability_outbox "
                "ADD CONSTRAINT fixture_reject_availability_event CHECK (false) NOT VALID"
            )
        try:
            with pytest.raises(psycopg.errors.CheckViolation):
                availability.deploy(
                    configuration.id, request, subject=source.subject, trace_id=uuid4()
                )
            assert repository.find(configuration.id) is None
            assert repository.history(configuration.id) == ()
            assert repository.events(configuration.id) == ()
            with pytest.raises(AccessDeniedError):
                AgentEntryService(authority.administration, availability).require_entry(
                    configuration.id, "web", subject=source.other, trace_id=uuid4()
                )
            assert live.testing.repository.claim(claim.id) == claim
            assert live.testing.repository.result(claim.id) == result
            assert live.testing.repository.events(claim.id) == evidence_events
            assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
        finally:
            with psycopg.connect(agent_runtime_evidence_database) as connection:
                connection.execute(
                    "ALTER TABLE platform_agent.runtime_availability_outbox "
                    "DROP CONSTRAINT fixture_reject_availability_event"
                )

        recovered = availability.deploy(
            configuration.id, request, subject=source.subject, trace_id=uuid4()
        )

        assert recovered.enabled and recovered.revision == 1
        assert repository.find(configuration.id) == recovered
        assert repository.history(configuration.id) == (recovered,)
        events = repository.events(configuration.id)
        assert len(events) == 1 and events[0].operation == "runtime.deployed"
        assert events[0].trace_id == recovered.trace_id
        assert recovered.result_id == result.id
        assert live.testing.repository.result(claim.id) == result
        assert live.testing.repository.events(claim.id) == evidence_events
        assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
        assert authority.administration.repository.get(configuration.id) == configuration
        assert len(live.model.contexts) == len(live.forwarded) == 1
    finally:
        runner.down()


def test_agent_test_uses_conversation_canonical_text_for_padded_input_and_exact_evidence(
    live_agent_runtime_test: LiveAgentRuntimeTest,
) -> None:
    live = live_agent_runtime_test
    authority = live.scenario.authority
    owner = authority.assembly.source.other
    request = AgentRuntimeTestRequest(
        expected_configuration_revision=live.claim.configuration_revision,
        channel="web",
        user_input=" \tShow my current work \n",
        idempotency_key="canonical-agent-test-input",
    )
    claim = live.testing.request(
        live.claim.configuration_id, request, subject=owner, trace_id=uuid4()
    )

    result = live.worker.run(claim.id)

    assert result.state == "passed" and result.claim_id == claim.id
    assert claim.user_input == "Show my current work"
    turn = live.worker.invocations.routing.turns.repository.get(result.turn_id)
    message = live.worker.invocations.routing.turns.repository.message(turn.message_id)
    assert message.text == "Show my current work"
    assert len(live.model.contexts) == 1
    assert live.model.contexts[0].layers[5].text == "Show my current work"
    receipt = live.worker.invocations.repository.receipt(result.invocation_id)
    assert receipt is not None
    assert live.forwarded == [(str(receipt.execution_id), str(receipt.trace_id), "query", 200)]
    assert result.receipt_hash == snapshot_hash(receipt.model_dump(mode="json"))
    assert live.testing.repository.result(claim.id) == result
    events = live.testing.repository.events(claim.id)
    assert (
        live.testing.request(live.claim.configuration_id, request, subject=owner, trace_id=uuid4())
        == claim
    )
    assert live.testing.repository.events(claim.id) == events
    assert live.testing.repository.claim(live.claim.id) == live.claim
    assert live.testing.repository.result(live.claim.id) is None


def test_result_outbox_failure_keeps_real_receipt_without_partial_passing_evidence(
    agent_runtime_evidence_database: str, live_agent_runtime_test: LiveAgentRuntimeTest
) -> None:
    live = live_agent_runtime_test
    claim, repository = live.claim, live.testing.repository
    with psycopg.connect(agent_runtime_evidence_database) as connection:
        connection.execute(
            "ALTER TABLE platform_agent.runtime_evidence_outbox "
            "ADD CONSTRAINT fixture_reject_passing_test_event "
            "CHECK (operation<>'runtime.test_passed') NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            live.worker.run(claim.id)

        assert repository.result(claim.id) is None
        attempt = repository.attempt(claim.id)
        dispatch = repository.dispatch(claim.id)
        assert attempt is not None and dispatch is not None
        receipt = live.worker.invocations.repository.receipt(dispatch.invocation_id)
        assert receipt is not None
        observation = (str(receipt.execution_id), str(receipt.trace_id), "query", 200)
        assert live.forwarded == [observation]
        assert len(live.model.contexts) == 1
        events = repository.events(claim.id)
        assert tuple(event.operation for event in events) == (
            "runtime.test_requested",
            "runtime.test_started",
            "runtime.test_prepared",
        )
        assert repository.claim(claim.id) == claim
    finally:
        with psycopg.connect(agent_runtime_evidence_database) as connection:
            connection.execute(
                "ALTER TABLE platform_agent.runtime_evidence_outbox "
                "DROP CONSTRAINT fixture_reject_passing_test_event"
            )

    recovered = live.worker.run(claim.id)

    assert recovered.state == "passed" and recovered.claim_id == claim.id
    assert recovered.invocation_id == dispatch.invocation_id
    assert (recovered.receipt_ref, recovered.receipt_hash) == (
        receipt.result_ref,
        snapshot_hash(receipt.model_dump(mode="json")),
    )
    assert repository.result(claim.id) == recovered
    assert repository.attempt(claim.id) == attempt
    assert repository.dispatch(claim.id) == dispatch
    assert live.worker.invocations.repository.receipt(dispatch.invocation_id) == receipt
    recorded_events = repository.events(claim.id)
    assert recorded_events[:-1] == events
    assert recorded_events[-1].operation == "runtime.test_passed"
    assert len(live.model.contexts) == 1
    assert all(item == observation for item in live.forwarded)
    delivered_count = len(live.forwarded)
    assert live.worker.run(claim.id) == recovered
    assert repository.events(claim.id) == recorded_events
    assert len(live.forwarded) == delivered_count
    assert http_json(live.gateway_endpoint + "/health")["active_executions"] == 0


@pytest.mark.parametrize("revocation", ["test_grant", "disabled_actor"])
def test_cached_passing_result_rechecks_current_tester_authority_before_replay(
    live_agent_runtime_test: LiveAgentRuntimeTest, revocation: str
) -> None:
    live = live_agent_runtime_test
    authority, claim = live.scenario.authority, live.claim
    source = authority.assembly.source
    owner = source.other
    repository = live.testing.repository
    result = live.worker.run(claim.id)
    events = repository.events(claim.id)
    attempt, dispatch = repository.attempt(claim.id), repository.dispatch(claim.id)
    receipt = live.worker.invocations.repository.receipt(result.invocation_id)
    assert receipt is not None
    assert live.forwarded == [(str(receipt.execution_id), str(receipt.trace_id), "query", 200)]
    configuration = authority.administration.repository.get(claim.configuration_id)
    if revocation == "test_grant":
        source.access.replace_role_policies(
            PermissionDomain.PLATFORM,
            authority.manager_id,
            tuple(
                PermissionPolicy(
                    uuid4(),
                    authority.manager_id,
                    PermissionDomain.PLATFORM,
                    action,
                    "agent_test_runtime",
                    DecisionEffect.ALLOW,
                    environment="TEST",
                )
                for action in ("read", "deploy", "disable")
            ),
            expected_version=source.access.policy_snapshot().version,
            actor_id=source.subject.id,
        )
        assert live.testing.read(claim.id, subject=owner, trace_id=uuid4()) == claim
    else:
        authority.identities.set_platform_user_status(owner.id, LifecycleStatus.DISABLED)

    with pytest.raises(AccessDeniedError):
        live.worker.run(claim.id)

    assert repository.claim(claim.id) == claim
    assert repository.result(claim.id) == result
    assert repository.events(claim.id) == events
    assert repository.attempt(claim.id) == attempt
    assert repository.dispatch(claim.id) == dispatch
    assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
    assert authority.administration.repository.get(configuration.id) == configuration
    assert len(live.model.contexts) == len(live.forwarded) == 1
    assert http_json(live.gateway_endpoint + "/health")["active_executions"] == 0


def test_availability_rejects_rehashed_source_link_borrowing_another_claims_actual_result(
    agent_runtime_evidence_database: str, live_agent_runtime_test: LiveAgentRuntimeTest
) -> None:
    from agent_platform_api.agent.availability import AgentRuntimeAvailability
    from agent_platform_api.agent.availability_domain import AgentRuntimeDeployRequest
    from agent_platform_api.persistence.agent_availability_migrations import (
        AgentAvailabilityMigrationRunner,
    )
    from agent_platform_api.persistence.agent_availability_repository import (
        PostgresAgentAvailabilityRepository,
    )

    live = live_agent_runtime_test
    authority, claim = live.scenario.authority, live.claim
    source = authority.assembly.source
    configuration = authority.administration.repository.get(claim.configuration_id)
    result = live.worker.run(claim.id)
    receipt = live.worker.invocations.repository.receipt(result.invocation_id)
    assert receipt is not None and len(live.forwarded) == 1
    other_claim = live.testing.request(
        configuration.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configuration.revision,
            channel="web",
            user_input="A distinct TEST request cannot borrow a previous execution",
            idempotency_key="separate-unexecuted-test-claim",
        ),
        subject=source.other,
        trace_id=uuid4(),
    )
    assert other_claim.id != claim.id
    assert other_claim.configuration_digest == claim.configuration_digest
    evidence_events = live.testing.repository.events(claim.id)
    other_events = live.testing.repository.events(other_claim.id)
    runner = AgentAvailabilityMigrationRunner(agent_runtime_evidence_database)
    runner.up()
    try:
        repository = PostgresAgentAvailabilityRepository(agent_runtime_evidence_database)
        availability = AgentRuntimeAvailability(
            repository,
            authority.administration,
            live.testing.repository,
            live.worker.invocations.repository,
            live.scenario.queries.publications,
            live.policies,
        )
        deployed = availability.deploy(
            configuration.id,
            AgentRuntimeDeployRequest(
                expected_configuration_revision=configuration.revision,
                expected_availability_revision=0,
                result_id=result.id,
            ),
            subject=source.subject,
            trace_id=uuid4(),
        )
        events = repository.events(configuration.id)
        forged = deployed.model_copy(
            update={
                "claim_id": other_claim.id,
                "claim_hash": other_claim.integrity_hash,
                "revision": deployed.revision + 1,
                "trace_id": uuid4(),
                "changed_at": datetime.now(UTC),
            }
        )
        forged = forged.model_copy(
            update={"integrity_hash": snapshot_hash(forged.model_dump(mode="json"))}
        )

        with pytest.raises(psycopg.errors.CheckViolation):
            repository.save(forged, deployed.revision)

        assert repository.find(configuration.id) == deployed
        assert repository.history(configuration.id) == (deployed,)
        assert repository.events(configuration.id) == events
        assert live.testing.repository.claim(claim.id) == claim
        assert live.testing.repository.result(claim.id) == result
        assert live.testing.repository.events(claim.id) == evidence_events
        assert live.testing.repository.claim(other_claim.id) == other_claim
        assert live.testing.repository.events(other_claim.id) == other_events
        assert live.testing.repository.attempt(other_claim.id) is None
        assert live.testing.repository.dispatch(other_claim.id) is None
        assert live.testing.repository.result(other_claim.id) is None
        assert live.worker.invocations.repository.receipt(result.invocation_id) == receipt
        assert authority.administration.repository.get(configuration.id) == configuration
        assert (
            AgentEntryService(authority.administration, availability)
            .require_entry(configuration.id, "web", subject=source.other, trace_id=uuid4())
            .mode
            == "runtime"
        )
        assert len(live.model.contexts) == len(live.forwarded) == 1
    finally:
        runner.down()
