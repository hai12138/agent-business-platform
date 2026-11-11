"""RealInstructionRepairProvider.generate -> ProviderExecutionService.execute with the real
candidate admission, ledger claim/completion and a fake transport (as the routing-case tests)."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID, uuid4

import pytest
from pydantic import JsonValue, SecretStr
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline
from test_model_qualification import runtime as runtime

from agent_platform_api.agent.domain import AssembledCapability
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.instruction_repair_domain import (
    AgentInstructionRepair,
    InstructionRepairModel,
    InstructionRepairOutput,
)
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_boundary import (
    INSTRUCTION_REPAIR_EXECUTION_PROFILE,
    ProviderBoundaryError,
)
from agent_platform_api.provider_execution.domain import (
    ExecutionError,
    ProviderAdmission,
    ProviderClaim,
)
from agent_platform_api.provider_execution.instruction_repair import (
    RealInstructionRepairProvider,
    instruction_repair_prompt,
)
from agent_platform_api.provider_http import ProviderUsageResult


class RepairWire:
    evidence_kind: Literal["real_provider", "synthetic_transport"] = "real_provider"

    def __init__(self, publication: UUID) -> None:
        self.publication, self.contexts = publication, list[JsonValue]()
        self.fault: Exception | None = None
        self.kind = "instruction_repair"

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        assert claim.source == "agent_instruction_repair" and not cancelled()
        resolve()
        self.contexts.append(context)
        if self.fault is not None:
            raise self.fault
        output: dict[str, JsonValue] = {"instruction": "新的说明", "rationale": "补充适用范围"}
        return ProviderUsageResult(output, 1, 5, 2, cast(typing_kind, self.kind))

    def run(self, *_args: object) -> ProviderUsageResult:
        raise AssertionError("instruction repair always executes with its reserved claim")


typing_kind = Literal[
    "analyst", "connection_probe", "agent_intent", "routing_case_generation", "instruction_repair"
]


def generation_for(runtime: MemoryRuntime, requester: UUID) -> AgentInstructionRepair:
    digest = "ab" * 32
    capability = AssembledCapability(
        publication_id=UUID(int=10),
        candidate_id=uuid4(),
        digest=digest,
        business_id=uuid4(),
        business_version_id=uuid4(),
        business_hash=digest,
        capability_id=uuid4(),
        capability_version="1",
    )
    policy = runtime.current_policy
    return AgentInstructionRepair(
        id=uuid4(),
        run_id=uuid4(),
        run_hash=digest,
        configuration_id=uuid4(),
        agent_id=uuid4(),
        agent_version_id=uuid4(),
        agent_hash=digest,
        capabilities=(capability,),
        current_instruction="",
        model=InstructionRepairModel(
            registry_id=runtime.case.registry_id,
            approval_reference=policy.approval_reference,
            approved_by=runtime.case.actor.id,
        ),
        idempotency_key="k",
        actor_id=requester,
        trace_id=uuid4(),
        created_at=datetime.now(UTC),
        integrity_hash="c" * 64,
    )


@pytest.fixture
def case(runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch):
    actor = runtime.case.actor.id
    runtime.current_policy = runtime.current_policy.model_copy(
        update={"approved_by": str(actor), "approval_reference": "model-usage-approval/x@1"}
    )
    row = {
        "purpose": "business_analysis",
        "registry_id": runtime.case.registry_id,
        "disabled": False,
        "model_environment": "TEST",
        "model_type": "Chat",
    }
    monkeypatch.setattr(runtime.metadata, "purpose_defaults", lambda: (row,), raising=False)
    ledger = runtime.case.ledger
    current: set[UUID] = set()
    original = ledger.workload_current

    def workload(value: ProviderClaim, admission: ProviderAdmission) -> bool:
        if value.source == "agent_instruction_repair":
            return value.source_id in current
        return original(value, admission)

    monkeypatch.setattr(ledger, "workload_current", workload)
    wire = RepairWire(UUID(int=10))
    provider = RealInstructionRepairProvider(lambda: runtime, transport=wire)
    requester = uuid4()
    generation = generation_for(runtime, requester)
    current.add(generation.id)
    prompt = instruction_repair_prompt(
        {"name": "招聘", "description": "招聘流程"},
        [
            {
                "publication_id": str(UUID(int=10)),
                "name": "发起招聘",
                "kind": "Action",
                "description": "开始招聘",
            }
        ],
        "",
        [
            {
                "utterance": "我要招人",
                "expected": "发起招聘",
                "category": "not_recognized",
                "selected": "",
            }
        ],
        [],
    )
    return runtime, provider, wire, generation, prompt, requester


def own(runtime: MemoryRuntime, claim_id: UUID) -> list:
    return [c for c in runtime.case.state.data["completions"].values() if c.claim_id == claim_id]


def repair_admissions(runtime: MemoryRuntime) -> list[ProviderAdmission]:
    return [
        item
        for item in runtime.case.state.data["admissions"].values()
        if item.configuration.execution_profile == INSTRUCTION_REPAIR_EXECUTION_PROFILE
    ]


def test_one_admission_claim_and_completion_and_validated_output(case) -> None:
    runtime, provider, wire, generation, prompt, requester = case
    assert provider.current() == generation.model

    output = provider.generate(generation, prompt)

    assert isinstance(output, InstructionRepairOutput)
    assert (output.instruction, output.rationale) == ("新的说明", "补充适用范围")
    assert wire.contexts == [prompt]
    (admission,) = repair_admissions(runtime)
    configuration = admission.configuration
    assert (configuration.evidence.pool, configuration.evidence.task) == (
        "platform_ai",
        "business_modeling",
    )
    assert configuration.allowed_context == "instruction-repair-context/1"
    assert admission.business_id is None and admission.attempt_limit == 1
    assert admission.probe_policy_hash is None
    options = configuration.deepseek
    assert (
        options is not None and options.max_tokens <= 4096 and configuration.timeout_seconds <= 120
    )
    claim = runtime.case.ledger.claim(generation.id)
    assert claim is not None and claim.source == "agent_instruction_repair"
    assert claim.source_id == generation.id and claim.business_id is None
    assert claim.requested_by == requester
    assert claim.owner_id == runtime.case.actor.id == generation.model.approved_by
    assert claim.admission_id == admission.id
    assert claim.context_hash == snapshot_hash(cast(dict[str, object], prompt))
    completions = own(runtime, claim.id)
    assert len(completions) == 1 and completions[0].status == "passed"
    assert [c.source for c in runtime.case.state.data["claims"].values()].count(
        "agent_instruction_repair"
    ) == 1
    with pytest.raises(ExecutionError, match="provider_already_claimed"):
        provider.generate(generation, prompt)
    assert len(wire.contexts) == 1


def test_transport_failure_retains_the_claim_and_never_retries(case) -> None:
    runtime, provider, wire, generation, prompt, _ = case
    wire.fault = ProviderBoundaryError("provider_unavailable secret-text")

    with pytest.raises(ExecutionError, match="^provider_call_[a-z]+$") as raised:
        provider.generate(generation, prompt)
    assert "secret" not in str(raised.value)

    claim = runtime.case.ledger.claim(generation.id)
    assert claim is not None and claim.source == "agent_instruction_repair"
    completions = own(runtime, claim.id)
    assert len(completions) == 1 and completions[0].status != "passed"
    assert len(wire.contexts) == 1
    wire.fault = None
    with pytest.raises(ExecutionError, match="provider_already_claimed"):
        provider.generate(generation, prompt)
    assert len(wire.contexts) == 1 and len(repair_admissions(runtime)) >= 1


def test_wrong_content_kind_is_not_accepted_as_a_repair(case) -> None:
    _, provider, wire, generation, prompt, _ = case
    wire.kind = "analyst"
    with pytest.raises(ExecutionError, match="provider_call_unknown"):
        provider.generate(generation, prompt)


def test_model_drift_after_request_makes_no_call(case) -> None:
    runtime, provider, wire, generation, prompt, _ = case
    runtime.current_policy = runtime.current_policy.model_copy(update={"approved_by": str(uuid4())})
    with pytest.raises(AgentError, match="instruction_repair_model_changed"):
        provider.generate(generation, prompt)
    assert wire.contexts == [] and repair_admissions(runtime) == []
