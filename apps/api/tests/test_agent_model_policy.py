"""Exact, operator-composed TEST Model Policy admission through its public interface."""

from dataclasses import FrozenInstanceError
from uuid import UUID

import pytest
from pydantic import ValidationError
from test_agent_context import frozen_agent

from agent_platform_api.agent.context import ContextBuilder, ExternalContent, LayeredContext
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.business.domain import ResourceReference


class RecordingTestModel:
    """External model port: recorded inputs expose whether rejected data crossed the seam."""

    def __init__(self) -> None:
        self.contexts: list[LayeredContext] = []

    def classify(self, context: LayeredContext) -> IntentClassification:
        self.contexts.append(context)
        return IntentClassification(matching_publication_ids=(UUID(int=10),))


def test_exact_test_model_binding_classifies_with_resolved_evidence() -> None:
    model = RecordingTestModel()
    policy = ResourceReference(resource_id=UUID(int=3), version="test/1")
    policies = AgentTestModelPolicies(
        (
            AgentTestModelBinding(
                policy=policy,
                adapter_id="bounded-intent-test-adapter",
                adapter_version="1.0.0",
                provider=model,
            ),
        )
    )
    resolved = policies.resolve(
        policy, pool="agent_runtime", task="intent_classification", environment="TEST"
    )
    context = ContextBuilder().build(agent=frozen_agent(), user_input="Show my current work")

    intent = resolved.classify(context)

    assert intent.matching_publication_ids == (UUID(int=10),)
    assert model.contexts == [context]
    assert resolved.evidence.model_dump(mode="json") == {
        "policy": {"resource_id": str(UUID(int=3)), "version": "test/1"},
        "pool": "agent_runtime",
        "task": "intent_classification",
        "environment": "TEST",
        "evidence_kind": "test_adapter",
        "adapter_id": "bounded-intent-test-adapter",
        "adapter_version": "1.0.0",
    }


