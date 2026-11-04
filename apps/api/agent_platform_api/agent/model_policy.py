"""Explicit TEST model composition; not an S6 registry, grant or model-quality claim."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from pydantic import Field

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.domain import Definition, ResourceReference

from .context import LayeredContext
from .errors import AgentError
from .intent_workload import current_routing_workload
from .knowledge import AgentKnowledge
from .knowledge_admission import validated_knowledge
from .router import IntentClassification, IntentProvider

type AgentModelEvidenceKind = Literal["test_adapter", "real_provider"]


class AgentTestModelEvidence(Definition):
    """Resolved binding metadata, not evidence of Gateway delivery or successful execution."""

    policy: ResourceReference
    pool: Literal["agent_runtime"] = "agent_runtime"
    task: Literal["intent_classification"] = "intent_classification"
    environment: Literal["TEST"] = "TEST"
    evidence_kind: AgentModelEvidenceKind = "test_adapter"
    adapter_id: str = Field(min_length=1, max_length=200)
    adapter_version: str = Field(min_length=1, max_length=200)


@dataclass(frozen=True, slots=True)
class AgentTestModelBinding:
    """Trusted application configuration only; never deserialize this from an HTTP request.

    `real_provider` is only for an operator-composed provider that executes through the
    provider ledger; a fake or marker adapter must keep the `test_adapter` label.
    """

    policy: ResourceReference
    adapter_id: str
    adapter_version: str
    provider: IntentProvider = field(repr=False, compare=False)
    evidence_kind: AgentModelEvidenceKind = "test_adapter"

    def __post_init__(self) -> None:
        policy = ResourceReference.model_validate(self.policy.model_dump(mode="json"))
        metadata = AgentTestModelEvidence(
            policy=policy,
            adapter_id=self.adapter_id,
            adapter_version=self.adapter_version,
            evidence_kind=self.evidence_kind,
        )
        if any(
            value.lower() in ("latest", "current") or "*" in value or "?" in value
            for value in (policy.version, metadata.adapter_version)
        ):
            raise AgentError("exact_agent_model_reference_required")
        object.__setattr__(self, "policy", metadata.policy)
        object.__setattr__(self, "adapter_id", metadata.adapter_id)
        object.__setattr__(self, "adapter_version", metadata.adapter_version)


@dataclass(frozen=True, slots=True)
class _ResolvedAgentTestModel:
    _binding: AgentTestModelBinding
    _knowledge: AgentKnowledge | None = None

    @property
    def evidence(self) -> AgentTestModelEvidence:
        return AgentTestModelEvidence(
            policy=self._binding.policy,
            adapter_id=self._binding.adapter_id,
            adapter_version=self._binding.adapter_version,
            evidence_kind=self._binding.evidence_kind,
        )

    def classify(self, context: LayeredContext) -> IntentClassification:
        context = LayeredContext.model_validate(context.model_dump(mode="json"))
        if context.layers[1].model_policy != self._binding.policy:
            raise AgentError("agent_model_policy_context_mismatch")
        if context.layers[6].items:
            raise AgentError("agent_knowledge_policy_unresolved")
        references = context.layers[1].extra_knowledge
        if references:
            claim = current_routing_workload()
            if claim is None:
                raise AgentError("agent_knowledge_policy_unresolved")
            with validated_knowledge(
                self._knowledge,
                references,
                subject=Subject(claim.owner_id, SubjectKind.HUMAN),
                trace_id=claim.trace_id,
            ):
                result = self._binding.provider.classify(context)
        else:
            result = self._binding.provider.classify(context)
        return IntentClassification.model_validate(result.model_dump(mode="json"))


class AgentTestModelPolicies:
    """Resolve explicit exact TEST mappings; absence never selects an implicit model."""

    def __init__(
        self,
        bindings: tuple[AgentTestModelBinding, ...],
        *,
        knowledge: AgentKnowledge | None = None,
        resolver: Callable[[ResourceReference], AgentTestModelBinding | None] | None = None,
    ) -> None:
        self._bindings = tuple(bindings)
        self._knowledge = knowledge
        self._resolver = resolver
        references = {(binding.policy.resource_id, binding.policy.version) for binding in bindings}
        if len(references) != len(self._bindings):
            raise AgentError("duplicate_agent_model_binding")

    def with_knowledge(self, knowledge: AgentKnowledge | None) -> "AgentTestModelPolicies":
        return AgentTestModelPolicies(self._bindings, knowledge=knowledge, resolver=self._resolver)

    def resolve(
        self, policy: ResourceReference | None, *, pool: str, task: str, environment: str
    ) -> _ResolvedAgentTestModel:
        if (pool, task, environment) != ("agent_runtime", "intent_classification", "TEST"):
            raise AgentError("agent_model_policy_scope_mismatch")
        for binding in self._bindings:
            if binding.policy == policy:
                return _ResolvedAgentTestModel(binding, self._knowledge)
        if policy is not None and self._resolver is not None:
            selected = self._resolver(policy)
            if selected is not None:
                if selected.policy != policy:
                    raise AgentError("agent_model_policy_context_mismatch")
                return _ResolvedAgentTestModel(selected, self._knowledge)
        raise AgentError("agent_model_policy_unresolved")
