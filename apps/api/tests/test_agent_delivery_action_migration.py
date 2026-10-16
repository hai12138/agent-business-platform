"""0068 Action-source guards over retained confirmations; no Gateway, worker or S3 command."""

from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_agent_delivery_migration import (
    _DISPOSABLE_CLEANUP,
    PAYLOAD,
    SOURCE_REQUIRED,
    as_runtime_conversation,
    guard_error,
)
from test_conversation_action_confirmation import StartActionScenario
from test_conversation_action_confirmation import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_confirmation import agent_database as agent_database
from test_conversation_action_confirmation import conversation_database as conversation_database
from test_conversation_action_confirmation import database as database
from test_conversation_action_confirmation import entry_database as entry_database
from test_conversation_action_confirmation import modeling_database as modeling_database
from test_conversation_action_confirmation import publication_database as publication_database
from test_conversation_action_confirmation import routing_database as routing_database
from test_conversation_action_confirmation import runtime_database as runtime_database
from test_conversation_action_confirmation import start_action_scenario as start_action_scenario
from test_conversation_action_confirmation import turn_database as turn_database
from test_conversation_action_migrations import confirmed_start

from agent_platform_api.agent.action_confirmation_domain import ConfirmedActionInvocation
from agent_platform_api.persistence.agent_delivery_migrations import AgentDeliveryMigrationRunner
from agent_platform_api.persistence.agent_invocation_migrations import (
    AgentInvocationMigrationRunner,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

INSERT_ACTION_INTENT = """INSERT INTO platform_agent_delivery.intents
    (id, kind, invocation_id, conversation_id, owner_id, execution_id, trace_id,
     source_hash, gateway_payload_sha256, created_at)
    VALUES (%s, 'action', %s, %s, %s, %s, %s, %s, %s, %s)"""

COPY_CONFIRMATION = """INSERT INTO platform_agent.action_confirmations
    SELECT (jsonb_populate_record(c, jsonb_build_object(
        'id', %(id)s::uuid, 'offer_id', %(offer)s::uuid, 'key', %(key)s::text,
        'execution_id', %(execution)s::uuid,
        'delivery_created_xid', pg_current_xact_id()::text,
        'payload', jsonb_set(c.payload || jsonb_build_object(
            'id', %(id)s::uuid, 'offer_id', %(offer)s::uuid, 'execution_id', %(execution)s::uuid),
            '{request,idempotency_key}', to_jsonb(%(key)s::text))))).*
    FROM platform_agent.action_confirmations c WHERE c.id=%(template)s"""

INSERT_REGISTERED = """INSERT INTO platform_agent_delivery.outbox
    (id, intent_id, object_id, event_kind, actor_id, trace_id, created_at)
    VALUES (%s, %s, %s, 'registered', %s, %s, %s)"""


@pytest.fixture
def action_delivery(
    start_action_scenario: StartActionScenario,
) -> Iterator[tuple[ConfirmedActionInvocation, str]]:
    dsn = start_action_scenario.dsn
    invocations = AgentInvocationMigrationRunner(dsn)
    invocations.up()
    runner = AgentDeliveryMigrationRunner(dsn)
    runner.up()
    try:
        _offer, confirmed = confirmed_start(start_action_scenario)
        yield confirmed, dsn
    finally:
        try:
            runner.down()
        except psycopg.Error:
            with psycopg.connect(dsn) as connection:
                connection.execute(_DISPOSABLE_CLEANUP)
        invocations.down()


def action_values(
    source: ConfirmedActionInvocation, *, trace_id: object | None = None
) -> tuple[object, ...]:
    return (
        uuid4(),
        source.id,
        source.conversation_id,
        source.owner_id,
        source.execution_id,
        trace_id or source.trace_id,
        source.integrity_hash,
        PAYLOAD,
        source.created_at,
    )


def register_confirmation_in_source_transaction(
    dsn: str, template: ConfirmedActionInvocation, *, trace_id: object | None = None
) -> tuple[str | None, str | None] | None:
    """Births a disposable confirmation copy and registers it in that same transaction."""
    source = template.model_copy(update={"id": uuid4(), "execution_id": uuid4()})
    values = action_values(source, trace_id=trace_id)
    with psycopg.connect(dsn) as connection:
        try:
            connection.execute("SET LOCAL session_replication_role = replica")
            connection.execute(
                COPY_CONFIRMATION,
                {
                    "id": source.id,
                    "offer": uuid4(),
                    "key": f"delivery-{source.id}",
                    "execution": source.execution_id,
                    "template": template.id,
                },
            )
            connection.execute("SET LOCAL session_replication_role = origin")
            connection.execute(INSERT_ACTION_INTENT, values)
            connection.execute(
                INSERT_REGISTERED,
                (uuid4(), values[0], values[0], source.owner_id, values[5], source.created_at),
            )
            connection.commit()
        except psycopg.Error as error:
            return error.sqlstate, error.diag.message_primary
    return None


def test_confirmation_born_in_the_registering_transaction_commits_with_its_outbox(
    action_delivery: tuple[ConfirmedActionInvocation, str],
) -> None:
    confirmed, dsn = action_delivery
    as_runtime_conversation(dsn, confirmed.conversation_id)
    assert register_confirmation_in_source_transaction(dsn, confirmed) is None
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_agent_delivery.intents WHERE kind='action'"
        ).fetchone() == (1,)


def test_confirmation_registration_binds_the_retained_trace(
    action_delivery: tuple[ConfirmedActionInvocation, str],
) -> None:
    confirmed, dsn = action_delivery
    as_runtime_conversation(dsn, confirmed.conversation_id)
    assert (
        register_confirmation_in_source_transaction(dsn, confirmed, trace_id=uuid4())
        == SOURCE_REQUIRED
    )


def test_stamped_confirmation_cannot_be_registered_by_a_later_transaction(
    action_delivery: tuple[ConfirmedActionInvocation, str],
) -> None:
    confirmed, dsn = action_delivery
    as_runtime_conversation(dsn, confirmed.conversation_id)
    with psycopg.connect(dsn) as connection:
        stamp = connection.execute(
            "SELECT delivery_created_xid IS NOT NULL FROM platform_agent.action_confirmations"
            " WHERE id=%s",
            (confirmed.id,),
        ).fetchone()
    assert stamp == (True,)
    assert guard_error(dsn, INSERT_ACTION_INTENT, action_values(confirmed)) == SOURCE_REQUIRED
