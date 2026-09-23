from uuid import uuid4

import pytest
from capability_fixtures import query_contract
from test_access_postgres import DSN
from test_capability_invocation import action_command
from test_capability_invocation import invocation_database as invocation_database

from agent_platform_api.capability.contracts import (
    CapabilityReference,
    ResultVerification,
    ValueSchema,
)
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.invocation import InvocationLedger
from agent_platform_api.capability.mapping import FieldMapping, MappingDefinition
from agent_platform_api.capability.provider import ProviderResult
from agent_platform_api.capability.verification import VerificationPlan
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize(
    "scenario",
    [
        "verified",
        "wrong_correlation",
        "wrong_instance",
        "wrong_version",
        "incomplete",
        "predicate_false",
    ],
)
def test_unknown_action_resolves_only_from_exact_correlated_durable_query(
    invocation_database: str,
    scenario: str,
) -> None:
    ledger = InvocationLedger(PostgresInvocationRepository(invocation_database))
    query_reference = CapabilityReference(capability_id=uuid4(), version=2)
    original = action_command()
    predicate = ResultVerification(
        field_path=("applied",),
        expected=True,
        query=query_reference,
        query_input=MappingDefinition(
            fields=(FieldMapping(source=("invocation_id",), target="key"),)
        ),
        query_output=MappingDefinition(
            fields=(FieldMapping(source=("applied",), target="applied"),)
        ),
        query_correlation_path=("key",),
    )
    original = original.model_copy(
        update={"contract": original.contract.model_copy(update={"verification": predicate})}
    )
    pending = ledger.enqueue(original)
    ledger.begin(pending.id)
    held = ledger.observe(pending.id, ProviderResult(outcome="result_unknown", code="timeout"))
    query = query_contract(original.contract.provider.source_id).model_copy(
        update={
            "input_schema": ValueSchema(
                type="object", properties={"key": ValueSchema(type="string")}, required=("key",)
            ),
            "output_schema": ValueSchema(
                type="object",
                properties={
                    "key": ValueSchema(type="string"),
                    "applied": ValueSchema(type="boolean"),
                },
                required=("key", "applied"),
            ),
        }
    )
    command = VerificationPlan().command(held, query)
    assert command.capability == query_reference
    assert command.input == {"key": str(held.id)}
    if scenario == "wrong_instance":
        command = command.model_copy(update={"instance_id": uuid4()})
    if scenario == "wrong_version":
        command = command.model_copy(
            update={"capability": query_reference.model_copy(update={"version": 3})}
        )
    proof = ledger.enqueue(command)
    if scenario == "incomplete":
        with pytest.raises(CapabilityConflict, match="verification_query_incomplete"):
            ledger.verify(held.id, proof.id, expected_revision=held.revision)
        assert len(ledger.events(held.id)) == 3
        return
    ledger.begin(proof.id)
    ledger.observe(
        proof.id,
        ProviderResult(
            outcome="response",
            code="read_back",
            output={
                "key": str(uuid4()) if scenario == "wrong_correlation" else str(held.id),
                "applied": scenario != "predicate_false",
            },
        ),
    )
    if scenario.startswith("wrong_"):
        with pytest.raises(CapabilityConflict, match="verification_.*_mismatch"):
            ledger.verify(held.id, proof.id, expected_revision=held.revision)
        assert ledger.get(held.id) == held
        assert len(ledger.events(held.id)) == 3
        return
    resolved = ledger.verify(held.id, proof.id, expected_revision=held.revision)
    if scenario == "predicate_false":
        assert resolved == held
        assert ledger.events(held.id)[-1].operation == "invocation.verification_inconclusive"
        repeated = ledger.verify(held.id, proof.id, expected_revision=held.revision)
        assert repeated == held and len(ledger.events(held.id)) == 4
        fresh_command = VerificationPlan().command(held, query, attempt_id=uuid4())
        fresh = ledger.enqueue(fresh_command)
        assert fresh.id != proof.id
        ledger.begin(fresh.id)
        ledger.observe(
            fresh.id,
            ProviderResult(
                outcome="response",
                code="read_back",
                output={"key": str(held.id), "applied": True},
            ),
        )
        assert ledger.verify(held.id, fresh.id, expected_revision=held.revision).state == "verified"
        assert ledger.begin(held.id) is None
        return
    assert resolved.state == "verified" and resolved.output == {"applied": True}
    assert ledger.verify(held.id, proof.id, expected_revision=held.revision) == resolved
    assert ledger.events(held.id)[-1].related_invocation_id == proof.id
    assert ledger.begin(held.id) is None
