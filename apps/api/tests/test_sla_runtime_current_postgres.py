"""Current local SLA SQL/source checks; every test explicitly rolls back."""

from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from test_calendar_current_runtime import engine as engine

from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.sla_runtime import PostgresSlaRuntime

_dsn = None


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
        assert c.execute("SELECT to_regclass('platform_plugins.sla_activation')").fetchone()[0]
        try:
            yield c, PostgresSlaRuntime(_dsn), True
            c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            c.rollback()


def test_current_read_queries_are_bounded_and_absent_receipts_stay_absent(pg):
    _, r, _ = pg
    assert isinstance(r.subscriptions(), tuple)
    assert len(r.pending()) <= 50 and len(r.pending(uuid4())) <= 50
    assert r.receipt(uuid4(), uuid4()) is None
    assert r.receipt(uuid4(), uuid4(), control=True) is None
    assert r.notices(uuid4(), None, 20) == ()
    assert r.notices(uuid4(), uuid4(), 20) == ()


def test_unknown_outbox_source_rejected(pg):
    c, _, _ = pg
    with c.transaction():
        with pytest.raises(psycopg.errors.RaiseException, match="sla_outbox_source_mismatch"):
            c.execute(
                "INSERT INTO platform_plugins.sla_outbox(id,kind,occurred_at) "
                "VALUES(%s,'sla_notice',now())",
                (uuid4(),),
            )
        raise psycopg.Rollback()


