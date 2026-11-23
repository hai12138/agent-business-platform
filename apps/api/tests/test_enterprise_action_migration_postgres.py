"""Migration 0101: enterprise Action link and test evidence, guards, immutability, rollback."""

from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_postgres import DSN, validated_test_dsn
from test_capability_invocation import action_command
from test_conversation_action_confirmation import StartActionScenario
from test_conversation_action_execution import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_execution import (
    action_execution_database as action_execution_database,
)
from test_conversation_action_execution import agent_database as agent_database
from test_conversation_action_execution import conversation_database as conversation_database
from test_conversation_action_execution import database as database
from test_conversation_action_execution import entry_database as entry_database
from test_conversation_action_execution import modeling_database as modeling_database
from test_conversation_action_execution import publication_database as publication_database
from test_conversation_action_execution import routing_database as routing_database
from test_conversation_action_execution import runtime_database as runtime_database
from test_conversation_action_execution import start_action_scenario as start_action_scenario
from test_conversation_action_execution import turn_database as turn_database
from test_conversation_action_migrations import confirmed_start

from agent_platform_api.agent.publication import PublicationTest
from agent_platform_api.capability.invocation import (
    InvocationConversationAction,
    InvocationLedger,
    InvocationPublicationTest,
)
from agent_platform_api.capability.provider import ProviderResult
from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)
from agent_platform_api.persistence.invocation_migrations import InvocationMigrationRunner
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.persistence.publication_repository import PostgresPublicationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def enterprise_database(action_execution_database: str) -> Iterator[str]:
    InvocationMigrationRunner(action_execution_database).up()
    EnterpriseActionMigrationRunner(action_execution_database).up()
    try:
        yield action_execution_database
    finally:
        assert DSN is not None
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "DROP TABLE IF EXISTS platform_agent.enterprise_action_executions CASCADE"
            )
            connection.execute(
                "DROP TABLE IF EXISTS platform_publication.enterprise_action_executions CASCADE"
            )
            connection.execute(
                "ALTER TABLE platform_publication.execution_evidence "
                "DROP COLUMN IF EXISTS enterprise_action_id"
            )
            for name in (
                "platform_agent.enterprise_action_execution_source_guard",
                "platform_publication.enterprise_action_execution_source_guard",
                "platform_publication.register_enterprise_action_execution",
            ):
                connection.execute(f"DROP FUNCTION IF EXISTS {name}()")
        InvocationMigrationRunner(action_execution_database).down()


def unknown_invocation(dsn: str, **changes: object) -> UUID:
    ledger = InvocationLedger(PostgresInvocationRepository(dsn))
    command = action_command().model_copy(
        update={"instance_id": None, "node_id": None, "idempotency_key": str(uuid4()), **changes}
    )
    value = ledger.enqueue(command)
    ledger.begin(value.id)
    ledger.observe(value.id, ProviderResult(outcome="result_unknown", code="timeout"))
    return value.id


def test_the_migration_is_replayable_and_registers_enterprise_evidence_columns(
    enterprise_database: str,
) -> None:
    runner = EnterpriseActionMigrationRunner(enterprise_database)
    runner.up()
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
    with psycopg.connect(enterprise_database) as connection:
        row = connection.execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema="
            "'platform_publication' AND table_name='execution_evidence' "
            "AND column_name='enterprise_action_id'"
        ).fetchone()
    assert row == (1,)


def test_publication_test_evidence_is_guarded_registered_immutable_and_blocks_rollback(
    enterprise_database: str, start_action_scenario: StartActionScenario
) -> None:
    source = start_action_scenario.source
    candidate, actor = source.candidate, source.subject
    request = uuid4()
    reference = InvocationPublicationTest(candidate_id=candidate.id, request_id=request)
    command_changes: dict[str, object] = {
        "origin": "publication_test",
        "publication_test": reference,
        "initiated_by": actor.id,
    }
    invocation_id = unknown_invocation(enterprise_database, **command_changes)
    repository = PostgresPublicationRepository(enterprise_database)
    now = datetime.now(UTC)

    def test(identifier: UUID, who: UUID = actor.id, digest: str | None = None) -> PublicationTest:
        return PublicationTest(
            id=identifier,
            candidate_id=candidate.id,
            digest=digest or candidate.digest,
            state="failed",
            execution_ref=identifier,
            actor_id=who,
            trace_id=uuid4(),
            created_at=now,
            failure_code="enterprise_action_result_unknown",
        )

    with pytest.raises(psycopg.errors.CheckViolation):
        repository.record_enterprise_action_test(test(invocation_id, who=uuid4()), "result_unknown")
    with pytest.raises(psycopg.errors.CheckViolation):
        repository.record_enterprise_action_test(test(invocation_id), "verified")
    with pytest.raises(psycopg.errors.CheckViolation):
        repository.record_enterprise_action_test(test(uuid4()), "result_unknown")

    repository.record_enterprise_action_test(test(invocation_id), "result_unknown")
    stored = repository.find_test(invocation_id)
    assert stored is not None and stored.failure_code == "enterprise_action_result_unknown"
    with psycopg.connect(enterprise_database) as connection:
        evidence = connection.execute(
            "SELECT kind,enterprise_action_id,action_id,query_id FROM "
            "platform_publication.execution_evidence WHERE id=%s",
            (invocation_id,),
        ).fetchone()
        assert evidence == ("action", invocation_id, None, None)
        for statement in (
            "UPDATE platform_publication.enterprise_action_executions SET digest=digest",
            "DELETE FROM platform_publication.enterprise_action_executions",
        ):
            with pytest.raises(psycopg.errors.Error):
                connection.execute(statement)
            connection.rollback()
    with pytest.raises(psycopg.errors.Error, match="retain enterprise Action evidence"):
        EnterpriseActionMigrationRunner(enterprise_database).down()


