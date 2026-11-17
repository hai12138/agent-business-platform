"""Claim-only tracer: a TEST request is neither Gateway delivery nor runtime availability."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocation_integrity import InvocationScenario
from test_agent_invocation_integrity import stored_invocation as stored_invocation
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_agent_model_policy import RecordingTestModel
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.runtime_composition import build_agent_runtime_services
from agent_platform_api.agent.runtime_evidence import AgentRuntimeTesting
from agent_platform_api.agent.runtime_evidence_domain import (
    AgentRuntimeTestAttempt,
    AgentRuntimeTestRequest,
)
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.main import create_app
from agent_platform_api.persistence.agent_runtime_evidence_migrations import (
    AgentRuntimeEvidenceMigrationRunner,
)
from agent_platform_api.persistence.agent_runtime_evidence_repository import (
    PostgresAgentRuntimeEvidenceRepository,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def agent_runtime_evidence_database(agent_invocation_database: str) -> Iterator[str]:
    runner = AgentRuntimeEvidenceMigrationRunner(agent_invocation_database)
    runner.up()
    try:
        yield agent_invocation_database
    finally:
        runner.down()


def test_test_request_pins_current_sources_without_claiming_execution_or_enabling_entry(
    agent_runtime_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    source, version = scenario.assembly.source, scenario.assembly.frozen
    actor = source.other
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(actor.id,)),
            test_audience_user_ids=(actor.id,),
            channels=("web",),
        )
    )
    # The fixture's configuration author had deploy authority. The requester now has only
    # independently provisioned test/read actions; requesting a test cannot deploy anything.
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        scenario.manager_id,
        tuple(
            PermissionPolicy(
                uuid4(),
                scenario.manager_id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("read", "test")
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=source.subject.id,
    )
    policy = version.configuration.model_policy
    assert policy is not None
    model = RecordingTestModel()
    policies = AgentTestModelPolicies(
        (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
    )
    repository = PostgresAgentRuntimeEvidenceRepository(agent_runtime_evidence_database)
    service = AgentRuntimeTesting(
        repository, scenario.entry, scenario.assembly.service.publications, policies
    )
    request = AgentRuntimeTestRequest(
        expected_configuration_revision=configured.revision,
        channel="web",
        user_input="Show my current work",
        idempotency_key="exact-agent-test-claim",
    )
    trace_id = uuid4()

    claim = service.request(configured.id, request, subject=actor, trace_id=trace_id)

    assert (
        claim.configuration_id,
        claim.configuration_revision,
        claim.configuration_digest,
    ) == (configured.id, configured.revision, configured.digest)
    assert (claim.agent_id, claim.agent_version_id, claim.agent_hash) == (
        version.agent_id,
        version.id,
        version.integrity_hash,
    )
    assert claim.capabilities == version.capabilities
    assert claim.model_evidence.model_dump(mode="json") == {
        "policy": policy.model_dump(mode="json"),
        "pool": "agent_runtime",
        "task": "intent_classification",
        "environment": "TEST",
        "evidence_kind": "test_adapter",
        "adapter_id": "bounded-intent-test-adapter",
        "adapter_version": "1.0.0",
    }
    assert claim.environment == "TEST" and claim.channel == "web"
    assert (claim.actor_id, claim.trace_id) == (actor.id, trace_id)
    assert claim.user_input == request.user_input
    assert claim.idempotency_key == request.idempotency_key
    reopened = PostgresAgentRuntimeEvidenceRepository(agent_runtime_evidence_database)
    restarted = AgentRuntimeTesting(
        reopened, scenario.entry, scenario.assembly.service.publications, policies
    )
    assert reopened.claim(claim.id) == claim
    assert restarted.read(claim.id, subject=actor, trace_id=uuid4()) == claim
    assert restarted.request(configured.id, request, subject=actor, trace_id=uuid4()) == claim
    assert reopened.result(claim.id) is None
    events = reopened.events(claim.id)
    assert len(events) == 1
    assert events[0].operation == "runtime.test_requested"
    assert (events[0].actor_id, events[0].trace_id) == (actor.id, trace_id)
    assert model.contexts == []
    with pytest.raises(AccessDeniedError):
        scenario.entry.require_entry(configured.id, "web", subject=actor, trace_id=uuid4())
    assert scenario.administration.repository.get(configured.id) == configured
    assert scenario.assembly.service.repository.version(version.agent_id, version.id) == version


def test_exact_agent_test_http_claim_readback_drift_owner_and_revocation(
    agent_runtime_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    source, version = scenario.assembly.source, scenario.assembly.frozen
    owner = source.subject
    configured = scenario.configure(AgentEntryPolicy(
        access=HumanEntrySelector(user_ids=(owner.id,)),
        test_audience_user_ids=(owner.id,), channels=("web", "h5"),
    ))
    scenario.identities.bind_identity(
        platform_user_id=source.other.id, issuer="https://http.example.test", subject="admin"
    )
    policy = version.configuration.model_policy
    assert policy is not None
    model = RecordingTestModel()
    services = build_agent_runtime_services(
        agent_runtime_evidence_database, source.services, scenario.administration,
        AgentTestModelPolicies((AgentTestModelBinding(policy, "http-test-adapter", "1", model),)),
    )
    authority = source.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        ),
        agent_runtime_services=services,
    )
    request = AgentRuntimeTestRequest(
        expected_configuration_revision=configured.revision, channel="h5",
        user_input="Read my retained work", idempotency_key="http-exact-test",
    )
    path = f"/v1/agent-runtime-configurations/{configured.id}/tests"
    status, body = access_request(
        app, "POST", path, request.model_dump(mode="json"), headers=bearer("reader-token")
    )
    assert status == 202 and isinstance(body, dict)
    assert (body["agent_id"], body["agent_version_id"], body["configuration_id"]) == (
        str(version.agent_id), str(version.id), str(configured.id)
    )
    assert body["channel"] == "h5" and body["configuration_revision"] == configured.revision
    read_path = "/v1/agent-runtime-tests/" + str(body["id"])
    before = source.services.testing.queries.human.runtime.outbox()
    read_status, read_body = access_request(
        app, "GET", read_path, headers=bearer("reader-token")
    )
    assert read_status == 200 and isinstance(read_body, dict)
    assert read_body["claim"] == body
    assert read_body["state"] == "requested"
    assert read_body["source_matches_current_configuration"] is True
    assert all(read_body[name] is None for name in ("attempt", "dispatch", "result"))
    assert access_request(app, "GET", read_path)[0] == 401
    assert access_request(app, "GET", read_path, headers=bearer("admin-token"))[0] == 403
    listed_status, listed = access_request(
        app, "GET", path, headers=bearer("reader-token")
    )
    assert listed_status == 200 and isinstance(listed, list) and len(listed) == 1
    assert listed[0]["claim"] == body and listed[0]["state"] == "requested"
    assert access_request(app, "GET", path)[0] == 401
    assert access_request(app, "GET", path, headers=bearer("admin-token")) == (200, [])
    assert access_request(
        app, "POST", path, request.model_dump(mode="json"), headers=bearer("reader-token")
    ) == (status, body)
    assert access_request(
        app, "POST", path, {**request.model_dump(mode="json"), "passed": True},
        headers=bearer("reader-token"),
    )[0] == 422
    changed = scenario.administration.configure(
        version.agent_id, version.id, configured.revision,
        configured.policy.model_copy(update={"channels": ("h5",)}),
        subject=owner, trace_id=uuid4(),
    )
    changed_status, changed_body = access_request(
        app, "GET", read_path, headers=bearer("reader-token")
    )
    assert changed_status == 200 and isinstance(changed_body, dict)
    assert changed_body["source_matches_current_configuration"] is False
    assert changed_body["claim"] == body and changed_body["result"] is None
    assert changed.revision == configured.revision + 1
    assert access_request(
        app, "POST", path, request.model_dump(mode="json"), headers=bearer("reader-token")
    )[0] == 409
    snapshot = source.access.policy_snapshot()
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM, scenario.manager_id,
        tuple(replace(item, id=uuid4()) for item in snapshot.policies
              if item.domain is PermissionDomain.PLATFORM and item.role_id == scenario.manager_id
              and item.action != "read"),
        expected_version=snapshot.version, actor_id=owner.id,
    )
    assert access_request(app, "GET", read_path, headers=bearer("reader-token"))[0] == 403
    assert source.services.testing.queries.human.runtime.outbox() == before
    assert model.contexts == []


def test_config_revision_change_rejects_old_claim_replay_and_same_key_rebinding(
    agent_runtime_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    source, version = scenario.assembly.source, scenario.assembly.frozen
    actor = source.other
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(actor.id,)),
            test_audience_user_ids=(actor.id,),
            channels=("web",),
        )
    )
    policy = version.configuration.model_policy
    assert policy is not None
    model = RecordingTestModel()
    repository = PostgresAgentRuntimeEvidenceRepository(agent_runtime_evidence_database)
    service = AgentRuntimeTesting(
        repository,
        scenario.entry,
        scenario.assembly.service.publications,
        AgentTestModelPolicies(
            (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
        ),
    )
    request = AgentRuntimeTestRequest(
        expected_configuration_revision=configured.revision,
        channel="web",
        user_input="Show my current work",
        idempotency_key="preserve-original-config",
    )
    claim = service.request(configured.id, request, subject=actor, trace_id=uuid4())
    events = repository.events(claim.id)
    changed = scenario.administration.configure(
        version.agent_id,
        version.id,
        configured.revision,
        configured.policy.model_copy(update={"channels": ("web", "h5")}),
        subject=source.subject,
        trace_id=uuid4(),
    )

    with pytest.raises(AgentError, match="agent_runtime_revision_conflict"):
        service.request(configured.id, request, subject=actor, trace_id=uuid4())
    with pytest.raises(AgentError, match="agent_runtime_test_idempotency_conflict"):
        service.request(
            configured.id,
            request.model_copy(update={"expected_configuration_revision": changed.revision}),
            subject=actor,
            trace_id=uuid4(),
        )

    assert repository.existing(configured.id, actor.id, request.idempotency_key) == claim
    assert repository.claim(claim.id) == claim
    assert repository.events(claim.id) == events
    assert scenario.administration.repository.history(configured.id) == (configured, changed)
    assert model.contexts == []


def test_platform_read_grant_cannot_read_another_owners_agent_test_input(
    agent_runtime_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    source, version = scenario.assembly.source, scenario.assembly.frozen
    owner, other_reader = source.other, source.subject
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web",),
        )
    )
    policy = version.configuration.model_policy
    assert policy is not None
    model = RecordingTestModel()
    repository = PostgresAgentRuntimeEvidenceRepository(agent_runtime_evidence_database)
    service = AgentRuntimeTesting(
        repository,
        scenario.entry,
        scenario.assembly.service.publications,
        AgentTestModelPolicies(
            (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
        ),
    )
    claim = service.request(
        configured.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configured.revision,
            channel="web",
            user_input="This TEST input belongs to its requesting Human",
            idempotency_key="owner-only-agent-test-input",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    events = repository.events(claim.id)
    assert scenario.administration.authority.require_platform(
        other_reader, "agent_test_runtime", "read", version.id, uuid4()
    ).allowed

    with pytest.raises(AccessDeniedError):
        service.read(claim.id, subject=other_reader, trace_id=uuid4())

    assert service.read(claim.id, subject=owner, trace_id=uuid4()) == claim
    assert repository.claim(claim.id) == claim
    assert repository.events(claim.id) == events
    assert repository.result(claim.id) is None
    assert scenario.administration.repository.get(configured.id) == configured
    assert model.contexts == []


def test_new_claim_cannot_borrow_an_existing_query_invocation_conversation_and_turn(
    agent_runtime_evidence_database: str, stored_invocation: InvocationScenario
) -> None:
    scenario = stored_invocation
    authority = scenario.source.authority
    actor = authority.assembly.source.other
    configured = authority.administration.repository.get(
        scenario.source.conversation.configuration_id
    )
    version = authority.assembly.frozen
    policy = version.configuration.model_policy
    assert policy is not None
    model = RecordingTestModel()
    repository = PostgresAgentRuntimeEvidenceRepository(agent_runtime_evidence_database)
    service = AgentRuntimeTesting(
        repository,
        authority.entry,
        authority.assembly.service.publications,
        AgentTestModelPolicies(
            (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
        ),
    )
    claim = service.request(
        configured.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configured.revision,
            channel="web",
            user_input="Select the current query; no Business action is authorized by this text.",
            idempotency_key="new-claim-must-own-its-execution",
        ),
        subject=actor,
        trace_id=uuid4(),
    )
    events = repository.events(claim.id)
    turn_history = scenario.turns.repository.history(scenario.invocation.turn_id)
    proposed = AgentRuntimeTestAttempt(
        id=uuid4(),
        claim_id=claim.id,
        claim_hash=claim.integrity_hash,
        conversation_id=scenario.invocation.conversation_id,
        turn_id=scenario.invocation.turn_id,
        actor_id=actor.id,
        trace_id=claim.trace_id,
        created_at=datetime.now(UTC),
        integrity_hash="0" * 64,
    )
    proposed = proposed.model_copy(
        update={"integrity_hash": snapshot_hash(proposed.model_dump(mode="json"))}
    )

    with pytest.raises(psycopg.errors.CheckViolation):
        repository.add_attempt(proposed)

    assert repository.attempt(claim.id) is None
    assert repository.dispatch(claim.id) is None
    assert repository.result(claim.id) is None
    assert repository.claim(claim.id) == claim
    assert repository.events(claim.id) == events
    assert scenario.repository.get(scenario.invocation.id) == scenario.invocation
    assert scenario.repository.receipt(scenario.invocation.id) is None
    assert scenario.routing.repository.response(scenario.invocation.turn_id) == scenario.response
    assert scenario.turns.repository.history(scenario.invocation.turn_id) == turn_history
    assert authority.administration.repository.get(configured.id) == configured
    assert model.contexts == []


@pytest.mark.parametrize(
    "source_tamper",
    [
        "configuration_id",
        "configuration_revision",
        "configuration_digest",
        "agent_id",
        "agent_version_id",
        "agent_hash",
        "model_policy",
        "extra_capability",
    ],
)
def test_repository_rejects_rehashed_claim_with_forged_exact_sources(
    agent_runtime_evidence_database: str,
    entry_authority: EntryAuthorityScenario,
    source_tamper: str,
) -> None:
    scenario = entry_authority
    source, version = scenario.assembly.source, scenario.assembly.frozen
    actor = source.other
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(actor.id,)),
            test_audience_user_ids=(actor.id,),
            channels=("web",),
        )
    )
    policy = version.configuration.model_policy
    assert policy is not None
    repository = PostgresAgentRuntimeEvidenceRepository(agent_runtime_evidence_database)
    service = AgentRuntimeTesting(
        repository,
        scenario.entry,
        scenario.assembly.service.publications,
        AgentTestModelPolicies(
            (
                AgentTestModelBinding(
                    policy, "bounded-intent-test-adapter", "1.0.0", RecordingTestModel()
                ),
            )
        ),
    )
    original = service.request(
        configured.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configured.revision,
            channel="web",
            user_input="Read current work",
            idempotency_key="retain-genuine-source",
        ),
        subject=actor,
        trace_id=uuid4(),
    )
    events = repository.events(original.id)
    forged = original.model_copy(update={"id": uuid4(), "idempotency_key": "forged-source"})
    if source_tamper in ("configuration_id", "agent_id", "agent_version_id"):
        forged = forged.model_copy(update={source_tamper: uuid4()})
    elif source_tamper in ("configuration_digest", "agent_hash"):
        forged = forged.model_copy(update={source_tamper: "0" * 64})
    elif source_tamper == "configuration_revision":
        forged = forged.model_copy(update={source_tamper: original.configuration_revision + 1})
    elif source_tamper == "model_policy":
        model_evidence = original.model_evidence.model_copy(
            update={"policy": ResourceReference(resource_id=uuid4(), version="test-policy/1")}
        )
        forged = forged.model_copy(
            update={
                "model_evidence": model_evidence,
                "model_evidence_hash": snapshot_hash(model_evidence.model_dump(mode="json")),
            }
        )
    else:
        forged = forged.model_copy(
            update={
                "capabilities": (
                    *original.capabilities,
                    original.capabilities[0].model_copy(update={"publication_id": uuid4()}),
                )
            }
        )
    forged = forged.model_copy(
        update={"integrity_hash": snapshot_hash(forged.model_dump(mode="json"))}
    )

    with pytest.raises(psycopg.errors.CheckViolation):
        repository.add_claim(forged)

    with pytest.raises(AgentError, match="agent_runtime_test_not_found"):
        repository.claim(forged.id)
    assert repository.existing(forged.configuration_id, actor.id, forged.idempotency_key) is None
    assert repository.claim(original.id) == original
    assert repository.events(original.id) == events
    assert scenario.administration.repository.get(configured.id) == configured
    assert scenario.assembly.service.repository.version(version.agent_id, version.id) == version


def test_runtime_evidence_migration_roundtrip_and_restrictive_down_preserve_sources(
    agent_invocation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    source, version = scenario.assembly.source, scenario.assembly.frozen
    actor = source.other
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(actor.id,)),
            test_audience_user_ids=(actor.id,),
            channels=("web",),
        )
    )
    source_events = scenario.administration.repository.events(configured.id)
    publications = scenario.assembly.service.publications.repository
    publication = publications.publication(scenario.assembly.publication.id)
    runner = AgentRuntimeEvidenceMigrationRunner(agent_invocation_database)
    repository = PostgresAgentRuntimeEvidenceRepository(agent_invocation_database)
    runner.up()
    try:
        runner.up()
        assert runner.is_applied()
        assert repository.existing(configured.id, actor.id, "not-requested") is None
        runner.down()
        assert not runner.is_applied()
        assert scenario.administration.repository.get(configured.id) == configured
        assert scenario.administration.repository.events(configured.id) == source_events
        assert scenario.assembly.service.repository.version(version.agent_id, version.id) == version
        assert publications.publication(publication.id) == publication
        runner.up()
        assert runner.is_applied()
        assert repository.existing(configured.id, actor.id, "not-requested") is None
        policy = version.configuration.model_policy
        assert policy is not None
        service = AgentRuntimeTesting(
            repository,
            scenario.entry,
            scenario.assembly.service.publications,
            AgentTestModelPolicies(
                (
                    AgentTestModelBinding(
                        policy, "bounded-intent-test-adapter", "1.0.0", RecordingTestModel()
                    ),
                )
            ),
        )
        claim = service.request(
            configured.id,
            AgentRuntimeTestRequest(
                expected_configuration_revision=configured.revision,
                channel="web",
                user_input="Record a TEST request, not successful execution",
                idempotency_key="retained-migration-claim",
            ),
            subject=actor,
            trace_id=uuid4(),
        )
        events = repository.events(claim.id)
        with psycopg.connect(agent_invocation_database) as connection:
            connection.execute(
                "CREATE TABLE platform_business.agent_runtime_evidence_rollback_probe "
                "(claim_id uuid REFERENCES platform_agent.runtime_test_claims(id))"
            )
            connection.execute(
                "INSERT INTO platform_business.agent_runtime_evidence_rollback_probe "
                "(claim_id) VALUES (%s)",
                (claim.id,),
            )
        try:
            with pytest.raises(psycopg.errors.DependentObjectsStillExist):
                runner.down()
            assert runner.is_applied()
            assert repository.claim(claim.id) == claim
            assert repository.events(claim.id) == events
            assert scenario.administration.repository.get(configured.id) == configured
            assert scenario.administration.repository.events(configured.id) == source_events
            assert (
                scenario.assembly.service.repository.version(version.agent_id, version.id)
                == version
            )
            assert publications.publication(publication.id) == publication
        finally:
            with psycopg.connect(agent_invocation_database) as connection:
                connection.execute(
                    "DROP TABLE platform_business.agent_runtime_evidence_rollback_probe"
                )
    finally:
        runner.down()
    assert not runner.is_applied()
    assert scenario.administration.repository.get(configured.id) == configured
    assert scenario.assembly.service.repository.version(version.agent_id, version.id) == version
    assert publications.publication(publication.id) == publication


def test_outbox_failure_rolls_back_claim_and_allows_same_request_after_recovery(
    agent_runtime_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    source, version = scenario.assembly.source, scenario.assembly.frozen
    actor = source.other
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(actor.id,)),
            test_audience_user_ids=(actor.id,),
            channels=("web",),
        )
    )
    configuration_events = scenario.administration.repository.events(configured.id)
    policy = version.configuration.model_policy
    assert policy is not None
    model = RecordingTestModel()
    repository = PostgresAgentRuntimeEvidenceRepository(agent_runtime_evidence_database)
    service = AgentRuntimeTesting(
        repository,
        scenario.entry,
        scenario.assembly.service.publications,
        AgentTestModelPolicies(
            (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
        ),
    )
    request = AgentRuntimeTestRequest(
        expected_configuration_revision=configured.revision,
        channel="web",
        user_input="Retain this request only with its event",
        idempotency_key="atomic-runtime-test-claim",
    )
    with psycopg.connect(agent_runtime_evidence_database) as connection:
        connection.execute(
            "ALTER TABLE platform_agent.runtime_evidence_outbox "
            "ADD CONSTRAINT fixture_reject_runtime_evidence_event CHECK (false) NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            service.request(configured.id, request, subject=actor, trace_id=uuid4())
        assert repository.existing(configured.id, actor.id, request.idempotency_key) is None
        assert scenario.administration.repository.get(configured.id) == configured
        assert scenario.administration.repository.events(configured.id) == configuration_events
        assert scenario.assembly.service.repository.version(version.agent_id, version.id) == version
        assert model.contexts == []
    finally:
        with psycopg.connect(agent_runtime_evidence_database) as connection:
            connection.execute(
                "ALTER TABLE platform_agent.runtime_evidence_outbox "
                "DROP CONSTRAINT fixture_reject_runtime_evidence_event"
            )

    recovered = service.request(configured.id, request, subject=actor, trace_id=uuid4())
    assert repository.existing(configured.id, actor.id, request.idempotency_key) == recovered
    assert repository.claim(recovered.id) == recovered
    events = repository.events(recovered.id)
    assert len(events) == 1 and events[0].operation == "runtime.test_requested"
    assert (events[0].actor_id, events[0].trace_id) == (recovered.actor_id, recovered.trace_id)
    assert model.contexts == []
