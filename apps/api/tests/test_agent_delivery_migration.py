"""0068 source-birth and delivery-fact guards on an isolated database; no Gateway or worker."""

from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocation_integrity import InvocationScenario
from test_agent_invocation_integrity import stored_invocation as stored_invocation
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.invocation_domain import AgentInvocation
from agent_platform_api.persistence.action_confirmation_migrations import (
    ActionConfirmationMigrationRunner,
)
from agent_platform_api.persistence.agent_delivery_migrations import AgentDeliveryMigrationRunner

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

PAYLOAD = "fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05"
GUARD = "23514"


@pytest.fixture
def delivery(
    stored_invocation: InvocationScenario, agent_invocation_database: str
) -> Iterator[tuple[InvocationScenario, str]]:
    confirmations = ActionConfirmationMigrationRunner(agent_invocation_database)
    confirmations.up()
    runner = AgentDeliveryMigrationRunner(agent_invocation_database)
    runner.up()
    try:
        yield stored_invocation, agent_invocation_database
    finally:
        try:
            runner.down()
        except psycopg.Error:
            # Stamped history makes the guarded down refuse by design. This disposable
            # fixture database alone is then cleared so the outer fixtures can unwind.
            with psycopg.connect(agent_invocation_database) as connection:
                connection.execute(_DISPOSABLE_CLEANUP)
        confirmations.down()


_DISPOSABLE_CLEANUP = """
DROP SCHEMA platform_agent_delivery CASCADE;
DROP TRIGGER IF EXISTS delivery_birth ON platform_agent.invocations;
DROP TRIGGER IF EXISTS delivery_birth ON platform_agent.action_confirmations;
ALTER TABLE platform_agent.invocations DROP COLUMN delivery_created_xid;
ALTER TABLE platform_agent.action_confirmations DROP COLUMN delivery_created_xid;
"""


def intent_values(source: AgentInvocation) -> tuple[object, ...]:
    return (
        uuid4(),
        source.id,
        source.conversation_id,
        source.owner_id,
        source.execution_id,
        source.trace_id,
        source.integrity_hash,
        PAYLOAD,
        source.created_at,
    )


INSERT_INTENT = """INSERT INTO platform_agent_delivery.intents
    (id, kind, invocation_id, conversation_id, owner_id, execution_id, trace_id,
     source_hash, gateway_payload_sha256, created_at)
    VALUES (%s, 'query', %s, %s, %s, %s, %s, %s, %s, %s)"""


SOURCE_REQUIRED = (GUARD, "new ordinary Agent delivery source required")
IMMUTABLE = (GUARD, "Agent delivery facts are immutable")


def guard_error(
    dsn: str, statement: str, values: tuple[object, ...] = ()
) -> tuple[str | None, str | None] | None:
    """SQLSTATE and primary message, so one guard cannot pass on another guard's rejection."""
    with psycopg.connect(dsn) as connection:
        try:
            connection.execute(statement, values)
            connection.commit()
        except psycopg.Error as error:
            return error.sqlstate, error.diag.message_primary
    return None


def as_runtime_conversation(dsn: str, conversation_id: UUID) -> None:
    """Isolate the birth guard by satisfying only its head clause in this disposable database."""
    with psycopg.connect(dsn) as connection:
        if connection.execute(
            "SELECT rolsuper FROM pg_roles WHERE rolname=current_user"
        ).fetchone() != (True,):
            pytest.skip("isolating the birth guard needs a disposable superuser database")
        connection.execute("SET LOCAL session_replication_role = replica")
        connection.execute(
            "UPDATE platform_conversation.heads"
            " SET mode='runtime', payload=jsonb_set(payload, '{mode}', '\"runtime\"')"
            " WHERE id=%s",
            (conversation_id,),
        )


COPY_SOURCE = """INSERT INTO platform_agent.invocations
    SELECT (jsonb_populate_record(i, jsonb_build_object(
        'id', %(id)s::uuid, 'key', %(key)s::text, 'execution_id', %(execution)s::uuid,
        'delivery_created_xid', pg_current_xact_id()::text,
        'payload', jsonb_set(i.payload || jsonb_build_object(
            'id', %(id)s::uuid, 'execution_id', %(execution)s::uuid),
            '{request,idempotency_key}', to_jsonb(%(key)s::text))))).*
    FROM platform_agent.invocations i WHERE i.id=%(template)s"""

INSERT_REGISTERED = """INSERT INTO platform_agent_delivery.outbox
    (id, intent_id, object_id, event_kind, actor_id, trace_id, created_at)
    VALUES (%s, %s, %s, 'registered', %s, %s, %s)"""

MISMATCH: dict[str, object] = {
    "conversation_id": None,
    "owner_id": None,
    "execution_id": None,
    "trace_id": None,
    "source_hash": "0" * 64,
    "created_at": datetime(2020, 1, 1, tzinfo=UTC),
}


