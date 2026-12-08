import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest
from pydantic import ValidationError
from test_provider_boundary import reference
from test_routing_case_unit import (
    FakeMetadata,
    approved,
    default_row,
    routing_configuration,
    runtime_with,
    system_schema,
)

from agent_platform_api import deepseek_protocol, openai_compatible_protocol
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.instruction_repair_domain import (
    INSTRUCTION_MAX,
    RATIONALE_MAX,
    InstructionRepairOutput,
    validate_repair,
)
from agent_platform_api.provider_boundary import (
    INSTRUCTION_REPAIR_EXECUTION_PROFILE,
    INSTRUCTION_REPAIR_MAX_INPUT_BYTES,
    INSTRUCTION_REPAIR_MAX_OUTPUT_BYTES,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution import instruction_repair
from agent_platform_api.provider_execution.instruction_repair import (
    RealInstructionRepairProvider,
    instruction_repair_prompt,
)

ROOT = Path(__file__).resolve().parents[3]
assert FakeMetadata is not None


def repair_configuration(**changes: object) -> ProviderOperatorConfiguration:
    raw = routing_configuration().model_dump()
    raw.update(
        execution_profile=INSTRUCTION_REPAIR_EXECUTION_PROFILE,
        allowed_context="instruction-repair-context/1",
        max_input_bytes=INSTRUCTION_REPAIR_MAX_INPUT_BYTES,
        max_output_bytes=INSTRUCTION_REPAIR_MAX_OUTPUT_BYTES,
    )
    return ProviderOperatorConfiguration.model_validate(raw | changes)


def test_prompt_text_is_the_recorded_text_and_egress_fields_are_exact() -> None:
    document = (ROOT / "docs/tasks/CR-PLATFORM-SIMPLIFY-001-20261106.md").read_text(
        encoding="utf-8"
    )
    start = document.index("> You improve the instruction")
    lines = []
    for line in document[start:].splitlines():
        text = line.strip().removeprefix(">").strip() if not lines else line.strip()
        if lines and not line.strip().startswith(">"):
            break
        lines.append(text.removeprefix(">").strip())
    recorded = " ".join(lines)
    assert instruction_repair.TASK == recorded
    prompt = instruction_repair_prompt(
        {"name": "招聘", "description": "招聘流程", "secret": "no"},
        [
            {
                "publication_id": str(UUID(int=7)),
                "name": "办理「初试」·批准",
                "kind": "Action",
                "description": "在「初试」办理业务（批准）",
                "business_name": "must not leave",
            }
        ],
        "当前说明",
        [
            {
                "utterance": "初试通过",
                "expected": "办理「初试」·批准",
                "category": "not_recognized",
                "selected": "",
                "extra": "no",
            }
        ],
        [{"utterance": "我要发起", "capability": "发起", "extra": "no"}],
    )
    assert prompt == {
        "schema": "agent-instruction-repair-prompt/1",
        "task": instruction_repair.TASK,
        "business": {"name": "招聘", "description": "招聘流程"},
        "capabilities": [
            {
                "publication_id": str(UUID(int=7)),
                "name": "办理「初试」·批准",
                "kind": "Action",
                "description": "在「初试」办理业务（批准）",
            }
        ],
        "current_instruction": "当前说明",
        "failed_cases": [
            {
                "utterance": "初试通过",
                "expected": "办理「初试」·批准",
                "category": "not_recognized",
                "selected": "",
            }
        ],
        "passed_cases": [{"utterance": "我要发起", "capability": "发起"}],
    }
    assert len(json.dumps(prompt, ensure_ascii=False).encode()) < INSTRUCTION_REPAIR_MAX_INPUT_BYTES


def test_each_protocol_selects_the_repair_schema_by_execution_profile() -> None:
    repair = repair_configuration()
    schema = system_schema(deepseek_protocol.prepare_request(repair, {"x": 1}))
    assert set(schema["properties"]) == {"instruction", "rationale"}  # type: ignore[arg-type]
    raw = repair.model_dump()
    raw.update(
        protocol="openai-compatible/1",
        endpoint="https://api.example.test/v1/chat/completions",
        deepseek=None,
        openai_compatible={
            "model_type": "Chat",
            "model": "example",
            "max_tokens": 8192,
            "input_minor_units_per_million": 2,
            "output_minor_units_per_million": 5,
            "price_reference": reference(89),
            "price_valid_until": datetime.now(UTC) + timedelta(days=1),
            "json_mode": True,
        },
    )
    openai = ProviderOperatorConfiguration.model_validate(raw)
    schema = system_schema(openai_compatible_protocol.prepare_request(openai, {"x": 1}))
    assert set(schema["properties"]) == {"instruction", "rationale"}  # type: ignore[arg-type]
    other = system_schema(deepseek_protocol.prepare_request(routing_configuration(), {"x": 1}))
    assert set(other["properties"]) == {"positives", "negatives"}  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "changes",
    [
        {"max_input_bytes": 1000},
        {"max_output_bytes": 1000},
        {"timeout_seconds": 301},
        {"allowed_context": "routing-case-context/1"},
        {"allowed_context": "analyst-context/1"},
    ],
)
def test_profile_bounds_are_closed(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        repair_configuration(**changes)
    raw = repair_configuration().model_dump()
    # R4 (880a1cf5) removed the platform output-token ceiling: a larger max output is accepted
    raw["deepseek"]["max_tokens"] = 8193
    accepted = repair_configuration(deepseek=raw["deepseek"]).model_dump()
    assert accepted["deepseek"]["max_tokens"] == 8193


def test_other_profiles_cannot_use_the_repair_context() -> None:
    with pytest.raises(ValidationError):
        routing_configuration(allowed_context="instruction-repair-context/1")


@pytest.mark.parametrize(
    ("instruction", "rationale", "valid"),
    [
        ("  新说明  ", " 理由 ", True),
        ("x" * INSTRUCTION_MAX, "y" * RATIONALE_MAX, True),
        ("x" * (INSTRUCTION_MAX + 1), "理由", False),
        ("新说明", "y" * (RATIONALE_MAX + 1), False),
        ("   ", "理由", False),
        ("新说明", "   ", False),
    ],
)
def test_platform_validation_bounds_and_trims(
    instruction: str, rationale: str, valid: bool
) -> None:
    checked = validate_repair(InstructionRepairOutput(instruction=instruction, rationale=rationale))
    if valid:
        assert checked == (instruction.strip(), rationale.strip())
    else:
        assert checked is None


def test_model_resolution_requires_a_usable_business_analysis_default() -> None:
    for rows in (
        [],
        [default_row(purpose="agent_default")],
        [default_row(disabled=True)],
        [default_row(model_environment="PROD")],
        [default_row(model_type="Embedding")],
    ):
        provider = RealInstructionRepairProvider(lambda rows=rows: runtime_with(rows, approved()))  # type: ignore[arg-type,return-value,misc]
        assert provider.current() is None


def test_model_resolution_requires_a_current_approval_and_pins_the_approver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(instruction_repair, "ModelExecutionPolicy", SimpleNamespace)
    row = default_row()
    for policy in (None, approved(allow_analyst=False), approved(approved_by="not-a-uuid")):
        provider = RealInstructionRepairProvider(lambda policy=policy: runtime_with([row], policy))  # type: ignore[arg-type,return-value,misc]
        assert provider.current() is None
    provider = RealInstructionRepairProvider(lambda: runtime_with([row], approved(), closed=True))  # type: ignore[arg-type,return-value]
    assert provider.current() is None
    ok = approved()
    found = RealInstructionRepairProvider(lambda: runtime_with([row], ok)).current()  # type: ignore[arg-type,return-value]
    assert found is not None
    assert (found.registry_id, found.approved_by) == (row["registry_id"], UUID(str(ok.approved_by)))  # type: ignore[attr-defined]


def test_drift_between_request_and_worker_makes_no_provider_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(instruction_repair, "ModelExecutionPolicy", SimpleNamespace)
    monkeypatch.setattr(instruction_repair, "require_standalone_dispatch", lambda: None)
    runtime = runtime_with([default_row()], approved())
    provider = RealInstructionRepairProvider(lambda: runtime)  # type: ignore[arg-type,return-value]
    pinned = provider.current()
    assert pinned is not None
    runtime.policy = lambda _id: approved()  # type: ignore[attr-defined]
    with pytest.raises(AgentError, match="instruction_repair_model_changed"):
        provider.generate(SimpleNamespace(model=pinned), {})  # type: ignore[arg-type]


def test_repair_output_accepts_omitted_keys_and_names_the_rule() -> None:
    from agent_platform_api.agent.instruction_repair_domain import (
        InstructionRepairOutput,
        check_repair,
    )

    assert check_repair(InstructionRepairOutput.model_validate({})) == "coverage"
    assert check_repair(InstructionRepairOutput.model_validate({"instruction": "x"})) == "coverage"
    assert (
        check_repair(InstructionRepairOutput(instruction="x" * 4001, rationale="r")) == "too_long"
    )
    assert check_repair(InstructionRepairOutput(instruction="x", rationale="r" * 501)) == "too_long"
    assert check_repair(InstructionRepairOutput(instruction=" 新 ", rationale=" r ")) == ("新", "r")
