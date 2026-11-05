"""Current-local trigger storage checks; no commit, grants, engine call or new database."""

from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from test_calendar_current_runtime import engine as engine

from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.trigger_runtime import PostgresTriggerRuntime

_dsn = None
SQL = Path(__file__).resolve().parents[3] / "migrations/proposals"


def configure_current_database(dsn):
    target = conninfo_to_dict(dsn)
    assert target["host"] == "localhost" and target["dbname"] == "local_acceptance_platform"
    global _dsn
    _dsn = dsn


@pytest.fixture
def pg():
    if _dsn is None:
        pytest.skip("explicit current-local rollback runner required")
    with platform_connection(_dsn) as c:
        c.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='15s'")
        installed = c.execute(
            "SELECT to_regclass('platform_plugins.trigger_activation')"
        ).fetchone()[0]
        if not installed:
            c.execute((SQL / "local_trigger_runtime.up.sql").read_text())
        try:
            yield c, PostgresTriggerRuntime(_dsn), bool(installed)
            c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            c.rollback()


def test_current_query_shapes_and_absent_receipts(pg):
    _, repository, _ = pg
    assert len(repository.pending()) <= 50
    assert len(repository.pending(uuid4())) <= 50
    assert isinstance(repository.subscriptions(), tuple)
    assert repository.for_deployment(uuid4()) is None
    assert repository.receipt(uuid4(), uuid4()) is None
    assert repository.receipt(uuid4(), uuid4(), control=True) is None
    assert repository.recent(uuid4()) == ()


def test_unknown_outbox_source_rejected(pg):
    c, _, _ = pg
    with c.transaction():
        with pytest.raises(psycopg.errors.RaiseException, match="trigger_outbox_source_mismatch"):
            c.execute(
                "INSERT INTO platform_plugins.trigger_outbox(id,kind,occurred_at) "
                "VALUES(%s,'trigger_start_link',now())",
                (uuid4(),),
            )
        raise psycopg.Rollback()


def test_empty_roundtrip_preserves_old_instance_sources(pg):
    c, _, installed = pg
    if installed:
        pytest.skip("installed journals must remain")
    before = c.execute("SELECT id,source FROM platform_runtime.instances ORDER BY id").fetchall()
    c.execute((SQL / "local_trigger_runtime.down.sql").read_text())
    assert c.execute("SELECT to_regclass('platform_plugins.trigger_activation')").fetchone() == (
        None,
    )
    assert (
        before
        == c.execute("SELECT id,source FROM platform_runtime.instances ORDER BY id").fetchall()
    )


def current_service(dsn, calendar):
    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
    from agent_platform_api.authorization.service import AuthorizationService
    from agent_platform_api.automation.qualification import LocalAutomationQualification
    from agent_platform_api.automation.service import SlaRuntimeService
    from agent_platform_api.automation.trigger_qualification import LocalTriggerQualification
    from agent_platform_api.automation.trigger_service import TriggerRuntimeService
    from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository
    from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
    from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
    from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
    from agent_platform_api.persistence.sla_runtime import PostgresSlaRuntime
    from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
    from agent_platform_api.persistence.task_repository import PostgresTaskRepository
    from agent_platform_api.plugin_runtime.authority import NotificationAuthority
    from agent_platform_api.runtime.authorization import RuntimeAuthorization
    from agent_platform_api.runtime.service import RuntimeService
    from agent_platform_api.runtime.task_action_service import TaskActionService
    from agent_platform_api.runtime.task_service import HumanTaskService

    class NoAuthentication:
        def verify(self, _token):
            raise AssertionError("rollback tests do not log in or access credentials")

    access = AccessApplication(
        PostgresAccessRepository(dsn),
        PostgresPrincipalDirectory(dsn),
        NoAuthentication(),
        AuthorizationService(CasbinAuthorizationEngine()),
        "TEST",
    )
    versions = PostgresBusinessRepository(dsn)
    runtime = RuntimeService(PostgresRuntimeRepository(dsn), versions)
    tasks = TaskActionService(
        HumanTaskService(
            PostgresTaskRepository(dsn),
            runtime.repository,
            versions,
            PostgresRuntimePeople(dsn),
            RuntimeAuthorization(access.repository, access.directory, access.authorization),
        ),
        PostgresTaskCommandRepository(dsn),
    )
    sla = SlaRuntimeService(
        PostgresSlaRuntime(dsn),
        runtime,
        tasks,
        NotificationAuthority(access, tasks),
        LocalAutomationQualification(dsn, calendar),
        PostgresDeliveryRepository(dsn),
    )
    return TriggerRuntimeService(
        PostgresTriggerRuntime(dsn), sla, LocalTriggerQualification(dsn, calendar)
    )


