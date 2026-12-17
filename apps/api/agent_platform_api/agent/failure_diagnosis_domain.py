"""Immutable model-assisted routing failure diagnoses (CR-PLATFORM-SIMPLIFY-001 5g)."""

import re
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import ConfigDict, Field, JsonValue, StringConstraints, field_validator

from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability
from .routing_evaluation_domain import MAX_CASES

INSTRUCTION_MAX = 4000
DESCRIPTION_MAX = 2000
FLOW_REQUEST_MAX = 2000
REASON_MAX = 200
UTTERANCE_MIN, UTTERANCE_MAX = 2, 200
MAX_PASSED_CASES = 10
PREPARATION_CODE = re.compile(
    r"^(prepared|action_not_offered|step_unreachable|environment|intervention:[A-Za-z0-9_.-]{1,64})$"
)

type DiagnosisClass = Literal["corpus", "instruction", "capability", "flow", "environment"]
type DiagnosisOperation = Literal[
    "runtime.failure_diagnosis_requested", "runtime.failure_diagnosis_completed"
]
PLATFORM_FLOW_CODES = ("action_not_offered", "step_unreachable")


def is_flow_code(code: str) -> bool:
    return code in PLATFORM_FLOW_CODES or code.startswith("intervention:")


class PreparationEntry(Definition):
    case_index: int = Field(ge=0, lt=MAX_CASES)
    code: str = Field(min_length=1, max_length=80)

    @field_validator("code")
    @classmethod
    def closed_code(cls, value: str) -> str:
        if not PREPARATION_CODE.fullmatch(value):
            raise ValueError("failure_diagnosis_preparation_code_invalid")
        return value


class AgentFailureDiagnosisRequest(Definition):
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")
    preparation: tuple[PreparationEntry, ...] = Field(default=(), max_length=MAX_CASES)
    # The stable failures after the platform retests; absent means every failure is diagnosed.
    case_indexes: tuple[int, ...] | None = Field(
        default=None, max_length=MAX_CASES, exclude_if=lambda value: value is None
    )


class FailureDiagnosisModel(Definition):
    """Current business_analysis default model with a valid usage approval."""

    registry_id: UUID
    approval_reference: str = Field(min_length=1, max_length=300)
    approved_by: UUID