def register_in_source_transaction(
    dsn: str, template: AgentInvocation, *, mismatch: str | None = None, outbox: bool = True
) -> tuple[str | None, str | None] | None:
    """Births a disposable copy of the template and registers it in that same transaction."""
    source = template.model_copy(update={"id": uuid4(), "execution_id": uuid4()})
    values = list(intent_values(source))
    if mismatch is not None:
        index = ["conversation_id", "owner_id", "execution_id", "trace_id", "source_hash"]
        position = {**{name: 2 + offset for offset, name in enumerate(index)}, "created_at": 8}
        values[position[mismatch]] = MISMATCH[mismatch] or uuid4()
    with psycopg.connect(dsn) as connection:
        try:
            connection.execute("SET LOCAL session_replication_role = replica")
            connection.execute(
                COPY_SOURCE,
                {
                    "id": source.id,
                    "key": f"delivery-{source.id}",
                    "execution": source.execution_id,
                    "template": template.id,
                },
            )
            connection.execute("SET LOCAL session_replication_role = origin")
            connection.execute(INSERT_INTENT, tuple(values))
            if outbox:
                connection.execute(
                    INSERT_REGISTERED,
                    (uuid4(), values[0], values[0], source.owner_id, source.trace_id, values[8]),
                )
            connection.commit()
        except psycopg.Error as error:
            return error.sqlstate, error.diag.message_primary
    return None


def test_source_born_in_the_registering_transaction_commits_with_its_outbox(
    delivery: tuple[InvocationScenario, str],
) -> None:
    scenario, dsn = delivery
    as_runtime_conversation(dsn, scenario.invocation.conversation_id)
    assert register_in_source_transaction(dsn, scenario.invocation) is None
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_agent_delivery.intents i"
            " JOIN platform_agent_delivery.outbox o"
            " ON o.object_id=i.id AND o.event_kind='registered'"
        ).fetchone() == (1,)


def test_registration_without_its_outbox_is_rejected_at_commit(
    delivery: tuple[InvocationScenario, str],
) -> None:
    scenario, dsn = delivery
    as_runtime_conversation(dsn, scenario.invocation.conversation_id)
    assert register_in_source_transaction(dsn, scenario.invocation, outbox=False) == (
        GUARD,
        "Agent delivery atomic Outbox required",
    )


@pytest.mark.parametrize("field", sorted(MISMATCH))
def test_same_transaction_registration_rejects_each_mismatched_source_field(
    delivery: tuple[InvocationScenario, str], field: str
) -> None:
    scenario, dsn = delivery
    as_runtime_conversation(dsn, scenario.invocation.conversation_id)
    assert register_in_source_transaction(dsn, scenario.invocation, mismatch=field) == (
        SOURCE_REQUIRED
    )


def test_candidate_test_conversation_source_is_never_enrolled(
    delivery: tuple[InvocationScenario, str],
) -> None:
    scenario, dsn = delivery
    assert register_in_source_transaction(dsn, scenario.invocation) == SOURCE_REQUIRED


def test_legacy_source_cannot_be_enrolled_even_with_exact_fields(
    delivery: tuple[InvocationScenario, str],
) -> None:
    scenario, dsn = delivery
    as_runtime_conversation(dsn, scenario.invocation.conversation_id)
    with psycopg.connect(dsn) as connection:
        stamp = connection.execute(
            "SELECT delivery_created_xid FROM platform_agent.invocations WHERE id=%s",
            (scenario.invocation.id,),
        ).fetchone()
    assert stamp == (None,)
    assert guard_error(dsn, INSERT_INTENT, intent_values(scenario.invocation)) == SOURCE_REQUIRED


def test_new_source_is_stamped_but_a_later_transaction_cannot_register_it(
    delivery: tuple[InvocationScenario, str],
) -> None:
    scenario, dsn = delivery
    fresh = scenario.prepare("post-0068-query")
    as_runtime_conversation(dsn, fresh.conversation_id)
    with psycopg.connect(dsn) as connection:
        stamp = connection.execute(
            "SELECT delivery_created_xid IS NOT NULL FROM platform_agent.invocations WHERE id=%s",
            (fresh.id,),
        ).fetchone()
    assert stamp == (True,)
    assert guard_error(dsn, INSERT_INTENT, intent_values(fresh)) == SOURCE_REQUIRED
    # A stamped source is retained history; the disposable down migration must refuse.
    with pytest.raises(psycopg.Error) as error:
        AgentDeliveryMigrationRunner(dsn).down()
    assert error.value.sqlstate == GUARD


@pytest.mark.parametrize("table", ["intents", "attempts", "observations", "outbox"])
def test_delivery_fact_tables_reject_truncate(
    delivery: tuple[InvocationScenario, str], table: str
) -> None:
    _scenario, dsn = delivery
    assert guard_error(dsn, f"TRUNCATE platform_agent_delivery.{table} CASCADE") == IMMUTABLE


def test_attempt_and_observation_require_existing_sources(
    delivery: tuple[InvocationScenario, str],
) -> None:
    _scenario, dsn = delivery
    now = datetime.now(UTC)
    assert guard_error(
        dsn,
        "INSERT INTO platform_agent_delivery.attempts (id, intent_id, created_at, created_xid)"
        " VALUES (%s, %s, %s, '0')",
        (uuid4(), uuid4(), now),
    ) == (GUARD, "Agent delivery attempt source required")
    assert guard_error(
        dsn,
        "INSERT INTO platform_agent_delivery.observations (id, attempt_id, status, created_at)"
        " VALUES (%s, %s, 'outcome_unknown', %s)",
        (uuid4(), uuid4(), now),
    ) == (GUARD, "Agent delivery observation transition rejected")


def test_empty_history_down_up_round_trip(delivery: tuple[InvocationScenario, str]) -> None:
    _scenario, dsn = delivery
    runner = AgentDeliveryMigrationRunner(dsn)
    runner.down()
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT to_regnamespace('platform_agent_delivery')"
        ).fetchone() == (None,)
    runner.up()
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM information_schema.tables"
            " WHERE table_schema='platform_agent_delivery'"
        ).fetchone() == (4,)
