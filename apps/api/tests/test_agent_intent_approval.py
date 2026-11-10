"""CR-PLATFORM-SIMPLIFY-001 3b-3b: per-Agent approved-model resolution.

Memory-only ports; no DB, socket or real provider call. The OpenAI-compatible
case runs the same loopback fake transport as every other intent test.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import pytest
from dsh_integration_support import FIXTURE_KEY, IntegrationCase
from pydantic import SecretStr
from test_agent_context import frozen_agent
from test_agent_intent_provider import Case, IntentWire, Records, configured, record
from test_agent_intent_provider import case as case
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline
from test_model_qualification import runtime as runtime

from agent_platform_api.agent.context import (
    CapabilityContext,
    ContextBuilder,
    LayeredContext,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.intent_workload import routing_workload
from agent_platform_api.agent.model_policy import AgentTestModelPolicies
from agent_platform_api.agent.routing_domain import RoutingClaim
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.domain import (
    CredentialError,
    ProvisionCredential,
)
from agent_platform_api.model_governance.domain import (
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
)
from agent_platform_api.provider_boundary import (
    AGENT_INTENT_EXECUTION_PROFILE,
    OpenAICompatibleOptions,
)
from agent_platform_api.provider_execution.agent_intent import (
    AgentIntentModelScope,
    RealAgentIntentProvider,
)
from agent_platform_api.provider_execution.configured_model import ModelExecutionPolicy
from agent_platform_api.provider_execution.domain import ExecutionError
from agent_platform_api.provider_execution.governed_agent import (
    GovernedAgentPolicyResolver,
)
from agent_platform_api.provider_execution.probe_confirmation import (
    ConfirmConnectionProbe,
)

FUTURE = datetime.now(UTC) + timedelta(days=1)


def _openai_options() -> OpenAICompatibleOptions:
    return OpenAICompatibleOptions(
        model_type="Chat",
        model="synthetic-openai",
        max_tokens=512,
        input_minor_units_per_million=1000,
        output_minor_units_per_million=2000,
        price_reference=ResourceReference(resource_id=uuid4(), version="1"),
        price_valid_until=FUTURE,
        json_mode=True,
    )


def _openai_registry(record: MetadataRecord) -> MetadataRecord:
    config = record.configuration
    assert isinstance(config, ModelConfiguration)
    return record.model_copy(
        update={
            "configuration": config.model_copy(
                update={
                    "name": "Synthetic OpenAI model",
                    "provider": "ExampleProvider",
                    "model_id": "synthetic-openai",
                    "endpoint": "http://127.0.0.1:9/v1",
                    "location": "local",
                }
            )
        }
    )


def _openai_policy(case: IntegrationCase) -> ModelExecutionPolicy:
    return ModelExecutionPolicy(
        id=uuid4(),
        purpose="configured_model_execution",
        registry_id=case.registry_id,
        execution_approval_reference="Synthetic business approval",
        allow_analyst=True,
        allow_agent=True,
        provider_name="ExampleProvider",
        protocol="openai-compatible/1",
        endpoint="http://127.0.0.1:9/v1",
        provider=ResourceReference(resource_id=uuid4(), version="1"),
        destination=ResourceReference(resource_id=case.destination, version="1"),
        budget=ResourceReference(resource_id=uuid4(), version="1"),
        currency="USD",
        max_cost_minor_units=10,
        total_minor_units=20,
        attempt_limit=2,
        deepseek=None,
        openai_compatible=_openai_options(),
        embedding=None,
        allowed_addresses=("127.0.0.1", "::1"),
        expires_at=FUTURE,
        approved_by=str(case.actor.id),
        approval_reference="No real request authorized",
    )


@pytest.fixture
def openai_case(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[MemoryRuntime, AgentIntentModelScope, LayeredContext, RoutingClaim]:
    case = IntegrationCase()
    registry_record = case.credential_repository.record
    case.credential_repository.record = _openai_registry(registry_record)
    case.credentials.provision(
        case.registry_id,
        ProvisionCredential(
            expected_revision=registry_record.revision,
            secret=SecretStr(FIXTURE_KEY),
            reason="Synthetic OpenAI rebind",
            idempotency_key=uuid4(),
        ),
        case.actor,
        uuid4(),
    )
    policy = _openai_policy(case)
    rt = MemoryRuntime(case, policy)
    binding = case.credential_repository.binding
    registry_record = case.credential_repository.record
    assert binding is not None
    model = ResourceReference(
        resource_id=case.registry_id, version=str(binding.registry_revision)
    )
    actor = case.actor.id
    parent = record(
        PolicyConfiguration(
            name="Synthetic Agent runtime parent",
            scope="platform",
            pool="agent_runtime",
            environment="TEST",
            data_location="local",
            cloud_fallback=False,
            bindings={"fast": model},
        ),
        actor,
    )
    agent = frozen_agent()
    agent_policy = record(
        PolicyConfiguration(
            name="Synthetic Agent policy",
            scope="agent",
            pool="agent_runtime",
            environment="TEST",
            agent_id=agent.agent_id,
            parent_policy=ResourceReference(resource_id=parent.id, version="1"),
            data_location="local",
            cloud_fallback=False,
            bindings={"fast": model},
        ),
        actor,
    )
    # _build_offer's synthesized exact-model policy record, needed by _current_platform.
    now = datetime.now(UTC)
    synthesized = MetadataRecord(
        id=uuid5(
            NAMESPACE_URL,
            f"model-binding:{case.registry_id}:{registry_record.revision}:{binding.generation}",
        ),
        revision=1,
        selected_revision=1,
        configuration=PolicyConfiguration(
            name="Exact model configuration",
            scope="platform",
            pool="platform_ai",
            environment="TEST",
            data_location="local",
            cloud_fallback=False,
            bindings={
                "business_modeling": ResourceReference(
                    resource_id=case.registry_id, version=str(registry_record.revision)
                )
            },
        ),
        actor_id=case.actor.id,
        trace_id=uuid4(),
        created_at=now,
        updated_at=now,
        reason="Exact model execution binding",
    )
    rt.metadata = Records(  # type: ignore[assignment]
        rt, synthesized, parent, agent_policy
    )

    class Rows:
        def __init__(self, value: tuple[object, ...] | None) -> None:
            self.value = value

        def fetchone(self) -> tuple[object, ...] | None:
            return self.value

    class Connection:
        def execute(self, query: str, parameters: tuple[object, ...]) -> Rows:
            if "FROM platform_model_credentials.connection_test" in query:
                tests = [
                    item.result
                    for item in case.credential_repository.tests.values()
                    if (
                        item.result.registry_id,
                        item.result.registry_revision,
                        item.result.credential_generation,
                    )
                    == parameters
                ]
                tests.sort(key=lambda item: (item.created_at, item.id), reverse=True)
                return Rows((tests[0].id,) if tests else None)
            return Rows(None)

    @contextmanager
    def connection(_dsn: str) -> Iterator[Connection]:
        yield Connection()

    monkeypatch.setattr(
        "agent_platform_api.provider_execution.configured_model.platform_connection", connection
    )
    monkeypatch.setattr(
        "agent_platform_api.provider_execution.configuration_binding.ConfigurationBindings.ensure",
        lambda self, *args, **kwargs: None,
    )
    offer = rt.offer(case.registry_id, case.actor, uuid4())
    command = ConfirmConnectionProbe(
        expected_revision=offer.registry_revision,
        credential_generation=offer.credential_generation,
        idempotency_key=uuid4(),
        confirmed=True,
        offer_hash=snapshot_hash(offer.model_dump(mode="json")),
    )
    test = rt.confirm(case.registry_id, command, case.actor, uuid4())
    # confirm() hands dispatch to its worker thread; wait for the durable result.
    thread = rt.thread
    assert thread is not None
    thread.join(10)
    assert not thread.is_alive()
    finished = case.credential_repository.test(test.id)
    assert finished is not None and finished.result.status == "passed"

    reference = ResourceReference(resource_id=agent_policy.id, version="1")
    agent = configured(agent, model_policy=reference)
    selected = CapabilityContext(
        reference=agent.capabilities[0],
        name="Fictional work query",
        kind="Query",
        description="Reads synthetic current work only.",
    )
    context = ContextBuilder().build(
        agent=agent, capabilities=(selected,), user_input="Show my current fictional work"
    )
    claim = RoutingClaim(
        id=uuid4(),
        turn_id=uuid4(),
        conversation_id=uuid4(),
        owner_id=actor,
        agent_version_id=agent.id,
        agent_hash=agent.integrity_hash,
        message_id=uuid4(),
        input_hash="c" * 64,
        context_hash=snapshot_hash(context.model_dump(mode="json")),
        allowed=tuple(item.reference for item in context.layers[2].items),
        evidence_kind="real_provider",
        trace_id=uuid4(),
        created_at=datetime.now(UTC),
        integrity_hash="d" * 64,
    )
    scope = AgentIntentModelScope(
        agent_policy=reference, registry_id=case.registry_id, approved_by=actor
    )
    return rt, scope, context, claim


def _classify(
    rt: MemoryRuntime,
    scope: AgentIntentModelScope,
    context: Any,
    claim: RoutingClaim,
    wire: IntentWire,
) -> Any:
    provider = RealAgentIntentProvider(rt, lambda: scope, transport=wire)
    ledger = rt.case.ledger
    original = ledger.workload_current

    def workload(value: Any, admission: Any) -> bool:
        if value.source == "agent_intent":
            return value.source_id == claim.id
        return original(value, admission)

    ledger.workload_current = workload  # type: ignore[method-assign]
    with routing_workload(claim):
        return provider.classify(context)


def test_openai_compatible_agent_uses_platform_transport_loopback(
    openai_case: tuple[MemoryRuntime, AgentIntentModelScope, LayeredContext, RoutingClaim],
) -> None:
    rt, scope, context, claim = openai_case
    wire = IntentWire((UUID(int=10),))
    result = _classify(rt, scope, context, claim, wire)
    assert result.matching_publication_ids == (UUID(int=10),)
    (admission,) = [
        item
        for item in rt.case.state.data["admissions"].values()
        if item.configuration.execution_profile == AGENT_INTENT_EXECUTION_PROFILE
    ]
    assert admission.configuration.protocol == "openai-compatible/1"
    assert admission.configuration.openai_compatible is not None
    assert admission.configuration.evidence.policy == scope.agent_policy
    provider_claim = rt.case.ledger.claim(claim.id)
    assert provider_claim is not None and provider_claim.requested_by == claim.owner_id


def test_resolver_binds_each_agent_policy_to_its_approved_model(
    case: Case,
) -> None:
    resolver = GovernedAgentPolicyResolver(lambda: case.runtime)
    binding = resolver(case.scope.agent_policy)
    assert binding is not None
    assert binding.policy == case.scope.agent_policy
    assert binding.evidence_kind == "real_provider"
    assert binding.adapter_id == "deepseek-agent-intent"
    resolved = AgentTestModelPolicies((), resolver=resolver).resolve(
        case.scope.agent_policy,
        pool="agent_runtime",
        task="intent_classification",
        environment="TEST",
    )
    assert resolved.evidence.policy == case.scope.agent_policy
    assert resolved.evidence.evidence_kind == "real_provider"


def test_resolver_fails_closed_without_agent_purpose_or_approval(
    case: Case,
) -> None:
    resolver = GovernedAgentPolicyResolver(lambda: case.runtime)
    policies = AgentTestModelPolicies((), resolver=resolver)
    reference = case.scope.agent_policy
    rt = case.runtime
    base = rt.current_policy
    assert base is not None
    rt.current_policy = base.model_copy(update={"allow_agent": False})
    assert resolver(reference) is None
    with pytest.raises(AgentError, match="agent_model_policy_unresolved"):
        policies.resolve(
            reference,
            pool="agent_runtime",
            task="intent_classification",
            environment="TEST",
        )
    rt.current_policy = None  # type: ignore[assignment]
    assert resolver(reference) is None
    rt.current_policy = base
    assert resolver(reference) is not None


def test_resolver_rejects_non_agent_scope_and_missing_policy(case: Case) -> None:
    resolver = GovernedAgentPolicyResolver(lambda: case.runtime)
    with pytest.raises(AgentError, match="agent_model_policy_scope_mismatch"):
        resolver(ResourceReference(resource_id=case.parent.id, version="1"))
    missing = ResourceReference(resource_id=uuid4(), version="1")
    assert resolver(missing) is None
    disabled = case.agent_policy.model_copy(update={"disabled": True})
    case.runtime.metadata.records[case.agent_policy.id] = disabled  # type: ignore[attr-defined]
    assert resolver(case.scope.agent_policy) is None


def test_two_agent_policies_resolve_distinct_models(case: Case) -> None:
    """Each Agent version keeps its own approved model; no global single model."""
    rt = case.runtime
    records = rt.metadata
    assert isinstance(records, Records)
    other_registry = records.registry.record.model_copy(
        update={"id": uuid4(), "revision": 1, "selected_revision": 1}
    )
    other_registry = other_registry.model_copy(
        update={
            "configuration": other_registry.configuration.model_copy(
                update={"model_id": "deepseek-other"}
            )
        }
    )
    other_model = ResourceReference(
        resource_id=other_registry.id, version=str(other_registry.revision)
    )
    other_parent = record(
        PolicyConfiguration(
            name="Other Agent runtime parent",
            scope="platform",
            pool="agent_runtime",
            environment="TEST",
            data_location="cloud",
            cloud_fallback=False,
            bindings={"fast": other_model},
        ),
        case.runtime.case.actor.id,
    )
    other_agent = frozen_agent()
    other_policy_record = record(
        PolicyConfiguration(
            name="Other Agent policy",
            scope="agent",
            pool="agent_runtime",
            environment="TEST",
            agent_id=other_agent.agent_id,
            parent_policy=ResourceReference(resource_id=other_parent.id, version="1"),
            data_location="cloud",
            cloud_fallback=False,
            bindings={"fast": other_model},
        ),
        case.runtime.case.actor.id,
    )
    records.records[other_parent.id] = other_parent
    records.records[other_policy_record.id] = other_policy_record
    records.extra_registries[other_registry.id] = other_registry
    base_policy = rt.current_policy
    assert base_policy is not None
    other_model_policy = base_policy.model_copy(
        update={
            "registry_id": other_registry.id,
            "provider_name": other_registry.configuration.provider,
            "endpoint": other_registry.configuration.endpoint,
            "deepseek": base_policy.deepseek.model_copy(
                update={"model": "deepseek-other"}
            )
            if base_policy.deepseek is not None
            else None,
        }
    )
    policies = {case.scope.registry_id: base_policy, other_registry.id: other_model_policy}
    rt.policy = lambda registry_id: policies.get(registry_id)  # type: ignore[method-assign]
    resolver = GovernedAgentPolicyResolver(lambda: rt)
    other_reference = ResourceReference(resource_id=other_policy_record.id, version="1")
    first = resolver(case.scope.agent_policy)
    second = resolver(other_reference)
    assert first is not None and second is not None
    first_scope = first.provider.scope()  # type: ignore[attr-defined]
    second_scope = second.provider.scope()  # type: ignore[attr-defined]
    assert first_scope is not None and second_scope is not None
    assert first_scope.registry_id == case.scope.registry_id
    assert second_scope.registry_id == other_registry.id
    assert first_scope.agent_policy == case.scope.agent_policy
    assert second_scope.agent_policy == other_reference
    assert second.adapter_id == "deepseek-agent-intent"


def test_disabled_approver_fails_closed(case: Case) -> None:
    """approver disabled → authorization denied before any admission or send."""
    rt = case.runtime
    assert rt.current_policy is not None
    rt.current_policy = rt.current_policy.model_copy(
        update={"approved_by": str(uuid4())}
    )
    with pytest.raises((AccessDeniedError, CredentialError, ExecutionError)):
        case.classify()
    assert not [
        item
        for item in rt.case.state.data["admissions"].values()
        if item.configuration.execution_profile == AGENT_INTENT_EXECUTION_PROFILE
    ]
    assert case.wire.contexts == []


def test_approver_losing_use_grant_fails_closed(case: Case) -> None:
    rt = case.runtime
    rt.case.security.policies = tuple(
        item for item in rt.case.security.policies if item.action != "use"
    )
    with pytest.raises((AccessDeniedError, CredentialError, ExecutionError)):
        case.classify()
    assert case.wire.contexts == []