def test_original_created_event_and_effect_replay_do_not_duplicate(pg, engine):
    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
    from agent_platform_api.authorization.service import AuthorizationService
    from agent_platform_api.automation.qualification import LocalAutomationQualification
    from agent_platform_api.automation.service import SlaRuntimeService
    from agent_platform_api.events.delivery import EventEnvelope
    from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository
    from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
    from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
    from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
    from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
    from agent_platform_api.persistence.task_repository import PostgresTaskRepository
    from agent_platform_api.plugin_runtime.authority import NotificationAuthority
    from agent_platform_api.runtime.authorization import RuntimeAuthorization
    from agent_platform_api.runtime.service import RuntimeService
    from agent_platform_api.runtime.task_action_service import TaskActionService
    from agent_platform_api.runtime.task_service import HumanTaskService

    c, repo, _ = pg
    row = c.execute(
        "SELECT payload FROM platform_plugins.sla_occurrence ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    assert row is not None, "complete one current-local SLA browser path first"
    occurrence = repo.occurrence(row[0]["id"])
    assert repo.control(occurrence.activation_id).enabled

    class NoAuthentication:
        def verify(self, _token):
            raise AssertionError("consumer replay must not log in or access credentials")

    access = AccessApplication(
        PostgresAccessRepository(_dsn),
        PostgresPrincipalDirectory(_dsn),
        NoAuthentication(),
        AuthorizationService(CasbinAuthorizationEngine()),
        "TEST",
    )
    versions = PostgresBusinessRepository(_dsn)
    runtime = RuntimeService(PostgresRuntimeRepository(_dsn), versions)
    tasks = TaskActionService(
        HumanTaskService(
            PostgresTaskRepository(_dsn),
            runtime.repository,
            versions,
            PostgresRuntimePeople(_dsn),
            RuntimeAuthorization(access.repository, access.directory, access.authorization),
        ),
        PostgresTaskCommandRepository(_dsn),
    )
    delivery = PostgresDeliveryRepository(_dsn)
    service = SlaRuntimeService(
        repo,
        runtime,
        tasks,
        NotificationAuthority(access, tasks),
        LocalAutomationQualification(_dsn, engine),
        delivery,
    )
    tables = ("sla_occurrence", "sla_timer_state", "sla_notice", "sla_outbox")

    def counts():
        return tuple(
            c.execute("SELECT count(*) FROM platform_plugins." + t).fetchone()[0] for t in tables
        )

    before = counts()
    envelope = EventEnvelope(
        id=occurrence.source_event_id, stream="workflow", payload={"forged_due": "ignored"}
    )
    original = repo.occurrence(occurrence.id)
    for _ in range(2):
        service.consume(occurrence.activation_id, occurrence.service_id, envelope)
        service.deliver(occurrence.id)
    assert counts() == before and repo.occurrence(occurrence.id) == original
    subscription_id = next(
        s
        for a, p, s in repo.subscriptions()
        if (a, p) == (occurrence.activation_id, occurrence.service_id)
    )
    subscription = delivery.subscription(subscription_id)
    assert delivery.received(subscription, envelope)
    original_delivery = next(
        v for v in delivery.deliveries(subscription_id) if v.event.id == envelope.id
    )
    assert original_delivery.state == "delivered" and original_delivery.attempts == 1
    assert c.execute(
        "SELECT count(*) FROM platform_delivery.inbox WHERE consumer=%s AND event_id=%s",
        (subscription.consumer, envelope.id),
    ).fetchone() == (1,)
    # Retained occurrence is immutable even inside this rollback-only test.
    with c.transaction():
        with pytest.raises(psycopg.errors.CheckViolation, match="plugin history immutable"):
            c.execute(
                "UPDATE platform_plugins.sla_occurrence SET due=due WHERE id=%s", (original.id,)
            )
        raise psycopg.Rollback()


def test_mixed_activation_source_guard_and_exact_replay(pg, engine):
    from pathlib import Path

    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.authorization.service import AuthorizationService
    from agent_platform_api.automation.qualification import LocalAutomationQualification
    from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository
    from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
    from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
    from agent_platform_api.persistence.notification_runtime import PostgresNotificationRuntime
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
    from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
    from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
    from agent_platform_api.persistence.task_repository import PostgresTaskRepository
    from agent_platform_api.plugin_runtime.authority import NotificationAuthority
    from agent_platform_api.plugin_runtime.domain import ActivateNotificationRuntime
    from agent_platform_api.plugin_runtime.service import NotificationRuntimeService
    from agent_platform_api.plugins.domain import digest
    from agent_platform_api.runtime.authorization import RuntimeAuthorization
    from agent_platform_api.runtime.service import RuntimeService
    from agent_platform_api.runtime.task_action_service import TaskActionService
    from agent_platform_api.runtime.task_service import HumanTaskService

    c, _, _ = pg
    repo = PostgresNotificationRuntime(_dsn)

    class NoAuthentication:
        def verify(self, _token):
            raise AssertionError("consumer replay must not log in or access credentials")

    access = AccessApplication(
        PostgresAccessRepository(_dsn),
        PostgresPrincipalDirectory(_dsn),
        NoAuthentication(),
        AuthorizationService(CasbinAuthorizationEngine()),
        "TEST",
    )
    versions = PostgresBusinessRepository(_dsn)
    runtime = RuntimeService(PostgresRuntimeRepository(_dsn), versions)
    tasks = TaskActionService(
        HumanTaskService(
            PostgresTaskRepository(_dsn),
            runtime.repository,
            versions,
            PostgresRuntimePeople(_dsn),
            RuntimeAuthorization(access.repository, access.directory, access.authorization),
        ),
        PostgresTaskCommandRepository(_dsn),
    )
    delivery = PostgresDeliveryRepository(_dsn)
    service = NotificationRuntimeService(
        repo,
        runtime,
        tasks,
        NotificationAuthority(access, tasks),
        LocalAutomationQualification(_dsn, engine),
        delivery,
    )
    root = Path(__file__).resolve().parents[3]
    row = c.execute(
        "SELECT d.id,d.business_id,d.version_id,d.snapshot_hash,"
        "v.snapshot->'blueprint'->'plugin_runtime' FROM platform_runtime.deployments d "
        "JOIN platform_business.versions v ON v.id=d.version_id WHERE EXISTS(SELECT 1 FROM "
        "jsonb_array_elements(v.snapshot->'blueprint'->'plugin_runtime'->'bindings') b "
        "WHERE b->>'mechanism'='sla') ORDER BY d.created_at DESC LIMIT 1"
    ).fetchone()
    assert row, "freeze and deploy a mixed current-local version first"
    if repo.for_deployment(row[0]):
        pytest.skip("already accepted activation is retained")
    actor = c.execute(
        "SELECT actor_id FROM platform_plugins.runtime_activation ORDER BY created_at DESC LIMIT 1"
    ).fetchone()[0]
    from agent_platform_api.business.domain import PluginRuntimeConfiguration

    request = ActivateNotificationRuntime(
        deployment_id=row[0],
        version_id=row[2],
        snapshot_hash=row[3],
        configuration_digest=digest(PluginRuntimeConfiguration.model_validate(row[4])),
        reason="rollback mixed activation verification",
        idempotency_key=uuid4(),
    )
    source = (root / "migrations/platform/0060_local_notification_runtime.up.sql").read_text()
    original = source[
        source.index("CREATE FUNCTION platform_plugins.runtime_activation_source()") : source.index(
            "CREATE FUNCTION platform_plugins.runtime_occurrence_source()"
        )
    ].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    c.execute(original)
    with c.transaction():
        with pytest.raises(
            psycopg.errors.CheckViolation, match="notification activation source conflict"
        ):
            service.activate(row[1], request, Subject(actor, SubjectKind.HUMAN), uuid4())
        raise psycopg.Rollback()
    assert repo.activation_receipt(actor, request.idempotency_key) is None
    c.execute((root / "migrations/proposals/local_notification_mixed_sla.up.sql").read_text())
    accepted = service.activate(row[1], request, Subject(actor, SubjectKind.HUMAN), uuid4())
    repeated = service.activate(row[1], request, Subject(actor, SubjectKind.HUMAN), uuid4())
    assert repeated == accepted and len(accepted.activation.bindings) == 1
    assert all(b.binding.mechanism == "notification" for b in accepted.activation.bindings)
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_sla_activation_current_transaction(pg, engine):
    from pathlib import Path

    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.authorization.service import AuthorizationService
    from agent_platform_api.automation.qualification import LocalAutomationQualification
    from agent_platform_api.automation.service import SlaRuntimeService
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
    from agent_platform_api.plugin_runtime.domain import ActivateNotificationRuntime
    from agent_platform_api.plugins.domain import digest
    from agent_platform_api.runtime.authorization import RuntimeAuthorization
    from agent_platform_api.runtime.service import RuntimeService
    from agent_platform_api.runtime.task_action_service import TaskActionService
    from agent_platform_api.runtime.task_service import HumanTaskService

    c, _, _ = pg
    repo = PostgresSlaRuntime(_dsn)

    class NoAuthentication:
        def verify(self, _token):
            raise AssertionError("consumer replay must not log in or access credentials")

    access = AccessApplication(
        PostgresAccessRepository(_dsn),
        PostgresPrincipalDirectory(_dsn),
        NoAuthentication(),
        AuthorizationService(CasbinAuthorizationEngine()),
        "TEST",
    )
    versions = PostgresBusinessRepository(_dsn)
    runtime = RuntimeService(PostgresRuntimeRepository(_dsn), versions)
    tasks = TaskActionService(
        HumanTaskService(
            PostgresTaskRepository(_dsn),
            runtime.repository,
            versions,
            PostgresRuntimePeople(_dsn),
            RuntimeAuthorization(access.repository, access.directory, access.authorization),
        ),
        PostgresTaskCommandRepository(_dsn),
    )
    delivery = PostgresDeliveryRepository(_dsn)
    service = SlaRuntimeService(
        repo,
        runtime,
        tasks,
        NotificationAuthority(access, tasks),
        LocalAutomationQualification(_dsn, engine),
        delivery,
    )
    row = c.execute(
        "SELECT d.id,d.business_id,d.version_id,d.snapshot_hash,"
        "v.snapshot->'blueprint'->'plugin_runtime' FROM platform_runtime.deployments d "
        "JOIN platform_business.versions v ON v.id=d.version_id WHERE EXISTS(SELECT 1 FROM "
        "jsonb_array_elements(v.snapshot->'blueprint'->'plugin_runtime'->'bindings') b "
        "WHERE b->>'mechanism'='sla') ORDER BY d.created_at DESC LIMIT 1"
    ).fetchone()
    assert row, "freeze and deploy a mixed current-local version first"
    if repo.for_deployment(row[0]):
        pytest.skip("already accepted activation is retained")
    actor = c.execute(
        "SELECT actor_id FROM platform_plugins.runtime_activation ORDER BY created_at DESC LIMIT 1"
    ).fetchone()[0]
    from agent_platform_api.business.domain import PluginRuntimeConfiguration

    request = ActivateNotificationRuntime(
        deployment_id=row[0],
        version_id=row[2],
        snapshot_hash=row[3],
        configuration_digest=digest(PluginRuntimeConfiguration.model_validate(row[4])),
        reason="rollback mixed activation verification",
        idempotency_key=uuid4(),
    )
    c.execute(
        (
            Path(__file__).resolve().parents[3]
            / "migrations/proposals/local_sla_subscription_source_fix.up.sql"
        ).read_text()
    )
    accepted = service.activate(row[1], request, Subject(actor, SubjectKind.HUMAN), uuid4())
    assert service.activate(row[1], request, Subject(actor, SubjectKind.HUMAN), uuid4()) == accepted
    assert len(accepted.activation.bindings) == 1
    assert accepted.activation.bindings[0].binding.mechanism == "sla"
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")
