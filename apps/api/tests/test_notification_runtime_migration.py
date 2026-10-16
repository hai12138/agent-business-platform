"""0060 local notification Runtime journal guards on an isolated database; no activation code."""

from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_channel_modeling_catalog import channel_database as channel_database
from test_channel_modeling_catalog import manifest_database as manifest_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.persistence.plugin_runtime_migrations import PluginRuntimeMigrationRunner

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

GUARD = "23514"
TABLES = ("runtime_activation", "runtime_occurrence", "notification_intent", "runtime_outbox")
UNKNOWN_SOURCE = {
    "runtime_activation": (
        "INSERT INTO platform_plugins.runtime_activation (id,business_id,version_id,deployment_id,"
        "actor_id,trace_id,idempotency_key,request_digest,created_at,payload,canonical,"
        "integrity_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,repeat('a',64),now(),'{}','{}',"
        "repeat('a',64))",
        7,
        "notification activation source conflict",
    ),
    "runtime_occurrence": (
        "INSERT INTO platform_plugins.runtime_occurrence (id,activation_id,binding_id,"
        "source_event_id,command_id,instance_id,task_id,terminal_revision,service_id,trace_id,"
        "created_at,payload,canonical,integrity_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,1,%s,%s,now(),"
        "'{}','{}',repeat('a',64))",
        9,
        "notification occurrence source conflict",
    ),
    "notification_intent": (
        "INSERT INTO platform_plugins.notification_intent (id,occurrence_id,channel_id,"
        "channel_version,recipient_id,state,blocked_reason,created_at,payload,canonical,"
        "integrity_hash) VALUES (%s,%s,%s,1,%s,'queued',NULL,now(),'{}','{}',repeat('a',64))",
        4,
        "notification intent source conflict",
    ),
    "runtime_outbox": (
        "INSERT INTO platform_plugins.runtime_outbox (id,activation_id,occurrence_id,operation,"
        "actor_id,trace_id,occurred_at,payload) VALUES (%s,%s,NULL,'activated',%s,%s,now(),'{}')",
        4,
        "notification outbox source conflict",
    ),
}
# Bypasses only source triggers and foreign keys in this disposable database; CHECKs still bind
# the canonical payload, so the row is a well-formed retained activation fact.
RETAINED_ACTIVATION = """
WITH source AS (
    SELECT jsonb_build_object(
        'id', %(id)s::uuid, 'business_id', %(id)s::uuid, 'version_id', %(id)s::uuid,
        'deployment_id', %(id)s::uuid, 'actor_id', %(id)s::uuid, 'trace_id', %(id)s::uuid,
        'idempotency_key', %(id)s::uuid, 'request_digest', repeat('b', 64),
        'created_at', '2026-10-15T00:00:00+00:00',
        'profile', 'task-completed-local-notification.v1',
        'bindings', jsonb_build_array('{}'::jsonb)
    ) AS body
), sealed AS (
    SELECT body, body::text AS canonical,
        encode(sha256(convert_to(body::text, 'UTF8')), 'hex') AS digest FROM source
)
INSERT INTO platform_plugins.runtime_activation (id,business_id,version_id,deployment_id,actor_id,
    trace_id,idempotency_key,request_digest,created_at,payload,canonical,integrity_hash)
SELECT %(id)s, %(id)s, %(id)s, %(id)s, %(id)s, %(id)s, %(id)s, repeat('b', 64),
    '2026-10-15T00:00:00+00:00', body || jsonb_build_object('integrity_hash', digest), canonical,
    digest FROM sealed
"""


def failure(dsn: str, statement: str, values: tuple[object, ...] = ()) -> tuple[str | None, str]:
    with psycopg.connect(dsn) as connection:
        try:
            connection.execute(statement, values)
            connection.commit()
        except psycopg.Error as error:
            return error.sqlstate, error.diag.message_primary or ""
    raise AssertionError("statement unexpectedly committed")


@pytest.fixture
def notification_runtime(
    runtime_database: str, channel_database: str, manifest_database: str
) -> Iterator[str]:
    runner = PluginRuntimeMigrationRunner(runtime_database)
    runner.up()
    try:
        yield runtime_database
    finally:
        runner.down()


@pytest.mark.parametrize("table", TABLES)
def test_unknown_sources_are_rejected_by_their_own_guard(
    notification_runtime: str, table: str
) -> None:
    statement, count, message = UNKNOWN_SOURCE[table]
    values = tuple(uuid4() for _ in range(count))
    assert failure(notification_runtime, statement, values) == (GUARD, message)


@pytest.mark.parametrize("table", TABLES)
def test_runtime_facts_reject_truncate(notification_runtime: str, table: str) -> None:
    assert failure(notification_runtime, f"TRUNCATE platform_plugins.{table} CASCADE") == (
        GUARD,
        "plugin history immutable",
    )


def test_down_refuses_retained_history_and_round_trips_only_when_empty(
    notification_runtime: str,
) -> None:
    dsn = notification_runtime
    with psycopg.connect(dsn) as connection:
        if connection.execute(
            "SELECT rolsuper FROM pg_roles WHERE rolname=current_user"
        ).fetchone() != (True,):
            pytest.skip("seeding retained history needs a disposable superuser database")
        connection.execute("SET LOCAL session_replication_role = replica")
        connection.execute(RETAINED_ACTIVATION, {"id": uuid4()})
    runner = PluginRuntimeMigrationRunner(dsn)
    with pytest.raises(psycopg.Error) as refused:
        runner.down()
    assert (refused.value.sqlstate, refused.value.diag.message_primary) == (
        GUARD,
        "notification runtime history must be retained",
    )
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_plugins.runtime_activation"
        ).fetchone() == (1,)
        connection.execute("SET LOCAL session_replication_role = replica")
        connection.execute("DELETE FROM platform_plugins.runtime_activation")
    runner.down()
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT to_regclass('platform_plugins.runtime_activation')"
        ).fetchone() == (None,)
    runner.up()