def test_a_test_must_name_a_publication_test_invocation_of_the_same_candidate(
    enterprise_database: str, start_action_scenario: StartActionScenario
) -> None:
    source = start_action_scenario.source
    candidate, actor = source.candidate, source.subject
    foreign = InvocationPublicationTest(candidate_id=uuid4(), request_id=uuid4())
    invocation_id = unknown_invocation(
        enterprise_database,
        origin="publication_test",
        publication_test=foreign,
        initiated_by=actor.id,
    )
    payload = {
        "id": str(invocation_id),
        "candidate_id": str(candidate.id),
        "digest": candidate.digest,
        "actor_id": str(actor.id),
        "invocation_state": "result_unknown",
    }
    with (
        psycopg.connect(enterprise_database) as connection,
        pytest.raises(psycopg.errors.CheckViolation),
    ):
        connection.execute(
            "INSERT INTO platform_publication.enterprise_action_executions "
            "(id,candidate_id,digest,actor_id,payload) VALUES (%s,%s,%s,%s,%s)",
            (invocation_id, candidate.id, candidate.digest, actor.id, Jsonb(payload)),
        )


def test_the_conversation_link_requires_the_matching_confirmation_and_key(
    enterprise_database: str, start_action_scenario: StartActionScenario
) -> None:
    offer, confirmation = confirmed_start(start_action_scenario)
    owner = confirmation.owner_id
    reference = InvocationConversationAction(
        conversation_id=confirmation.conversation_id,
        offer_id=offer.id,
        confirmation_id=confirmation.id,
    )
    common: dict[str, object] = {
        "origin": "conversation_action",
        "conversation_action": reference,
        "initiated_by": owner,
        "business_id": offer.capability.business_id,
        "business_version_id": offer.capability.business_version_id,
    }
    wrong_key = unknown_invocation(enterprise_database, **common)
    right = unknown_invocation(
        enterprise_database, idempotency_key=f"conversation-action:{confirmation.id}", **common
    )

    def link(capability_invocation_id: UUID) -> None:
        link_id = uuid4()
        payload = {
            "id": str(link_id),
            "invocation_id": str(confirmation.id),
            "offer_id": str(offer.id),
            "owner_id": str(owner),
            "capability_invocation_id": str(capability_invocation_id),
            "integrity_hash": "a" * 64,
        }
        with psycopg.connect(enterprise_database) as connection:
            connection.execute(
                "INSERT INTO platform_agent.enterprise_action_executions "
                "(id,invocation_id,offer_id,owner_id,capability_invocation_id,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    link_id,
                    confirmation.id,
                    offer.id,
                    owner,
                    capability_invocation_id,
                    "a" * 64,
                    Jsonb(payload),
                ),
            )

    with pytest.raises(psycopg.errors.CheckViolation):
        link(wrong_key)
    link(right)
    with pytest.raises(psycopg.errors.UniqueViolation):
        link(right)
    with psycopg.connect(enterprise_database) as connection:
        for statement in (
            "UPDATE platform_agent.enterprise_action_executions SET offer_id=offer_id",
            "DELETE FROM platform_agent.enterprise_action_executions",
        ):
            with pytest.raises(psycopg.errors.Error):
                connection.execute(statement)
            connection.rollback()


def test_a_verification_proof_is_never_the_candidate_test_or_a_pending_test(
    enterprise_database: str, start_action_scenario: StartActionScenario
) -> None:
    source = start_action_scenario.source
    reference = InvocationPublicationTest(candidate_id=source.candidate.id, request_id=uuid4())
    changes: dict[str, object] = {
        "origin": "publication_test",
        "publication_test": reference,
        "initiated_by": source.subject.id,
    }
    write = unknown_invocation(enterprise_database, **changes)
    proof = unknown_invocation(
        enterprise_database, idempotency_key=f"verify.{write}.1.x", **changes
    )
    repository = PostgresInvocationRepository(enterprise_database)
    found = repository.find_publication_test(reference.candidate_id, reference.request_id)
    assert found is not None and found.id == write
    assert proof not in repository.pending_action_tests()
    assert proof not in repository.pending_publication_tests()
    assert write in repository.pending_action_tests()


def test_a_conversation_verification_proof_is_never_a_pending_conversation_action(
    enterprise_database: str, start_action_scenario: StartActionScenario
) -> None:
    offer, confirmation = confirmed_start(start_action_scenario)
    reference = InvocationConversationAction(
        conversation_id=confirmation.conversation_id,
        offer_id=offer.id,
        confirmation_id=confirmation.id,
    )
    changes: dict[str, object] = {
        "origin": "conversation_action",
        "conversation_action": reference,
        "initiated_by": confirmation.owner_id,
        "business_id": offer.capability.business_id,
        "business_version_id": offer.capability.business_version_id,
    }
    original = unknown_invocation(enterprise_database, **changes)
    unknown_proof = unknown_invocation(
        enterprise_database, idempotency_key=f"verify.{original}.1.a", **changes
    )
    ledger = InvocationLedger(PostgresInvocationRepository(enterprise_database))
    command = action_command().model_copy(
        update={
            "instance_id": None,
            "node_id": None,
            "idempotency_key": f"verify.{original}.1.b",
            **changes,
        }
    )
    queued_proof = ledger.enqueue(command).id
    pending = PostgresInvocationRepository(enterprise_database).pending_conversation_actions()
    assert original in pending
    assert unknown_proof not in pending and queued_proof not in pending
