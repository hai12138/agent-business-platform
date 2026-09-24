from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from publication_fixtures import publication_scenario
from test_access_postgres import DSN, validated_test_dsn
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.action_intents import StartActionInput
from agent_platform_api.persistence.action_evidence_migrations import ActionEvidenceMigrationRunner
from agent_platform_api.persistence.action_evidence_repository import (
    PostgresActionEvidenceRepository,
)
from agent_platform_api.persistence.action_intent_migrations import ActionIntentMigrationRunner
from agent_platform_api.persistence.dispatch_admission_migrations import (
    DispatchAdmissionMigrationRunner,
)
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.persistence.publication_migrations import PublicationMigrationRunner
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def evidence_database(runtime_database: str) -> Iterator[str]:
    PublicationMigrationRunner(runtime_database).up()
    DispatchAdmissionMigrationRunner(runtime_database).up()
    ActionIntentMigrationRunner(runtime_database).up()
    ActionEvidenceMigrationRunner(runtime_database).up()
    try:
        yield runtime_database
    finally:
        # Entire S5 publication fixture only; do not weaken a populated forward-only rollback.
        assert DSN is not None
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "DROP TRIGGER IF EXISTS query_execution_registry "
                "ON platform_publication.query_executions"
            )
            connection.execute(
                "DROP TRIGGER IF EXISTS test_execution_source ON platform_publication.tests"
            )
            connection.execute(
                "ALTER TABLE platform_publication.tests "
                "DROP CONSTRAINT IF EXISTS test_execution_evidence_fk"
            )
            connection.execute("DROP TABLE platform_publication.execution_evidence")
            connection.execute("DROP TABLE platform_publication.action_executions")
            for name in (
                "register_query_execution",
                "register_action_execution",
                "execution_source_guard",
                "action_execution_source_guard",
                "test_execution_source_guard",
            ):
                # Static fixture-owned names; never request input or arbitrary schema deletion.
                from psycopg import sql

                connection.execute(
                    sql.SQL("DROP FUNCTION platform_publication.{}()").format(sql.Identifier(name))
                )
            for name in (
                "0029_capability_action_intents.down.sql",
                "0027_business_publication.down.sql",
                "0028_dispatch_admission.down.sql",
            ):
                connection.execute((MIGRATION_ROOT / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("mode", ["success", "unknown", "denied"])
def test_only_exact_successful_action_can_supply_publication_evidence(
    evidence_database: str, mode: str
) -> None:
    scenario = publication_scenario(evidence_database, operation="start")
    human = scenario.services.testing.queries.human
    repo = human.runtime
    deployed = RuntimeService(repo, human.versions).deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="deploy",
        trace_id=uuid4(),
    )
    engine = ExternalEngine(
        repo.deployment(deployed.target_id).process_key, lost_start=mode == "unknown"
    )
    assert (
        RuntimeDispatcher(repo, engine, human.authorization).dispatch(deployed.id).state
        == "succeeded"
    )
    intent = scenario.services.actions.enqueue_test(
        scenario.candidate.id,
        StartActionInput(
            deployment_id=deployed.target_id, confirmed=True, idempotency_key="execute"
        ),
        subject=scenario.subject,
        trace_id=uuid4(),
    )
    testing = scenario.services.action_testing
    with pytest.raises(ValueError, match="successful_action_evidence_required"):
        testing.record(intent.id, subject=scenario.subject, trace_id=uuid4())
    worker = RuntimeDispatcher(
        repo,
        engine,
        human.authorization,
        admission=None if mode == "denied" else scenario.services.actions,
    )
    receipt = worker.dispatch(intent.command_id)
    if mode in ("denied", "unknown"):
        assert receipt.state in ("failed", "outcome_unknown")
        with pytest.raises(ValueError, match="successful_action_evidence_required"):
            testing.record(intent.id, subject=scenario.subject, trace_id=uuid4())
        if mode == "denied":
            assert (
                scenario.services.publications.repository.passing_test(
                    scenario.candidate.id, scenario.candidate.digest
                )
                is None
            )
            return
        receipt = worker.reconcile(intent.command_id)
    assert receipt.state == "succeeded"
    tested = testing.record(intent.id, subject=scenario.subject, trace_id=uuid4())
    assert tested.state == "passed"
    assert testing.record(intent.id, subject=scenario.subject, trace_id=uuid4()) == tested
    evidence = PostgresActionEvidenceRepository(evidence_database).get(tested.execution_ref)
    assert evidence.intent_id == intent.id and evidence.receipt == receipt
    assert (
        evidence.candidate_id == scenario.candidate.id
        and evidence.digest == scenario.candidate.digest
    )
    assert len(engine.instances) == 1
    assert scenario.services.publications.repository.publications() == ()
    published = scenario.services.publications.publish(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    assert published.test_id == tested.id
    assert scenario.services.publications.resolve_available(published.id) == scenario.candidate
    with pytest.raises(psycopg.DatabaseError, match="retain action evidence"):
        ActionEvidenceMigrationRunner(evidence_database).down()
    assert (
        scenario.services.publications.read(
            published.id, subject=scenario.subject, trace_id=uuid4()
        )
        == published
    )


def test_query_evidence_and_publication_survive_registry_up_down_up(evidence_database: str) -> None:
    runner = ActionEvidenceMigrationRunner(evidence_database)
    runner.down()
    scenario = publication_scenario(evidence_database)
    tested = scenario.services.testing.query(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    publications = scenario.services.publications
    published = publications.publish(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    original = publications.repository.query_execution(tested.execution_ref)
    runner.up()
    runner.up()
    assert publications.repository.query_execution(tested.execution_ref) == original
    assert publications.repository.publication(published.id) == published
    assert (
        publications.repository.passing_test(scenario.candidate.id, scenario.candidate.digest)
        == tested
    )
    fresh = scenario.services.testing.query(
        scenario.candidate.id, subject=scenario.subject, trace_id=uuid4()
    )
    assert fresh.execution_ref != original.id
    with psycopg.connect(evidence_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.evidence_rollback_probe "
            "(id uuid REFERENCES platform_publication.execution_evidence(id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert runner.is_applied()
    finally:
        with psycopg.connect(evidence_database) as connection:
            connection.execute("DROP TABLE platform_business.evidence_rollback_probe")
    runner.down()
    assert not runner.is_applied()
    assert publications.repository.query_execution(tested.execution_ref) == original
    assert publications.repository.publication(published.id) == published
    runner.up()


def test_action_evidence_http_never_accepts_a_success_flag(evidence_database: str) -> None:
    from test_access_http import SyntheticVerifier, access_request, bearer

    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.main import create_app

    scenario = publication_scenario(evidence_database, operation="start")
    authority = scenario.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        )
    )
    app.state.publication_services = scenario.services
    human = scenario.services.testing.queries.human
    deployed = RuntimeService(human.runtime, human.versions).deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="deploy",
        trace_id=uuid4(),
    )
    engine = ExternalEngine(human.runtime.deployment(deployed.target_id).process_key)
    worker = RuntimeDispatcher(
        human.runtime, engine, human.authorization, admission=scenario.services.actions
    )
    assert worker.dispatch(deployed.id).state == "succeeded"
    intent = scenario.services.actions.enqueue_test(
        scenario.candidate.id,
        StartActionInput(deployment_id=deployed.target_id, idempotency_key="start", confirmed=True),
        subject=scenario.subject,
        trace_id=uuid4(),
    )
    path = f"/v1/business-capability-publications/action-tests/{intent.id}/evidence"
    headers = bearer("reader-token")
    assert access_request(app, "POST", path, {}, headers)[0] == 409
    assert access_request(app, "POST", path, {"passed": True}, headers)[0] == 422
    assert worker.dispatch(intent.command_id).state == "succeeded"
    status, tested = access_request(app, "POST", path, {}, headers)
    assert status == 201 and isinstance(tested, dict) and tested["state"] == "passed"
    assert access_request(app, "POST", path, {}, headers) == (201, tested)
    assert scenario.services.publications.repository.publications() == ()
