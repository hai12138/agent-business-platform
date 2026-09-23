from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_capability_invocation import action_command
from test_capability_invocation import invocation_database as invocation_database

from agent_platform_api.capability.compensation import CompensationPlan
from agent_platform_api.capability.contracts import CapabilityReference, ValueSchema
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.invocation import InvocationLedger
from agent_platform_api.capability.mapping import FieldMapping, MappingDefinition
from agent_platform_api.capability.provider import ProviderResult
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize("scenario", ["verified", "unknown", "non_compensatable"])
def test_compensation_is_exact_separate_and_never_erases_original_effect(
    invocation_database: str,
    scenario: str,
) -> None:
    ledger = InvocationLedger(PostgresInvocationRepository(invocation_database))
    command = action_command()
    reference = CapabilityReference(capability_id=uuid4(), version=1)
    if scenario != "non_compensatable":
        command = command.model_copy(
            update={
                "contract": command.contract.model_copy(
                    update={
                        "compensatable": True,
                        "compensation": reference,
                        "compensation_input": MappingDefinition(
                            fields=(FieldMapping(source=("invocation_id",), target="originalKey"),)
                        ),
                    }
                )
            }
        )
    original = ledger.enqueue(command)
    ledger.begin(original.id)
    original = ledger.observe(
        original.id,
        ProviderResult(
            outcome="result_unknown" if scenario == "unknown" else "response",
            code="observed",
            output={"applied": True},
        ),
    )
    target = action_command().contract.model_copy(
        update={
            "input_schema": ValueSchema(
                type="object",
                properties={"originalKey": ValueSchema(type="string")},
                required=("originalKey",),
            ),
        }
    )
    if scenario != "verified":
        with pytest.raises(CapabilityConflict, match="compensation_unavailable"):
            CompensationPlan().command(original, target)
        assert ledger.get(original.id) == original
        return
    compensation_command = CompensationPlan().command(original, target)
    assert compensation_command.input == {"originalKey": str(original.id)}
    assert compensation_command.capability == reference
    compensation = ledger.enqueue(compensation_command)
    ledger.link_compensation(original.id, compensation.id)
    ledger.link_compensation(original.id, compensation.id)
    ledger.begin(compensation.id)
    ledger.observe(compensation.id, ProviderResult(outcome="result_unknown", code="timeout"))
    assert ledger.enqueue(compensation_command).id == compensation.id
    assert ledger.begin(compensation.id) is None
    assert ledger.get(original.id) == original
    links = [
        item
        for item in ledger.events(original.id)
        if item.operation == "invocation.compensation_requested"
    ]
    assert len(links) == 1 and links[0].related_invocation_id == compensation.id
