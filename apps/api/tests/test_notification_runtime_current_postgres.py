"""Additive notification SQL checks in the current database, always rolled back.

No existing data is changed, no source trigger is disabled and no engine is invoked.
"""

from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.notification_runtime import PostgresNotificationRuntime

_dsn = None
ROOT = Path(__file__).resolve().parents[3]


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
            "SELECT to_regclass('platform_plugins.runtime_activation'),"
            "to_regclass('platform_plugins.runtime_control')"
        ).fetchone()
        if not installed[0]:
            c.execute(
                (ROOT / "migrations/platform/0060_local_notification_runtime.up.sql").read_text()
            )
        if not installed[1]:
            c.execute(
                (ROOT / "migrations/proposals/local_notification_controls.up.sql").read_text()
            )
        try:
            yield c, PostgresNotificationRuntime(_dsn), installed
            c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            c.rollback()


def test_read_queries_and_latest_control_sql_compile(pg):
    _, repo, _ = pg
    assert isinstance(repo.subscriptions(), tuple)
    assert isinstance(repo.subscriptions(False), tuple)
    assert repo.activation_receipt(uuid4(), uuid4()) is None
    assert repo.control_receipt(uuid4(), uuid4()) is None
    assert repo.read_receipt(uuid4(), uuid4()) is None
    assert repo.intents(uuid4(), None, 20) == ()
    assert repo.intents(uuid4(), uuid4(), 20) == ()


@pytest.mark.parametrize(
    "table,columns,values",
    [
        (
            "runtime_subscription",
            "activation_id,service_id,subscription_id",
            lambda: (uuid4(), uuid4(), uuid4()),
        ),
        (
            "control_outbox",
            "id,operation,actor_id,trace_id",
            lambda: (uuid4(), "runtime_control", uuid4(), uuid4()),
        ),
    ],
)
def test_unknown_sources_rejected_without_partial_records(pg, table, columns, values):
    c, _, _ = pg
    before = c.execute(f"SELECT count(*) FROM platform_plugins.{table}").fetchone()
    params = values()
    with c.transaction():
        with pytest.raises(psycopg.errors.RaiseException, match="source_mismatch|event_mismatch"):
            c.execute(
                f"INSERT INTO platform_plugins.{table} ({columns}) "
                f"VALUES ({','.join(['%s'] * len(params))})",
                params,
            )
        raise psycopg.Rollback()
    assert c.execute(f"SELECT count(*) FROM platform_plugins.{table}").fetchone() == before


def test_original_event_reads_require_outbox_and_do_not_change_source(pg):
    c, repo, _ = pg
    row = c.execute(
        "SELECT e.id,to_jsonb(e) FROM platform_runtime.events e JOIN "
        "platform_runtime.outbox o ON o.event_id=e.id ORDER BY e.occurred_at DESC LIMIT 1"
    ).fetchone()
    assert row is not None
    value = repo.source(row[0])
    assert value and value.id == row[0]
    assert (
        c.execute(
            "SELECT to_jsonb(e) FROM platform_runtime.events e WHERE id=%s", (row[0],)
        ).fetchone()[0]
        == row[1]
    )
    assert repo.source(uuid4()) is None


def test_empty_up_down_round_trip_only_for_uninstalled_tables(pg):
    c, _, installed = pg
    if any(installed):
        pytest.skip("installed retained schema is not a rollback target")
    c.execute((ROOT / "migrations/proposals/local_notification_controls.down.sql").read_text())
    c.execute((ROOT / "migrations/platform/0060_local_notification_runtime.down.sql").read_text())
    assert c.execute(
        "SELECT to_regclass('platform_plugins.runtime_activation'),"
        "to_regclass('platform_plugins.runtime_control')"
    ).fetchone() == (None, None)


def test_original_completed_event_replays_without_duplicate_notification(pg):
    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
    from agent_platform_api.authorization.service import AuthorizationService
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
    from agent_platform_api.plugin_runtime.qualification import NotificationQualification
    from agent_platform_api.plugin_runtime.service import NotificationRuntimeService
    from agent_platform_api.runtime.authorization import RuntimeAuthorization
    from agent_platform_api.runtime.service import RuntimeService
    from agent_platform_api.runtime.task_action_service import TaskActionService
    from agent_platform_api.runtime.task_service import HumanTaskService

    c, repo, _ = pg
    row = c.execute(
        "SELECT payload FROM platform_plugins.runtime_occurrence ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    assert row is not None, "complete one current-local notification browser path first"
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
    service = NotificationRuntimeService(
        repo,
        runtime,
        tasks,
        NotificationAuthority(access, tasks),
        NotificationQualification(_dsn),
        delivery,
    )
    before = c.execute(
        "SELECT (SELECT count(*) FROM platform_plugins.runtime_occurrence),"
        "(SELECT count(*) FROM platform_plugins.notification_intent),"
        "(SELECT count(*) FROM platform_plugins.runtime_outbox)"
    ).fetchone()
    envelope = EventEnvelope(
        id=occurrence.source_event_id, stream="workflow", payload={"untrusted": "ignored"}
    )
    for _ in range(2):
        service.consume(occurrence.activation_id, occurrence.service_id, envelope)
    assert (
        c.execute(
            "SELECT (SELECT count(*) FROM platform_plugins.runtime_occurrence),"
            "(SELECT count(*) FROM platform_plugins.notification_intent),"
            "(SELECT count(*) FROM platform_plugins.runtime_outbox)"
        ).fetchone()
        == before
    )
    subscription_id = next(
        s
        for a, p, s in repo.subscriptions()
        if (a, p) == (occurrence.activation_id, occurrence.service_id)
    )
    subscription = delivery.subscription(subscription_id)
    assert delivery.received(subscription, envelope)
    original = next(v for v in delivery.deliveries(subscription_id) if v.event.id == envelope.id)
    assert original.state == "delivered"
    assert original.attempts == 1
    assert c.execute(
        "SELECT count(*) FROM platform_delivery.inbox WHERE consumer=%s AND event_id=%s",
        (subscription.consumer, envelope.id),
    ).fetchone() == (1,)
