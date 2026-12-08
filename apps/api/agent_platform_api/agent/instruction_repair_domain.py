"""Immutable model-proposed agent instruction repairs (CR-PLATFORM-SIMPLIFY-001 5f-2)."""

from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import ConfigDict, Field, JsonValue

from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability
from .routing_evaluation_domain import RoutingCategory

INSTRUCTION_MAX = 4000
RATIONALE_MAX = 500
MAX_PASSED_CASES = 10
REPAIRABLE: frozenset[RoutingCategory] = frozenset(
    {"not_recognized", "clarification", "wrong_capability", "negative_matched"}
)

type InstructionRepairOperation = Literal[
    "runtime.instruction_repair_requested", "runtime.instruction_repair_completed"
]


class AgentInstructionRepairRequest(Definition):
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")


class InstructionRepairModel(Definition):
    """Current business_analysis default model with a valid usage approval."""

    registry_id: UUID
    approval_reference: str = Field(min_length=1, max_length=300)
    approved_by: UUID


class AgentInstructionRepair(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    id: UUID
    run_id: UUID
    run_hash: str = Field(pattern="^[a-f0-9]{64}$")
    configuration_id: UUID
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    # empty for a 问数-only agent
    capabilities: tuple[AssembledCapability, ...] = Field(max_length=100)
    current_instruction: str = Field(max_length=16000)
    environment: Literal["TEST"] = "TEST"
    model: InstructionRepairModel
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentInstructionRepairResult(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    id: UUID
    repair_id: UUID
    repair_hash: str = Field(pattern="^[a-f0-9]{64}$")
    instruction: str | None = Field(default=None, min_length=1, max_length=INSTRUCTION_MAX)
    rationale: str | None = Field(default=None, min_length=1, max_length=RATIONALE_MAX)
    error_code: str | None = Field(default=None, min_length=1, max_length=120)
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentInstructionRepairEvent(Definition):
    id: UUID
    repair_id: UUID
    operation: InstructionRepairOperation
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class AgentInstructionRepairReadback(Definition):
    repair: AgentInstructionRepair
    result: AgentInstructionRepairResult | None
    state: Literal["pending", "completed", "failed"]


class InstructionRepairOutput(Definition):
    """Provider output structure; platform validation follows in `validate_repair`."""

    instruction: str = Field(default="", max_length=20000)
    rationale: str = Field(default="", max_length=5000)


class InstructionRepairModels(Protocol):
    def current(self) -> InstructionRepairModel | None: ...


class InstructionRepairGenerator(Protocol):
    """One provider call at most; returns validated structure or raises a stable code."""

    def generate(
        self, repair: AgentInstructionRepair, prompt: dict[str, JsonValue]
    ) -> InstructionRepairOutput: ...


class AgentInstructionRepairRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def repair(self, identifier: UUID) -> AgentInstructionRepair: ...
    def existing(self, run_id: UUID, actor_id: UUID, key: str) -> AgentInstructionRepair | None: ...
    def add_repair(self, repair: AgentInstructionRepair) -> None: ...
    def repairs(
        self, run_id: UUID, actor_id: UUID, limit: int, offset: int
    ) -> tuple[AgentInstructionRepair, ...]: ...
    def has_pending(self, run_id: UUID, actor_id: UUID) -> bool: ...
    def result(self, repair_id: UUID) -> AgentInstructionRepairResult | None: ...
    def add_result(self, result: AgentInstructionRepairResult) -> None: ...


def check_repair(output: InstructionRepairOutput) -> tuple[str, str] | str:
    """Platform validation; a returned string is the rejecting rule."""
    instruction, rationale = output.instruction.strip(), output.rationale.strip()
    if not instruction or not rationale:
        return "coverage"
    if len(instruction) > INSTRUCTION_MAX or len(rationale) > RATIONALE_MAX:
        return "too_long"
    return instruction, rationale


def validate_repair(output: InstructionRepairOutput) -> tuple[str, str] | None:
    checked = check_repair(output)
    return None if isinstance(checked, str) else checked