class AgentFailureDiagnosis(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    id: UUID
    run_id: UUID
    run_hash: str = Field(pattern="^[a-f0-9]{64}$")
    configuration_id: UUID
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    # empty for a 问数-only agent (its failures are 问数 cases)
    capabilities: tuple[AssembledCapability, ...] = Field(max_length=100)
    current_instruction: str = Field(max_length=16000)
    environment: Literal["TEST"] = "TEST"
    preparation: tuple[PreparationEntry, ...] = Field(default=(), max_length=MAX_CASES)
    to_classify: tuple[int, ...] = Field(default=(), max_length=MAX_CASES)
    platform_flow: tuple[int, ...] = Field(default=(), max_length=MAX_CASES)
    environment_cases: tuple[int, ...] = Field(default=(), max_length=MAX_CASES)
    unstable_case_indexes: tuple[int, ...] = Field(
        default=(), max_length=MAX_CASES, exclude_if=lambda value: not value
    )
    model: FailureDiagnosisModel | None = None
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class CaseClassification(Definition):
    case_index: int = Field(ge=0, lt=MAX_CASES)
    klass: DiagnosisClass = Field(alias="class")
    reason: str = Field(default="", max_length=REASON_MAX)

    model_config = ConfigDict(
        extra="forbid", frozen=True, populate_by_name=True, str_strip_whitespace=True
    )


class CorpusFix(Definition):
    case_index: int = Field(ge=0, lt=MAX_CASES)
    utterance: str = Field(min_length=UTTERANCE_MIN, max_length=UTTERANCE_MAX)
    expected_publication_id: UUID | None = None
    reason: str = Field(default="", max_length=REASON_MAX)
    # a rewritten 问数 case keeps a 问数 model as its expectation (absent for older results)
    expected_data_qa_model_id: UUID | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class CapabilityFix(Definition):
    publication_id: UUID
    description: str = Field(min_length=1, max_length=DESCRIPTION_MAX)


class AgentFailureDiagnosisResult(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    id: UUID
    diagnosis_id: UUID
    diagnosis_hash: str = Field(pattern="^[a-f0-9]{64}$")
    cases: tuple[CaseClassification, ...] = Field(default=(), max_length=MAX_CASES)
    corpus_fixes: tuple[CorpusFix, ...] = Field(default=(), max_length=MAX_CASES)
    instruction: str | None = Field(default=None, min_length=1, max_length=INSTRUCTION_MAX)
    capability_fixes: tuple[CapabilityFix, ...] = Field(default=(), max_length=100)
    flow_request: str | None = Field(default=None, min_length=1, max_length=FLOW_REQUEST_MAX)
    error_code: str | None = Field(default=None, min_length=1, max_length=120)
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    integrity_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentFailureDiagnosisEvent(Definition):
    id: UUID
    diagnosis_id: UUID
    operation: DiagnosisOperation
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class AgentFailureDiagnosisReadback(Definition):
    diagnosis: AgentFailureDiagnosis
    result: AgentFailureDiagnosisResult | None
    state: Literal["pending", "completed", "failed"]


class OutputCase(Definition):
    model_config = ConfigDict(
        extra="forbid", frozen=True, populate_by_name=True, str_strip_whitespace=True
    )
    case_index: int
    klass: Annotated[Literal["corpus", "instruction", "capability", "flow"], Field(alias="class")]
    reason: Annotated[str, StringConstraints(max_length=2000)]


class OutputCorpusFix(Definition):
    case_index: int
    utterance: Annotated[str, StringConstraints(max_length=2000)]
    expected_publication_id: UUID | None
    reason: Annotated[str, StringConstraints(max_length=2000)]
    expected_data_qa_model_id: UUID | None = None


class OutputCapabilityFix(Definition):
    publication_id: UUID
    description: Annotated[str, StringConstraints(max_length=20000)]


class FailureDiagnosisOutput(Definition):
    """Provider output structure; platform validation follows in `validate_diagnosis`."""

    cases: tuple[OutputCase, ...] = Field(default=(), max_length=MAX_CASES)
    corpus_fixes: tuple[OutputCorpusFix, ...] = Field(default=(), max_length=MAX_CASES)
    instruction: str | None = Field(default=None, max_length=40000)
    capability_fixes: tuple[OutputCapabilityFix, ...] = Field(default=(), max_length=100)
    flow_request: str | None = Field(default=None, max_length=20000)


class FailureDiagnosisModels(Protocol):
    def current(self) -> FailureDiagnosisModel | None: ...


class FailureDiagnosisGenerator(Protocol):
    """One provider call at most; returns validated structure or raises a stable code."""

    def generate(
        self, diagnosis: AgentFailureDiagnosis, prompt: dict[str, JsonValue]
    ) -> FailureDiagnosisOutput: ...


class AgentFailureDiagnosisRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def diagnosis(self, identifier: UUID) -> AgentFailureDiagnosis: ...
    def existing(self, run_id: UUID, actor_id: UUID, key: str) -> AgentFailureDiagnosis | None: ...
    def add_diagnosis(self, diagnosis: AgentFailureDiagnosis) -> None: ...
    def diagnoses(
        self, run_id: UUID, actor_id: UUID, limit: int, offset: int
    ) -> tuple[AgentFailureDiagnosis, ...]: ...
    def has_pending(self, run_id: UUID, actor_id: UUID) -> bool: ...
    def result(self, diagnosis_id: UUID) -> AgentFailureDiagnosisResult | None: ...
    def add_result(self, result: AgentFailureDiagnosisResult) -> None: ...


class AgentFailureDiagnosisResultBody(Definition):
    cases: tuple[CaseClassification, ...]
    corpus_fixes: tuple[CorpusFix, ...]
    instruction: str | None
    capability_fixes: tuple[CapabilityFix, ...]
    flow_request: str | None


def check_diagnosis(
    output: FailureDiagnosisOutput,
    *,
    to_classify: tuple[int, ...],
    platform_flow: tuple[int, ...],
    publication_ids: frozenset[UUID],
    other_utterances: frozenset[str],
    data_qa_ids: frozenset[UUID] = frozenset(),
    data_qa_cases: frozenset[int] = frozenset(),
) -> AgentFailureDiagnosisResultBody | str:
    """Platform validation per CR 5g; a returned string is the rejecting rule. A 问数 case is
    only corpus or instruction: there is no capability description or workflow to change."""
    classes: dict[int, tuple[str, str]] = {}
    for item in output.cases:
        if item.case_index in classes:
            return "coverage"
        if len(item.reason.strip()) > REASON_MAX:
            return "too_long"
        if item.case_index in data_qa_cases and item.klass not in ("corpus", "instruction"):
            return "data_qa_class"
        classes[item.case_index] = (item.klass, item.reason.strip())
    if set(classes) != set(to_classify):
        return "coverage"
    wanted_corpus = {index for index, (klass, _) in classes.items() if klass == "corpus"}
    fixes: dict[int, CorpusFix] = {}
    taken = set(other_utterances)
    for fix in output.corpus_fixes:
        utterance = fix.utterance.strip()
        if fix.case_index in fixes or fix.case_index not in wanted_corpus:
            return "class_fix_mismatch"
        if (
            not UTTERANCE_MIN <= len(utterance) <= UTTERANCE_MAX
            or len(fix.reason.strip()) > REASON_MAX
        ):
            return "too_long"
        if utterance in taken:
            return "duplicate_utterance"
        if (
            fix.expected_publication_id is not None
            and fix.expected_publication_id not in publication_ids
        ):
            return "unknown_publication"
        if fix.expected_data_qa_model_id is not None and (
            fix.expected_data_qa_model_id not in data_qa_ids
            or fix.expected_publication_id is not None
        ):
            return "unknown_data_qa_model"
        taken.add(utterance)
        fixes[fix.case_index] = CorpusFix(
            case_index=fix.case_index,
            utterance=utterance,
            expected_publication_id=fix.expected_publication_id,
            reason=fix.reason.strip(),
            expected_data_qa_model_id=fix.expected_data_qa_model_id,
        )
    if set(fixes) != wanted_corpus:
        return "class_fix_mismatch"
    has_instruction = any(klass == "instruction" for klass, _ in classes.values())
    instruction = (output.instruction or "").strip()
    if has_instruction != bool(instruction):
        return "class_fix_mismatch"
    if len(instruction) > INSTRUCTION_MAX:
        return "too_long"
    has_capability = any(klass == "capability" for klass, _ in classes.values())
    capability_fixes: list[CapabilityFix] = []
    seen: set[UUID] = set()
    for fix_item in output.capability_fixes:
        description = fix_item.description.strip()
        if fix_item.publication_id not in publication_ids:
            return "unknown_publication"
        if fix_item.publication_id in seen:
            return "class_fix_mismatch"
        if not 1 <= len(description) <= DESCRIPTION_MAX:
            return "too_long"
        seen.add(fix_item.publication_id)
        capability_fixes.append(
            CapabilityFix(publication_id=fix_item.publication_id, description=description)
        )
    if has_capability != bool(capability_fixes):
        return "class_fix_mismatch"
    needs_flow = bool(platform_flow) or any(klass == "flow" for klass, _ in classes.values())
    flow = (output.flow_request or "").strip()
    if needs_flow != bool(flow):
        return "class_fix_mismatch"
    if len(flow) > FLOW_REQUEST_MAX:
        return "too_long"
    return AgentFailureDiagnosisResultBody(
        cases=tuple(
            CaseClassification.model_validate(
                {"case_index": index, "class": klass, "reason": reason}
            )
            for index, (klass, reason) in sorted(classes.items())
        ),
        corpus_fixes=tuple(fixes[index] for index in sorted(fixes)),
        instruction=instruction or None,
        capability_fixes=tuple(capability_fixes),
        flow_request=flow or None,
    )


def validate_diagnosis(
    output: FailureDiagnosisOutput,
    *,
    to_classify: tuple[int, ...],
    platform_flow: tuple[int, ...],
    publication_ids: frozenset[UUID],
    other_utterances: frozenset[str],
    data_qa_ids: frozenset[UUID] = frozenset(),
    data_qa_cases: frozenset[int] = frozenset(),
) -> AgentFailureDiagnosisResultBody | None:
    checked = check_diagnosis(
        output,
        to_classify=to_classify,
        platform_flow=platform_flow,
        publication_ids=publication_ids,
        other_utterances=other_utterances,
        data_qa_ids=data_qa_ids,
        data_qa_cases=data_qa_cases,
    )
    return None if isinstance(checked, str) else checked