def test_current_trigger_activation_is_atomic_and_exact_replay(pg, engine):
    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.automation.trigger_domain import ActivateTriggers
    from agent_platform_api.plugins.domain import digest

    c, repo, _ = pg
    row = c.execute(
        "SELECT d.id FROM platform_runtime.deployments d JOIN platform_business.versions v "
        "ON v.id=d.version_id WHERE EXISTS(SELECT 1 FROM jsonb_array_elements(v.snapshot->"
        "'blueprint'->'plugin_runtime'->'bindings') b WHERE b->>'mechanism'='trigger') "
        "ORDER BY d.created_at DESC LIMIT 1"
    ).fetchone()
    if not row:
        pytest.skip("first freeze and deploy the same current-local business trigger version")
    if repo.for_deployment(row[0]):
        pytest.skip("already accepted activation is retained")
    service = current_service(_dsn, engine)
    deployment = service.runtime.repository.deployment(row[0])
    blueprint = service.sla.blueprint(deployment)
    source_version = next(
        p.value
        for b in blueprint.plugin_runtime.bindings
        for p in b.parameters
        if p.name == "source_version_id"
    )
    original = c.execute(
        "SELECT applicant_id,fields FROM platform_runtime.instances WHERE version_id=%s "
        "ORDER BY created_at DESC LIMIT 1",
        (source_version,),
    ).fetchone()
    assert original, "an existing source test instance is required"
    actor = Subject(original[0], SubjectKind.HUMAN)
    request = ActivateTriggers(
        deployment_id=deployment.id,
        version_id=deployment.version_id,
        snapshot_hash=deployment.snapshot_hash,
        configuration_digest=digest(blueprint.plugin_runtime),
        applicant_id=actor.id,
        fields=original[1],
        reason="rollback original trigger consent verification",
        idempotency_key=uuid4(),
    )
    accepted = service.activate(deployment.business_id, request, actor, uuid4())
    assert service.activate(deployment.business_id, request, actor, uuid4()) == accepted
    assert accepted.activation.applicant_id == actor.id
    assert len(repo.recent(accepted.activation.id)) == 1
    occurrence = repo.recent(accepted.activation.id)[0]
    assert occurrence.kind == "schedule" and repo.state(occurrence.id).phase == "queued"
    assert len([s for s in repo.subscriptions() if s[0] == accepted.activation.id]) == 1
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_original_events_and_scheduled_start_replay_without_new_commands(pg, engine):
    from agent_platform_api.events.delivery import EventEnvelope

    c, repo, _ = pg
    rows = c.execute(
        "SELECT o.id FROM platform_plugins.trigger_occurrence o "
        "JOIN platform_plugins.trigger_start_link l ON l.occurrence_id=o.id ORDER BY o.id"
    ).fetchall()
    if not rows:
        pytest.skip("current browser trigger starts required")
    service = current_service(_dsn, engine)
    before = c.execute(
        "SELECT (SELECT count(*) FROM platform_plugins.trigger_occurrence),"
        "(SELECT count(*) FROM platform_plugins.trigger_start_link),"
        "(SELECT count(*) FROM platform_plugins.trigger_outbox),"
        "(SELECT count(*) FROM platform_runtime.commands),"
        "(SELECT count(*) FROM platform_runtime.instances)"
    ).fetchone()
    for (identity,) in rows:
        occurrence = repo.occurrence(identity)
        link = repo.start_link(identity)
        for _ in range(2):
            if occurrence.kind == "event":
                service.consume(
                    occurrence.activation_id,
                    occurrence.service_id,
                    EventEnvelope(
                        id=occurrence.source_event_id,
                        stream="workflow",
                        payload={"fields": {"ignored": True}},
                    ),
                )
            assert service.enqueue(identity) == link
        activation = repo.activation(occurrence.activation_id)
        instance = service.runtime.repository.instance(link.instance_id)
        command = service.runtime.repository.receipt(link.command_id)
        assert command.state == "succeeded"
        assert command.key == "trigger:" + str(occurrence.id)
        assert instance.applicant_id == activation.applicant_id == link.applicant_id
        assert instance.fields == activation.fields and instance.source == occurrence.kind
    assert (
        before
        == c.execute(
            "SELECT (SELECT count(*) FROM platform_plugins.trigger_occurrence),"
            "(SELECT count(*) FROM platform_plugins.trigger_start_link),"
            "(SELECT count(*) FROM platform_plugins.trigger_outbox),"
            "(SELECT count(*) FROM platform_runtime.commands),"
            "(SELECT count(*) FROM platform_runtime.instances)"
        ).fetchone()
    )


def test_original_mismatched_node_and_prior_events_do_not_start(pg, engine):
    from agent_platform_api.events.delivery import EventEnvelope

    c, repo, _ = pg
    row = c.execute(
        "SELECT activation_id,service_id FROM platform_plugins.trigger_subscription "
        "ORDER BY activation_id DESC LIMIT 1"
    ).fetchone()
    if not row:
        pytest.skip("current browser trigger activation required")
    service = current_service(_dsn, engine)
    activation = repo.activation(row[0])
    spec = next(q.spec for q in service.qualified(activation) if q.spec.due is None)
    sources = c.execute(
        "SELECT id FROM platform_runtime.events WHERE event_type='task.completed' AND "
        "(occurred_at<=%s OR version_id<>%s OR node_id<>%s) ORDER BY occurred_at DESC LIMIT 30",
        (activation.created_at, spec.source_version, spec.source_node),
    ).fetchall()
    assert sources, "retained original mismatched sources are required"
    before = repo.recent(activation.id)
    for (event,) in sources:
        service.consume(
            activation.id,
            row[1],
            EventEnvelope(
                id=event,
                stream="workflow",
                payload={"node_id": spec.source_node},
            ),
        )
    assert repo.recent(activation.id) == before
