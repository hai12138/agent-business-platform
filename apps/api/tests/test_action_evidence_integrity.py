from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_action_publication_evidence import evidence_database as evidence_database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.action_evidence import ActionExecutionEvidence
from agent_platform_api.agent.action_intents import ActionIntent, StartActionInput
from agent_platform_api.agent.publication import PublicationTest
from agent_platform_api.persistence.action_evidence_repository import (
    PostgresActionEvidenceRepository,
)
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import CommandReceipt
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def start_evidence_scenario(
    dsn: str, *, pending: bool = False
) -> tuple[PublicationScenario, ActionIntent, CommandReceipt, ExternalEngine]:
    scenario = publication_scenario(dsn, operation="start")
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
        StartActionInput(
            deployment_id=deployed.target_id, idempotency_key="execute", confirmed=True
        ),
        subject=scenario.subject,
        trace_id=uuid4(),
    )
    receipt = (
        human.runtime.receipt(intent.command_id) if pending else worker.dispatch(intent.command_id)
    )
    return scenario, intent, receipt, engine


@pytest.mark.parametrize(
    "tamper", ["receipt", "revision", "candidate", "digest", "actor", "pending_success"]
)
def test_repository_refuses_forged_execution_associations(
    evidence_database: str, tamper: str
) -> None:
    scenario, intent, receipt, engine = start_evidence_scenario(
        evidence_database, pending=tamper == "pending_success"
    )
    now = datetime.now(UTC)
    evidence = ActionExecutionEvidence(
        id=uuid4(),
        intent_id=intent.id,
        candidate_id=intent.candidate_id,
        digest=intent.digest,
        actor_id=intent.actor_id,
        trace_id=uuid4(),
        receipt=receipt,
        created_at=now,
    )
    if tamper == "receipt":
        evidence = evidence.model_copy(
            update={"receipt": receipt.model_copy(update={"id": uuid4()})}
        )
    elif tamper == "revision":
        evidence = evidence.model_copy(
            update={"receipt": receipt.model_copy(update={"revision": receipt.revision + 1})}
        )
    elif tamper == "candidate":
        evidence = evidence.model_copy(update={"candidate_id": uuid4()})
    elif tamper == "digest":
        evidence = evidence.model_copy(update={"digest": "0" * 64})
    elif tamper == "actor":
        evidence = evidence.model_copy(update={"actor_id": scenario.other.id})
    else:
        evidence = evidence.model_copy(
            update={"receipt": receipt.model_copy(update={"state": "succeeded"})}
        )
    tested = PublicationTest(
        id=uuid4(),
        candidate_id=evidence.candidate_id,
        digest=evidence.digest,
        state="passed",
        execution_ref=evidence.id,
        actor_id=evidence.actor_id,
        trace_id=evidence.trace_id,
        created_at=now,
    )
    repository = PostgresActionEvidenceRepository(evidence_database)
    with pytest.raises(psycopg.IntegrityError):
        repository.record(evidence, tested)
    assert repository.tested(intent.id) is None
    assert (
        scenario.services.publications.repository.passing_test(intent.candidate_id, intent.digest)
        is None
    )
    assert scenario.services.testing.queries.human.runtime.receipt(intent.command_id) == receipt
    assert len(engine.instances) == (0 if tamper == "pending_success" else 1)


def test_evidence_and_test_rollback_together_when_outbox_fails(evidence_database: str) -> None:
    scenario, intent, receipt, engine = start_evidence_scenario(evidence_database)
    events = scenario.services.publications.repository.events(intent.candidate_id)
    with psycopg.connect(evidence_database) as connection:
        connection.execute(
            "CREATE FUNCTION platform_publication.fixture_evidence_event() "
            "RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN "
            "RAISE EXCEPTION 'fixture evidence failure'; END; $$"
        )
        connection.execute(
            "CREATE TRIGGER fixture_evidence_failure BEFORE INSERT ON platform_publication.outbox "
            "FOR EACH ROW EXECUTE FUNCTION platform_publication.fixture_evidence_event()"
        )
    try:
        with pytest.raises(psycopg.DatabaseError, match="fixture evidence failure"):
            scenario.services.action_testing.record(
                intent.id, subject=scenario.subject, trace_id=uuid4()
            )
        assert PostgresActionEvidenceRepository(evidence_database).tested(intent.id) is None
        assert (
            scenario.services.publications.repository.passing_test(
                intent.candidate_id, intent.digest
            )
            is None
        )
        assert scenario.services.publications.repository.events(intent.candidate_id) == events
        assert scenario.services.testing.queries.human.runtime.receipt(intent.command_id) == receipt
    finally:
        with psycopg.connect(evidence_database) as connection:
            connection.execute(
                "DROP TRIGGER fixture_evidence_failure ON platform_publication.outbox"
            )
            connection.execute("DROP FUNCTION platform_publication.fixture_evidence_event()")
    tested = scenario.services.action_testing.record(
        intent.id, subject=scenario.subject, trace_id=uuid4()
    )
    assert tested.state == "passed" and len(engine.instances) == 1
