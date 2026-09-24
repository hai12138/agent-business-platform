from uuid import uuid4

import psycopg
import pytest
from publication_fixtures import publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_capability_action_intents import action_database as action_database
from test_dispatch_admission import admission_database as admission_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.action_intents import StartActionInput
from agent_platform_api.persistence.action_intent_migrations import ActionIntentMigrationRunner
from agent_platform_api.persistence.action_intent_repository import PostgresActionIntentRepository
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_action_migration_is_repeatable_and_down_is_restrictive(action_database: str) -> None:
    scenario = publication_scenario(action_database, operation="start")
    runner = ActionIntentMigrationRunner(action_database)
    runner.up()
    with psycopg.connect(action_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.action_rollback_probe "
            "(id uuid REFERENCES platform_publication.action_intents(id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            runner.down()
        assert runner.is_applied()
    finally:
        with psycopg.connect(action_database) as connection:
            connection.execute("DROP TABLE platform_business.action_rollback_probe")
    runner.down()
    assert not runner.is_applied()
    assert (
        scenario.services.publications.repository.candidate(scenario.candidate.id)
        == scenario.candidate
    )
    assert (
        scenario.services.publications.modeling.version(
            scenario.version.business_id, scenario.version.id
        )
        == scenario.version
    )
    runner.up()
    runner.up()
    assert runner.is_applied()


def test_action_enqueue_outbox_failure_rolls_back_s3_and_admission(action_database: str) -> None:
    scenario = publication_scenario(action_database, operation="start")
    human = scenario.services.testing.queries.human
    runtime = RuntimeService(human.runtime, human.versions)
    deployment = runtime.deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="deploy",
        trace_id=uuid4(),
    )
    engine = ExternalEngine(human.runtime.deployment(deployment.target_id).process_key)
    assert (
        RuntimeDispatcher(human.runtime, engine, human.authorization).dispatch(deployment.id).state
        == "succeeded"
    )
    request = StartActionInput(
        deployment_id=deployment.target_id, idempotency_key="rollback", confirmed=True
    )
    events = human.runtime.outbox()
    with psycopg.connect(action_database) as connection:
        connection.execute(
            "CREATE FUNCTION platform_publication.fixture_reject_event() RETURNS trigger "
            "LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'fixture outbox failure'; END; $$"
        )
        connection.execute(
            "CREATE TRIGGER fixture_outbox_failure BEFORE INSERT ON platform_publication.outbox "
            "FOR EACH ROW EXECUTE FUNCTION platform_publication.fixture_reject_event()"
        )
    try:
        with pytest.raises(psycopg.DatabaseError, match="fixture outbox failure"):
            scenario.services.actions.enqueue_test(
                scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
            )
        assert (
            PostgresActionIntentRepository(action_database).find(
                scenario.subject.id, request.idempotency_key
            )
            is None
        )
        assert human.runtime.list_instances(business_id=scenario.version.business_id) == ()
        assert human.runtime.outbox() == events
        assert engine.instances == []
        with psycopg.connect(action_database) as connection:
            assert connection.execute(
                "SELECT count(*) FROM platform_runtime.command_admissions"
            ).fetchone() == (0,)
    finally:
        with psycopg.connect(action_database) as connection:
            connection.execute("DROP TRIGGER fixture_outbox_failure ON platform_publication.outbox")
            connection.execute("DROP FUNCTION platform_publication.fixture_reject_event()")
    intent = scenario.services.actions.enqueue_test(
        scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
    )
    with pytest.raises(psycopg.DatabaseError), psycopg.connect(action_database) as connection:
        connection.execute(
            "UPDATE platform_publication.action_intents SET key=%s WHERE id=%s",
            ("mutated", intent.id),
        )
    with pytest.raises(psycopg.DatabaseError), psycopg.connect(action_database) as connection:
        connection.execute(
            "DELETE FROM platform_publication.action_intents WHERE id=%s", (intent.id,)
        )
    assert scenario.services.actions.repository.get(intent.id) == intent
