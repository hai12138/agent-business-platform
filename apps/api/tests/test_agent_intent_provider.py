"""CR-S6-AGENT-INTENT-REAL-001 with memory-only ports; no DB, socket or real model call."""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, cast
from uuid import UUID, uuid4

import pytest
from pydantic import JsonValue, SecretStr, ValidationError
from test_agent_context import frozen_agent
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline
from test_model_qualification import runtime as runtime

from agent_platform_api.agent.context import (
    CapabilityContext,
    ContextBuilder,
    ExternalContent,
    LayeredContext,
)
from agent_platform_api.agent.domain import AgentVersion
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.intent_workload import routing_workload
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.routing_domain import RoutingClaim
from agent_platform_api.authorization.domain import PrincipalFacts, Subject
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_governance.domain import (
    Limits,
    MetadataRecord,
    PolicyConfiguration,
)
from agent_platform_api.provider_boundary import (
    AGENT_INTENT_EXECUTION_PROFILE,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution.agent_intent import (
    AgentIntentOperatorConfiguration,
    AgentIntentOperatorReader,
    RealAgentIntentProvider,
    intent_prompt,
)
from agent_platform_api.provider_execution.domain import (
    ExecutionError,
    ProviderAdmission,
    ProviderClaim,
)
from agent_platform_api.provider_http import ProviderUsageResult


class IntentWire:
    evidence_kind: Literal["real_provider", "synthetic_transport"] = "real_provider"

    def __init__(self, selected: tuple[UUID, ...]) -> None:
        self.selected, self.contexts = selected, list[JsonValue]()
        self.dialogue_reply: str | None = None

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        assert claim.source == "agent_intent" and not cancelled()
        resolve()
        self.contexts.append(context)
        output: dict[str, JsonValue] = {
            "matching_publication_ids": [str(item) for item in self.selected],
            "clarification": None,
        }
        if self.dialogue_reply is not None:
            output["dialogue_reply"] = self.dialogue_reply
        return ProviderUsageResult(output, 1, 5, 2, "agent_intent")

    def run(
        self,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        raise AssertionError("Agent intent always executes with its reserved claim")


class Records:
    def __init__(self, runtime: MemoryRuntime, *records: MetadataRecord) -> None:
        self.registry = runtime.case.metadata.credentials
        self.records = {item.id: item for item in (runtime.case.metadata.policy, *records)}

    def get(self, kind: str, identity: UUID, revision: int | None = None) -> MetadataRecord:
        if kind == "registry":
            record = self.registry.record
            assert record.id == identity
            return record
        return self.records[identity]


@dataclass
class Case:
    runtime: MemoryRuntime
    provider: RealAgentIntentProvider
    wire: IntentWire
    operator: AgentIntentOperatorConfiguration
    context: LayeredContext
    claim: RoutingClaim
    agent_policy: MetadataRecord
    parent: MetadataRecord
    current: set[UUID]

    def classify(self, claim: RoutingClaim | None = None) -> Any:
        with routing_workload(claim or self.claim):
            return self.provider.classify(self.context)


def configured(agent: AgentVersion, **update: object) -> AgentVersion:
    changed = agent.model_copy(
        update={"configuration": agent.configuration.model_copy(update=update)}
    )
    return changed.model_copy(
        update={"integrity_hash": snapshot_hash(changed.model_dump(mode="json"))}
    )


def record(configuration: PolicyConfiguration, actor: UUID) -> MetadataRecord:
    now = datetime.now(UTC)
    return MetadataRecord(
        id=uuid4(),
        revision=1,
        selected_revision=1,
        configuration=configuration,
        actor_id=actor,
        trace_id=uuid4(),
        created_at=now,
        updated_at=now,
        reason="Synthetic Agent policy",
    )


@pytest.fixture
def case(runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch) -> Case:
    binding = runtime.case.credential_repository.binding
    assert binding is not None
    model = ResourceReference(
        resource_id=runtime.case.registry_id, version=str(binding.registry_revision)
    )
    actor = runtime.case.actor.id
    parent = record(
        PolicyConfiguration(
            name="Synthetic Agent runtime parent",
            scope="platform",
            pool="agent_runtime",
            environment="TEST",
            data_location="cloud",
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
            data_location="cloud",
            cloud_fallback=False,
            bindings={"fast": model},
        ),
        actor,
    )
    runtime.metadata = Records(runtime, parent, agent_policy)  # type: ignore[assignment]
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
    current = {claim.id}
    ledger = runtime.case.ledger
    original = ledger.workload_current

    def workload(value: ProviderClaim, admission: ProviderAdmission) -> bool:
        if value.source == "agent_intent":
            return value.source_id in current
        return original(value, admission)

    monkeypatch.setattr(ledger, "workload_current", workload)
    operator = AgentIntentOperatorConfiguration(
        schema_version="agent-intent-operator/1",
        environment="TEST",
        registry_id=runtime.case.registry_id,
        agent_policy=reference,
        credential_owner_id=actor,
        approved_by="Synthetic operator",
        approval_reference="CR-S6-AGENT-INTENT-REAL-001 synthetic",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    wire = IntentWire((UUID(int=10),))
    provider = RealAgentIntentProvider(runtime, lambda: operator, transport=wire)
    return Case(runtime, provider, wire, operator, context, claim, agent_policy, parent, current)


def admissions(case: Case) -> list[ProviderAdmission]:
    return [
        item
        for item in case.runtime.case.state.data["admissions"].values()
        if item.configuration.execution_profile == AGENT_INTENT_EXECUTION_PROFILE
    ]


def test_one_exact_agent_admission_minimised_prompt_and_no_second_call(case: Case) -> None:
    result = case.classify()

    assert result.matching_publication_ids == (UUID(int=10),)
    assert case.wire.contexts == [intent_prompt(case.context)]
    prompt = case.wire.contexts[0]
    assert isinstance(prompt, dict)
    assert set(prompt) == {"schema", "task", "agent_instruction", "capabilities", "user_input"}
    assert prompt["capabilities"] == [
        {
            "publication_id": str(UUID(int=10)),
            "name": case.context.layers[2].items[0].name,
            "kind": case.context.layers[2].items[0].kind,
            "description": case.context.layers[2].items[0].description,
        }
    ]
    (admission,) = admissions(case)
    configuration = admission.configuration
    assert (configuration.evidence.pool, configuration.evidence.task) == (
        "agent_runtime",
        "intent_classification",
    )
    assert configuration.evidence.policy == case.operator.agent_policy
    assert (admission.policy_id, admission.policy_revision) == (case.agent_policy.id, 1)
    assert admission.business_id is None and admission.attempt_limit == 1
    assert (
        admission.probe_policy_hash is None
        and admission.owner_id == case.operator.credential_owner_id
    )
    assert configuration.allowed_context == "agent-context/1"
    options = configuration.deepseek
    assert options is not None and options.max_tokens <= 1024
    assert configuration.timeout_seconds <= 60
    expected = (
        1048576 * options.input_minor_units_per_million
        + options.max_tokens * options.output_minor_units_per_million
        + 999999
    ) // 1000000
    assert configuration.max_cost_minor_units == admission.total_minor_units == expected
    claim = case.runtime.case.ledger.claim(case.claim.id)
    assert claim is not None and claim.source == "agent_intent"
    assert claim.source_id == case.claim.id and claim.business_id is None
    assert claim.context_hash == snapshot_hash(cast(dict[str, object], prompt))
    with pytest.raises(ExecutionError, match="provider_already_claimed"):
        case.classify()
    assert len(case.wire.contexts) == 1
    with pytest.raises(ValidationError):
        ProviderAdmission.model_validate(admission.model_dump() | {"attempt_limit": 2})


def test_non_custodian_triggering_human_is_claim_requester(
    case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A9/R4: intent execution authorizes the routing-claim human, not the custodian."""
    other = uuid4()
    directory = case.runtime.case.access.directory
    principal = directory.principal

    def widened(subject: Subject) -> PrincipalFacts:
        if subject.id == other:
            return PrincipalFacts(subject, enabled=True, platform_roles=(directory.role,))
        return principal(subject)

    monkeypatch.setattr(directory, "principal", widened)
    claim = case.claim.model_copy(update={"owner_id": other})

    result = case.classify(claim)

    assert result.matching_publication_ids == (UUID(int=10),)
    custodian = case.runtime.case.actor.id
    provider_claim = case.runtime.case.ledger.claim(claim.id)
    assert provider_claim is not None and provider_claim.source == "agent_intent"
    assert provider_claim.owner_id == custodian and provider_claim.requested_by == other
    (admission,) = admissions(case)
    assert admission.owner_id == custodian


@pytest.mark.parametrize("fault", ["none", "test_adapter", "hash", "allowed", "operator", "policy"])
def test_workload_and_operator_gate_denies_before_admission_or_send(case: Case, fault: str) -> None:
    claim: RoutingClaim | None = case.claim
    if fault == "test_adapter":
        claim = case.claim.model_copy(update={"evidence_kind": "test_adapter"})
    elif fault == "hash":
        claim = case.claim.model_copy(update={"context_hash": "e" * 64})
    elif fault == "allowed":
        claim = case.claim.model_copy(update={"allowed": ()})
    elif fault == "operator":
        case.provider.operator = lambda: None
    elif fault == "policy":
        other = case.operator.model_copy(
            update={"agent_policy": ResourceReference(resource_id=uuid4(), version="1")}
        )
        case.provider.operator = lambda: other
    with pytest.raises(AgentError):
        if fault == "none":
            case.provider.classify(case.context)
        else:
            case.classify(claim)
    assert admissions(case) == [] and case.wire.contexts == []


@pytest.mark.parametrize("fault", ["scope", "binding", "parent_pool", "limits", "disabled"])
def test_agent_policy_must_be_exact_before_admission(case: Case, fault: str) -> None:
    records = case.runtime.metadata.records  # type: ignore[attr-defined]
    selected = case.agent_policy.configuration
    parent = case.parent.configuration
    assert isinstance(selected, PolicyConfiguration) and isinstance(parent, PolicyConfiguration)
    if fault == "scope":
        records[case.agent_policy.id] = case.agent_policy.model_copy(
            update={
                "configuration": selected.model_copy(
                    update={"scope": "platform", "agent_id": None, "parent_policy": None}
                )
            }
        )
    elif fault == "binding":
        model = selected.bindings["fast"].model_copy(update={"version": "99"})
        records[case.agent_policy.id] = case.agent_policy.model_copy(
            update={"configuration": selected.model_copy(update={"bindings": {"fast": model}})}
        )
    elif fault == "parent_pool":
        records[case.parent.id] = case.parent.model_copy(
            update={"configuration": parent.model_copy(update={"pool": "platform_ai"})}
        )
    elif fault == "limits":
        records[case.parent.id] = case.parent.model_copy(
            update={"configuration": parent.model_copy(update={"limits": Limits(daily_tokens=1)})}
        )
    else:
        records[case.parent.id] = case.parent.model_copy(update={"disabled": True})
    with pytest.raises(ExecutionError, match="provider_policy_unqualified"):
        case.classify()
    assert admissions(case) == [] and case.wire.contexts == []


def test_selection_outside_presented_capabilities_is_rejected_after_accounting(
    case: Case,
) -> None:
    case.wire.selected = (UUID(int=99),)
    with pytest.raises(AgentError, match="router_selection_invalid"):
        case.classify()
    assert len(admissions(case)) == len(case.wire.contexts) == 1
    assert case.runtime.case.ledger.completion(case.claim.id) is not None


def test_routing_claim_no_longer_current_is_not_sent(case: Case) -> None:
    case.current.clear()
    with pytest.raises(ExecutionError):
        case.classify()
    assert case.wire.contexts == []


def test_prompt_refuses_unresolved_knowledge_and_external_content() -> None:
    agent = frozen_agent()
    knowledge = configured(
        agent, extra_knowledge=(ResourceReference(resource_id=uuid4(), version="1"),)
    )
    builder = ContextBuilder()
    with pytest.raises(AgentError, match="agent_knowledge_policy_unresolved"):
        intent_prompt(builder.build(agent=knowledge, user_input="fictional"))
    external = builder.build(
        agent=agent,
        user_input="fictional",
        external=(
            ExternalContent(
                kind="external",
                reference=ResourceReference(resource_id=uuid4(), version="1"),
                text="untrusted fictional text",
            ),
        ),
    )
    with pytest.raises(AgentError, match="agent_knowledge_policy_unresolved"):
        intent_prompt(external)


@pytest.mark.parametrize(
    "patch",
    [
        {"timeout_seconds": 61},
        {"max_input_bytes": 131073},
        {"allowed_context": "analyst-context/1"},
        {"deepseek_max_tokens": 1025},
        {"pool": "platform_ai"},
    ],
)
def test_agent_profile_rejects_widened_bounds(case: Case, patch: dict[str, Any]) -> None:
    case.classify()
    (admission,) = admissions(case)
    raw = admission.configuration.model_dump()
    if "deepseek_max_tokens" in patch:
        raw["deepseek"]["max_tokens"] = patch["deepseek_max_tokens"]
    elif "pool" in patch:
        raw["evidence"].update(pool="platform_ai", task="business_modeling")
    else:
        raw |= patch
    with pytest.raises(ValidationError):
        ProviderOperatorConfiguration.model_validate(raw)


def test_real_provider_evidence_kind_is_explicit_and_test_adapter_is_default() -> None:
    policy = ResourceReference(resource_id=UUID(int=3), version="test/1")

    class Model:
        def classify(self, context: LayeredContext) -> Any:
            raise AssertionError("not called")

    for kind in ("test_adapter", "real_provider"):
        binding = (
            AgentTestModelBinding(policy, "adapter", "1", Model())
            if kind == "test_adapter"
            else AgentTestModelBinding(
                policy, "adapter", "1", Model(), evidence_kind="real_provider"
            )
        )
        resolved = AgentTestModelPolicies((binding,)).resolve(
            policy, pool="agent_runtime", task="intent_classification", environment="TEST"
        )
        assert resolved.evidence.evidence_kind == kind


def test_operator_file_is_private_exact_and_expiring(case: Case, tmp_path: Path) -> None:
    os.chmod(tmp_path, 0o700)
    path = tmp_path / "agent-intent.json"
    reader = AgentIntentOperatorReader(path)
    assert reader.read() is None
    path.write_text(case.operator.model_dump_json())
    path.chmod(0o600)
    assert reader.read() == case.operator
    path.chmod(0o644)
    assert reader.read() is None
    path.chmod(0o600)
    for update in (
        {"expires_at": (datetime.now(UTC) - timedelta(seconds=1)).isoformat()},
        {"agent_policy": {"resource_id": str(uuid4()), "version": "latest"}},
        {"environment": "PROD"},
    ):
        path.write_text(json.dumps(case.operator.model_dump(mode="json") | update))
        assert reader.read() is None
    with pytest.raises(ValueError):
        AgentIntentOperatorReader(Path("relative.json"))


def test_bounded_dialogue_reply_uses_same_single_accounted_call(case: Case) -> None:
    case.wire.selected = ()
    case.wire.dialogue_reply = "你好！我们可以聊聊你今天的计划。"
    reply = case.classify()
    assert reply.matching_publication_ids == () and reply.clarification is None
    assert reply.dialogue_reply == case.wire.dialogue_reply
    completion = case.runtime.case.ledger.completion(case.claim.id)
    assert completion is not None
    assert len(admissions(case)) == len(case.wire.contexts) == 1
    with pytest.raises(ExecutionError):
        case.classify()
    assert len(case.wire.contexts) == 1


def test_provider_rejects_reply_combined_with_business_selection(case: Case) -> None:
    case.wire.dialogue_reply = "I completed it."
    with pytest.raises((ExecutionError, ValidationError)):
        case.classify()
    assert len(case.wire.contexts) == 1
