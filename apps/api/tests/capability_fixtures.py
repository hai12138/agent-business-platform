from uuid import UUID, uuid4

from agent_platform_api.capability.contracts import (
    CapabilityContract,
    ProviderReference,
    ValueSchema,
)
from agent_platform_api.capability.domain import Capability, CapabilityKind
from agent_platform_api.capability.ports import ContractTestResult
from agent_platform_api.capability.service import CapabilityRegistry


class ControlledContractTest:
    def __init__(self, passed: bool = True) -> None:
        self.passed = passed

    def test(self, contract: CapabilityContract) -> ContractTestResult:
        return ContractTestResult(
            passed=self.passed,
            code="verified" if self.passed else "verification_failed",
            evidence_ref="fixture:controlled-test",
        )


def query_contract(source_id: UUID) -> CapabilityContract:
    return CapabilityContract(
        kind="Query",
        semantics="Read a controlled record",
        side_effect="none",
        risk="low",
        classification="Internal",
        authorization_action="query",
        provider=ProviderReference(source_id=source_id, binding_id=uuid4(), revision=1),
        environment="TEST",
        input_schema=ValueSchema(type="object"),
        output_schema=ValueSchema(type="object"),
        intent="sync",
        timeout_seconds=5,
    )


def published_query(registry: CapabilityRegistry) -> Capability:
    actor, trace, source = uuid4(), uuid4(), uuid4()
    detected = registry.detect(
        name="Controlled lookup",
        kind=CapabilityKind.QUERY,
        source_id=source,
        actor_id=actor,
        trace_id=trace,
    )
    registry.configure(detected.id, 1, query_contract(source), actor_id=actor, trace_id=trace)
    registry.review(detected.id, 1, actor_id=actor, trace_id=trace)
    registry.test(detected.id, 1, actor_id=actor, trace_id=trace)
    return registry.publish(detected.id, 1, actor_id=actor, trace_id=trace)
