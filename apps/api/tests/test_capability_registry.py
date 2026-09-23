from uuid import uuid4

import pytest

from agent_platform_api.capability.domain import CapabilityKind, CapabilityState
from agent_platform_api.capability.in_memory import InMemoryCapabilityRepository
from agent_platform_api.capability.service import CapabilityRegistry


def test_candidate_requires_review_and_matching_successful_test_before_publish() -> None:
    from agent_platform_api.capability.contracts import (
        CapabilityContract,
        ProviderReference,
        ValueSchema,
    )
    from agent_platform_api.capability.errors import CapabilityConflict
    from agent_platform_api.capability.ports import ContractTestResult

    class ControlledTestProvider:
        def test(self, contract: CapabilityContract) -> ContractTestResult:
            return ContractTestResult(passed=True, code="verified", evidence_ref="fixture:test-1")

    registry = CapabilityRegistry(InMemoryCapabilityRepository(), ControlledTestProvider())
    actor, trace, source = uuid4(), uuid4(), uuid4()
    value = registry.detect(
        name="Controlled lookup",
        kind=CapabilityKind.QUERY,
        source_id=source,
        actor_id=actor,
        trace_id=trace,
    )
    contract = CapabilityContract(
        kind="Query",
        semantics="Read inventory by identifier",
        side_effect="none",
        risk="low",
        classification="Internal",
        authorization_action="query",
        provider=ProviderReference(source_id=source, binding_id=uuid4(), revision=1),
        environment="TEST",
        input_schema=ValueSchema(type="object"),
        output_schema=ValueSchema(type="object"),
        intent="sync",
        timeout_seconds=5,
    )
    candidate = registry.configure(value.id, 1, contract, actor_id=actor, trace_id=trace)
    assert candidate.state is CapabilityState.CANDIDATE
    with pytest.raises(CapabilityConflict, match="review_and_test_required"):
        registry.publish(value.id, 1, actor_id=actor, trace_id=trace)
    registry.review(value.id, 1, actor_id=actor, trace_id=trace)
    tested = registry.test(value.id, 1, actor_id=actor, trace_id=trace)
    assert tested.state is CapabilityState.TEST
    assert tested.test_evidence is not None and tested.test_evidence.passed
    published = registry.publish(value.id, 1, actor_id=actor, trace_id=trace)
    assert published.invocable
    assert published.contract == contract
    with pytest.raises(CapabilityConflict, match="immutable"):
        registry.configure(value.id, 1, contract, actor_id=actor, trace_id=trace)
    assert registry.get(value.id).contract_digest == published.contract_digest


def test_discovery_creates_retrievable_candidate_not_execution_authority() -> None:
    registry = CapabilityRegistry(InMemoryCapabilityRepository())
    detected = registry.detect(
        name="Lookup inventory",
        kind=CapabilityKind.QUERY,
        source_id=uuid4(),
        actor_id=uuid4(),
        trace_id=uuid4(),
    )
    assert registry.get(detected.id) == detected
    assert detected.state is CapabilityState.DETECTED
    assert detected.version == 1
    assert not detected.invocable
    assert registry.list() == (detected,)


def test_exact_versions_disable_and_deprecate_preserve_published_history() -> None:
    from capability_fixtures import ControlledContractTest, published_query

    from agent_platform_api.capability.errors import CapabilityConflict

    registry = CapabilityRegistry(InMemoryCapabilityRepository(), ControlledContractTest())
    first = published_query(registry)
    actor, trace = uuid4(), uuid4()
    second = registry.revise(first.id, 1, actor_id=actor, trace_id=trace)
    assert second.id == first.id and second.version == 2
    assert second.state is CapabilityState.CANDIDATE
    assert second.test_evidence is None and second.published_at is None
    deprecated = registry.deprecate(first.id, 1, actor_id=actor, trace_id=trace)
    assert deprecated.invocable
    with pytest.raises(CapabilityConflict, match="binding_requires_published"):
        registry.resolve(first.id, 1, for_binding=True)
    assert registry.resolve(first.id, 1).contract_digest == first.contract_digest
    registry.disable(first.id, 1, actor_id=actor, trace_id=trace)
    with pytest.raises(CapabilityConflict, match="capability_not_invocable"):
        registry.resolve(first.id, 1)
    assert registry.get(first.id).contract == first.contract
    assert registry.get(first.id, 2) == second


def test_failed_test_and_contract_edit_cannot_reuse_publication_evidence() -> None:
    from capability_fixtures import ControlledContractTest, query_contract

    from agent_platform_api.capability.errors import CapabilityConflict

    registry = CapabilityRegistry(InMemoryCapabilityRepository(), ControlledContractTest(False))
    actor, trace, source = uuid4(), uuid4(), uuid4()
    detected = registry.detect(
        name="Not verified",
        kind=CapabilityKind.QUERY,
        source_id=source,
        actor_id=actor,
        trace_id=trace,
    )
    registry.configure(detected.id, 1, query_contract(source), actor_id=actor, trace_id=trace)
    registry.review(detected.id, 1, actor_id=actor, trace_id=trace)
    registry.test(detected.id, 1, actor_id=actor, trace_id=trace)
    with pytest.raises(CapabilityConflict, match="review_and_test_required"):
        registry.publish(detected.id, 1, actor_id=actor, trace_id=trace)
    edited = registry.configure(
        detected.id, 1, query_contract(source), actor_id=actor, trace_id=trace
    )
    assert edited.test_evidence is None and edited.state is CapabilityState.CANDIDATE
    with pytest.raises(CapabilityConflict, match="review_required"):
        registry.test(detected.id, 1, actor_id=actor, trace_id=trace)
