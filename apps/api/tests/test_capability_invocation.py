from collections.abc import Iterator
from uuid import uuid4

import pytest
from capability_fixtures import query_contract
from test_access_postgres import DSN, validated_test_dsn

from agent_platform_api.capability.contracts import (
    CapabilityReference,
    ResultVerification,
    ValueSchema,
)
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.invocation import InvocationCommand, InvocationLedger
from agent_platform_api.capability.provider import ProviderResult
from agent_platform_api.persistence.invocation_migrations import InvocationMigrationRunner
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def invocation_database() -> Iterator[str]:
    assert DSN is not None
    dsn = validated_test_dsn(DSN)
    runner = InvocationMigrationRunner(dsn)
    runner.up()
    try:
        yield dsn
    finally:
        runner.down()


def action_command() -> InvocationCommand:
    contract = query_contract(uuid4()).model_copy(
        update={
            "kind": "Action",
            "side_effect": "external_write",
            "authorization_action": "action",
            "idempotency": "provider_key",
            "verification": ResultVerification(field_path=("applied",), expected=True),
            "input_schema": ValueSchema(
                type="object",
                properties={"value": ValueSchema(type="integer")},
                required=("value",),
            ),
            "output_schema": ValueSchema(
                type="object",
                properties={"applied": ValueSchema(type="boolean")},
                required=("applied",),
            ),
        }
    )
    return InvocationCommand(
        capability=CapabilityReference(capability_id=uuid4(), version=1),
        contract=contract,
        business_id=uuid4(),
        business_version_id=uuid4(),
        deployment_id=uuid4(),
        instance_id=uuid4(),
        node_id="external-step",
        service_identity_id=uuid4(),
        initiated_by=uuid4(),
        trace_id=uuid4(),
        idempotency_key="same-logical-command",
        input={"value": 7},
        classifications=("Internal",),
    )


def test_durable_idempotency_and_changed_payload_conflict(invocation_database: str) -> None:
    ledger = InvocationLedger(PostgresInvocationRepository(invocation_database))
    command = action_command()
    first = ledger.enqueue(command)
    restarted = InvocationLedger(PostgresInvocationRepository(invocation_database))
    assert restarted.enqueue(command.model_copy(update={"trace_id": uuid4()})).id == first.id
    with pytest.raises(CapabilityConflict, match="idempotency_conflict"):
        restarted.enqueue(command.model_copy(update={"input": {"value": 8}}))
    assert len(restarted.events(first.id)) == 1


def test_crash_recovery_holds_unknown_and_never_restarts_action(invocation_database: str) -> None:
    ledger = InvocationLedger(PostgresInvocationRepository(invocation_database))
    first = ledger.enqueue(action_command())
    dispatched = ledger.begin(first.id)
    assert dispatched is not None
    assert dispatched.state == "dispatching"
    assert ledger.begin(first.id) is None
    restarted = InvocationLedger(PostgresInvocationRepository(invocation_database))
    recovered = restarted.recover(first.id, observed_revision=dispatched.revision)
    assert recovered.state == "result_unknown"
    assert restarted.begin(first.id) is None
    assert restarted.enqueue(first.command).id == first.id
    assert [event.operation for event in restarted.events(first.id)] == [
        "invocation.queued",
        "invocation.dispatched",
        "invocation.interrupted",
    ]


def test_http_response_needs_business_predicate_and_late_result_is_evidence_only(
    invocation_database: str,
) -> None:
    ledger = InvocationLedger(PostgresInvocationRepository(invocation_database))
    first = ledger.enqueue(action_command())
    claimed = ledger.begin(first.id)
    assert claimed is not None
    unknown = ledger.observe(
        first.id, ProviderResult(outcome="response", code="http_200", output={"applied": False})
    )
    assert unknown.state == "result_unknown"
    late = ledger.observe(
        first.id, ProviderResult(outcome="response", code="http_200", output={"applied": True})
    )
    assert late.state == "result_unknown"
    assert len(ledger.events(first.id)) == 4
    second = ledger.enqueue(action_command())
    assert ledger.begin(second.id) is not None
    verified = ledger.observe(
        second.id, ProviderResult(outcome="response", code="http_200", output={"applied": True})
    )
    assert verified.state == "verified"
    assert verified.output == {"applied": True}
    assert (
        ledger.observe(second.id, ProviderResult(outcome="failure", code="late_failure")).state
        == "verified"
    )


def test_ledger_repository_cannot_rewrite_original_command(invocation_database: str) -> None:
    repository = PostgresInvocationRepository(invocation_database)
    ledger = InvocationLedger(repository)
    first = ledger.enqueue(action_command())
    event = ledger.events(first.id)[0].model_copy(update={"id": uuid4(), "revision": 2})
    with pytest.raises(CapabilityConflict):
        repository.save(
            first.model_copy(update={"revision": 2, "command": action_command()}),
            event,
            first.revision,
        )
    assert ledger.get(first.id) == first
    assert len(ledger.events(first.id)) == 1


def test_concurrent_enqueue_and_claim_dispatch_only_once(invocation_database: str) -> None:
    from concurrent.futures import ThreadPoolExecutor

    command = action_command()

    def enqueue() -> object:
        return (
            InvocationLedger(PostgresInvocationRepository(invocation_database)).enqueue(command).id
        )

    with ThreadPoolExecutor(max_workers=4) as workers:
        ids = tuple(workers.map(lambda _: enqueue(), range(4)))
    assert len(set(ids)) == 1
    ledger = InvocationLedger(PostgresInvocationRepository(invocation_database))
    first = ledger.enqueue(command)
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = tuple(
            workers.map(
                lambda _: InvocationLedger(PostgresInvocationRepository(invocation_database)).begin(
                    first.id
                ),
                range(4),
            )
        )
    assert sum(result is not None for result in results) == 1
    assert len(ledger.events(first.id)) == 2


def test_invocation_migration_restricts_down_and_reapplies(invocation_database: str) -> None:
    import psycopg

    ledger = InvocationLedger(PostgresInvocationRepository(invocation_database))
    value = ledger.enqueue(action_command())
    runner = InvocationMigrationRunner(invocation_database)
    runner.up()
    with psycopg.connect(invocation_database) as connection:
        connection.execute("""CREATE TABLE public.s4_invocation_rollback_reference (
            id uuid REFERENCES platform_capability_runtime.invocations(id))""")
        connection.execute(
            "INSERT INTO public.s4_invocation_rollback_reference VALUES (%s)", (value.id,)
        )
    try:
        with pytest.raises(psycopg.Error):
            runner.down()
        assert ledger.get(value.id) == value
        assert len(ledger.events(value.id)) == 1
    finally:
        with psycopg.connect(invocation_database) as connection:
            connection.execute("DROP TABLE public.s4_invocation_rollback_reference")
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