@pytest.mark.parametrize(
    "context_policy",
    [
        None,
        ResourceReference(resource_id=UUID(int=3), version="test/2"),
        ResourceReference(resource_id=UUID(int=99), version="test/1"),
    ],
)
def test_resolved_model_rejects_context_naming_another_or_missing_policy_before_egress(
    context_policy: ResourceReference | None,
) -> None:
    model = RecordingTestModel()
    policy = ResourceReference(resource_id=UUID(int=3), version="test/1")
    resolved = AgentTestModelPolicies(
        (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
    ).resolve(policy, pool="agent_runtime", task="intent_classification", environment="TEST")
    context = ContextBuilder().build(agent=frozen_agent(), user_input="Sensitive user data")
    context = context.model_copy(
        update={
            "layers": (
                context.layers[0],
                context.layers[1].model_copy(update={"model_policy": context_policy}),
                *context.layers[2:],
            )
        }
    )

    with pytest.raises(AgentError, match="agent_model_policy_context_mismatch"):
        resolved.classify(context)

    assert model.contexts == []


@pytest.mark.parametrize("target", ["policy", "adapter"])
@pytest.mark.parametrize("version", ["latest", "CURRENT", "*", "test/*"])
def test_test_model_binding_rejects_moving_or_wildcard_versions(target: str, version: str) -> None:
    model = RecordingTestModel()
    policy = ResourceReference(
        resource_id=UUID(int=3), version=version if target == "policy" else "test/1"
    )

    with pytest.raises(AgentError, match="exact_agent_model_reference_required"):
        AgentTestModelPolicies(
            (
                AgentTestModelBinding(
                    policy,
                    "bounded-intent-test-adapter",
                    version if target == "adapter" else "1.0.0",
                    model,
                ),
            )
        )

    assert model.contexts == []


@pytest.mark.parametrize("knowledge_location", ["agent_reference", "retrieved_content"])
def test_model_policy_never_resolves_knowledge_or_releases_unresolved_knowledge_to_model(
    knowledge_location: str,
) -> None:
    model = RecordingTestModel()
    policy = ResourceReference(resource_id=UUID(int=3), version="test/1")
    resolved = AgentTestModelPolicies(
        (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
    ).resolve(policy, pool="agent_runtime", task="intent_classification", environment="TEST")
    knowledge = ResourceReference(resource_id=UUID(int=90), version="knowledge/1")
    context = ContextBuilder().build(
        agent=frozen_agent(),
        user_input="Use extra knowledge",
        external=(
            (ExternalContent(kind="knowledge", reference=knowledge, text="Private knowledge"),)
            if knowledge_location == "retrieved_content"
            else ()
        ),
    )
    if knowledge_location == "agent_reference":
        context = context.model_copy(
            update={
                "layers": (
                    context.layers[0],
                    context.layers[1].model_copy(update={"extra_knowledge": (knowledge,)}),
                    *context.layers[2:],
                )
            }
        )

    with pytest.raises(AgentError, match="agent_knowledge_policy_unresolved"):
        resolved.classify(context)

    assert model.contexts == []


def test_duplicate_exact_model_policy_mapping_is_rejected_instead_of_selecting_first() -> None:
    first, second = RecordingTestModel(), RecordingTestModel()
    policy = ResourceReference(resource_id=UUID(int=3), version="test/1")

    with pytest.raises(AgentError, match="duplicate_agent_model_binding"):
        AgentTestModelPolicies(
            (
                AgentTestModelBinding(policy, "first-test-adapter", "1.0.0", first),
                AgentTestModelBinding(policy, "second-test-adapter", "2.0.0", second),
            )
        )

    assert first.contexts == second.contexts == []


@pytest.mark.parametrize(
    "requested",
    [
        None,
        ResourceReference(resource_id=UUID(int=99), version="test/1"),
        ResourceReference(resource_id=UUID(int=3), version="test/2"),
    ],
)
def test_unbound_or_absent_policy_never_falls_back_to_configured_test_model(
    requested: ResourceReference | None,
) -> None:
    model = RecordingTestModel()
    policy = ResourceReference(resource_id=UUID(int=3), version="test/1")
    policies = AgentTestModelPolicies(
        (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
    )

    with pytest.raises(AgentError, match="agent_model_policy_unresolved"):
        policies.resolve(
            requested, pool="agent_runtime", task="intent_classification", environment="TEST"
        )

    assert model.contexts == []


def test_unconfigured_model_policies_deny_instead_of_creating_test_adapter() -> None:
    with pytest.raises(AgentError, match="agent_model_policy_unresolved"):
        AgentTestModelPolicies(()).resolve(
            ResourceReference(resource_id=UUID(int=3), version="test/1"),
            pool="agent_runtime",
            task="intent_classification",
            environment="TEST",
        )


@pytest.mark.parametrize(
    ("pool", "task", "environment"),
    [
        ("platform_modeling", "intent_classification", "TEST"),
        ("agent_runtime", "business_modeling", "TEST"),
        ("agent_runtime", "intent_classification", "PROD"),
        ("*", "intent_classification", "TEST"),
        ("agent_runtime", "*", "TEST"),
        ("agent_runtime", "intent_classification", "*"),
    ],
)
def test_model_policy_rejects_other_pool_task_or_environment_before_model_egress(
    pool: str,
    task: str,
    environment: str,
) -> None:
    model = RecordingTestModel()
    policy = ResourceReference(resource_id=UUID(int=3), version="test/1")
    policies = AgentTestModelPolicies(
        (AgentTestModelBinding(policy, "bounded-intent-test-adapter", "1.0.0", model),)
    )

    with pytest.raises(AgentError, match="agent_model_policy_scope_mismatch"):
        policies.resolve(policy, pool=pool, task=task, environment=environment)

    assert model.contexts == []


def test_resolved_evidence_is_derived_from_immutable_composition_not_caller_metadata() -> None:
    policy = ResourceReference(resource_id=UUID(int=3), version="test/1")
    binding = AgentTestModelBinding(
        policy, "bounded-intent-test-adapter", "1.0.0", RecordingTestModel()
    )
    resolved = AgentTestModelPolicies((binding,)).resolve(
        policy, pool="agent_runtime", task="intent_classification", environment="TEST"
    )
    with pytest.raises(FrozenInstanceError):
        binding.adapter_version = "fabricated-version"  # type: ignore[misc]
    with pytest.raises(ValidationError, match="frozen_instance"):
        binding.policy.version = "fabricated-policy-version"
    with pytest.raises(ValidationError, match="frozen_instance"):
        resolved.evidence.adapter_version = "fabricated-evidence-version"

    exported = resolved.evidence.model_dump(mode="json")
    exported["adapter_version"] = "fabricated-evidence-version"
    assert resolved.evidence.adapter_version == "1.0.0"
    assert resolved.evidence.policy.version == "test/1"
