import re
from ipaddress import ip_address
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, ValidationError, model_validator

from agent_platform_api.business.domain import Definition
from agent_platform_api.provider_boundary import (
    AGENT_INTENT_EXECUTION_PROFILE,
    AGENT_SESSION_EXECUTION_PROFILE,
    ANALYTICS_MODEL_EXECUTION_PROFILE,
    DATAQA_MODEL_EXECUTION_PROFILE,
    DATASET_ANALYSIS_EXECUTION_PROFILE,
    FAILURE_DIAGNOSIS_EXECUTION_PROFILE,
    INSTRUCTION_REPAIR_EXECUTION_PROFILE,
    ROUTING_CASE_EXECUTION_PROFILE,
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
    model_destination_location,
    openai_compatible_local_http,
)

CONNECTION_PROBE = {"probe": "model-connection/1", "question": "Synthetic connection check"}

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Units = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]


class ExecutionError(Exception):
    """Finite local errors only, never provider/credential text."""


class ProviderResultRejected(ExecutionError):
    """Accounting was retained, but current state forbids applying the late output."""


class ProviderAdmission(Definition):
    id: UUID
    owner_id: UUID
    registry_id: UUID
    registry_revision: int = Field(strict=True, ge=2)
    credential_generation: UUID
    policy_id: UUID
    policy_revision: int = Field(strict=True, ge=1)
    provider_name: str = Field(min_length=1, max_length=200)
    model_name: str = Field(min_length=1, max_length=200)
    business_id: UUID | None = None
    business_revision: int | None = Field(default=None, strict=True, ge=1)
    approved_context_hash: Digest | None = None
    configuration: ProviderOperatorConfiguration
    allowed_addresses: tuple[str, ...] = Field(min_length=1, max_length=16)
    total_minor_units: int = Field(strict=True, gt=0, le=1_000_000_000)
    attempt_limit: int = Field(strict=True, gt=0, le=100)
    expires_at: AwareDatetime
    created_at: AwareDatetime
    trace_id: UUID
    probe_policy_hash: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    probe_budget_parent_version: str | None = Field(
        default=None, min_length=1, max_length=200, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def exact_admission(self) -> Self:
        evidence = self.configuration.evidence
        if (self.probe_policy_hash is None) != (self.probe_budget_parent_version is None):
            raise ValueError("provider_probe_policy_incomplete")
        if self.probe_policy_hash is not None and (
            self.business_id is not None
            or self.attempt_limit != 1
            or self.configuration.budget_reference.version != str(self.id)
            or self.total_minor_units != self.configuration.max_cost_minor_units
        ):
            raise ValueError("provider_probe_allocation_invalid")
        if self.configuration.deepseek is not None and (
            self.model_name != self.configuration.deepseek.model
        ):
            raise ValueError("provider_model_mismatch")
        if self.configuration.openai_compatible is not None and (
            self.model_name != self.configuration.openai_compatible.model
        ):
            raise ValueError("provider_model_mismatch")
        if (self.business_id is None) != (self.business_revision is None):
            raise ValueError("provider_business_scope_mismatch")
        if (self.business_id is None) != (self.approved_context_hash is None):
            raise ValueError("provider_context_scope_mismatch")
        agent_intent = self.configuration.execution_profile in (
            AGENT_INTENT_EXECUTION_PROFILE,
            AGENT_SESSION_EXECUTION_PROFILE,
        )
        if agent_intent and (
            self.business_id is not None
            or self.probe_policy_hash is not None
            or self.attempt_limit != 1
        ):
            raise ValueError("provider_admission_scope_mismatch")
        if self.configuration.execution_profile in (
            ROUTING_CASE_EXECUTION_PROFILE,
            INSTRUCTION_REPAIR_EXECUTION_PROFILE,
            FAILURE_DIAGNOSIS_EXECUTION_PROFILE,
            ANALYTICS_MODEL_EXECUTION_PROFILE,
            DATASET_ANALYSIS_EXECUTION_PROFILE,
            DATAQA_MODEL_EXECUTION_PROFILE,
        ) and (
            self.business_id is not None
            or self.probe_policy_hash is not None
            or self.attempt_limit != 1
        ):
            raise ValueError("provider_admission_scope_mismatch")
        if (
            (evidence.pool, evidence.task)
            != (
                ("agent_runtime", "intent_classification")
                if agent_intent
                else ("platform_ai", "business_modeling")
            )
            or evidence.model.resource_id != self.registry_id
            or evidence.model.version != str(self.registry_revision)
            or evidence.policy.resource_id != self.policy_id
            or evidence.policy.version != str(self.policy_revision)
            or evidence.credential_reference.resource_id != self.credential_generation
            or evidence.credential_reference.version != "1"
            or evidence.approval.resource_id != self.id
            or evidence.approval.version != "1"
            or evidence.egress_classification != "Public"
            or self.total_minor_units < self.configuration.max_cost_minor_units
            or self.expires_at <= self.created_at
        ):
            raise ValueError("provider_admission_scope_mismatch")
        if len(set(self.allowed_addresses)) != len(self.allowed_addresses):
            raise ValueError("provider_destination_invalid")
        local = (
            self.configuration.protocol == "openai-compatible/1"
            and openai_compatible_local_http(self.configuration.endpoint)
        )
        options = self.configuration.openai_compatible
        plaintext = options is not None and options.allow_plaintext_public_http
        for value in self.allowed_addresses:
            address = ip_address(value)
            if (
                str(address) != value
                or model_destination_location("http" if local else "https", (value,), plaintext)
                is None
            ):
                raise ValueError("provider_destination_invalid")
        return self


class ProviderClaim(Definition):
    id: UUID  # Stable workload id: no new claim for a retry/admission replacement.
    admission_id: UUID
    owner_id: UUID  # Credential custodian; admission-pinned storage fact (A9).
    requested_by: UUID | None = None  # Human who initiated the workload (A9).
    source: Literal[
        "connection_test",
        "analyst_job",
        "agent_intent",
        "routing_case_generation",
        "agent_instruction_repair",
        "routing_failure_diagnosis",
        "process_analytics_model",
        "dataset_analysis",
        "dataqa_model",
        "agent_session_step",
    ]
    source_id: UUID
    business_id: UUID | None = None
    context_hash: Digest
    evidence_hash: Digest
    reserved_minor_units: int = Field(strict=True, gt=0, le=1_000_000)
    egress_revisions: tuple[tuple[UUID, int], ...] = Field(min_length=1, max_length=1000)
    created_at: AwareDatetime
    trace_id: UUID

    @model_validator(mode="after")
    def exact_workload(self) -> Self:
        if self.id != self.source_id or (self.source == "analyst_job") != (
            self.business_id is not None
        ):
            raise ValueError("provider_claim_source_mismatch")
        if len({row[0] for row in self.egress_revisions}) != len(self.egress_revisions) or any(
            row[1] < 1 for row in self.egress_revisions
        ):
            raise ValueError("provider_claim_egress_invalid")
        return self


class ProviderCompletion(Definition):
    claim_id: UUID
    status: Literal["passed", "unknown", "blocked"]
    evidence_kind: Literal["real_provider", "synthetic_transport"] | None
    cost_minor_units: Units | None
    input_tokens: Units | None
    output_tokens: Units | None
    output_hash: Digest | None
    completed_at: AwareDatetime
    trace_id: UUID
    diagnostic_code: Literal["invalid_key", "timeout", "provider_rejected", "unknown"] | None = (
        Field(default=None, exclude_if=lambda value: value is None)
    )
    failure_code: str | None = Field(
        default=None, pattern=r"^[a-z][a-z0-9_]{2,79}$", exclude_if=lambda value: value is None
    )
    # The vendor's own message, sanitized and truncated by the gateway (never a key).
    failure_detail: str | None = Field(
        default=None, max_length=300, exclude_if=lambda value: value is None
    )
    # An Embedding probe's measured vector length (a passed completion only).
    measured_dimensions: int | None = Field(
        default=None, ge=1, le=65536, strict=True, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def confirmed_accounting(self) -> Self:
        values = (
            self.evidence_kind,
            self.cost_minor_units,
            self.input_tokens,
            self.output_tokens,
            self.output_hash,
        )
        if self.status == "passed":
            if any(value is None for value in values):
                raise ValueError("provider_receipt_unproven")
        elif any(value is not None for value in values):
            raise ValueError("provider_receipt_unproven")
        return self


_FAILURE_CODE = re.compile(r"^[a-z][a-z0-9_]{2,79}$")
PRE_SEND_FAILURE_CODE = "provider_connect_failed"
DESTINATION_DENIED_CODE = "provider_destination_denied"
SANDBOX_UNAVAILABLE_CODE = "provider_sandbox_unavailable"
# Failures proven to occur before any request byte; the code says why nothing was sent.
PRE_SEND_FAILURE_CODES = frozenset(
    {PRE_SEND_FAILURE_CODE, DESTINATION_DENIED_CODE, SANDBOX_UNAVAILABLE_CODE}
)
# The provider answered and refused: the outcome is known, nothing is held in doubt.
DEFINITE_REJECTION_CODES = frozenset(
    {
        "provider_rejected",
        "provider_model_unsupported",
        "provider_request_rejected",
        "provider_rate_limited",
    }
)
OUTPUT_FAILURE_CODES = frozenset(
    {"provider_output_truncated", "provider_output_not_json", "provider_output_schema_invalid"}
)


def diagnostic_of(
    error: BaseException, status: str, callback_timed_out: bool = False
) -> Literal["invalid_key", "timeout", "provider_rejected", "unknown"] | None:
    """The coarse reason of a failed test: "unknown" only when the outcome really is unknown; a
    definite refusal by the provider is never reported as unknown."""
    text = str(error)
    if text == "provider_invalid_key":
        return "invalid_key"
    if callback_timed_out or isinstance(error, TimeoutError) or text == "provider_timeout":
        return "timeout"
    if text in DEFINITE_REJECTION_CODES:
        return "provider_rejected"
    return "unknown" if status == "unknown" else None


def failure_code_of(error: BaseException) -> str:
    """Finite code for a failed call: a platform error code, else only the exception class."""
    text = str(error)
    if isinstance(error, ExecutionError | ProviderBoundaryError) and _FAILURE_CODE.fullmatch(text):
        return text
    if isinstance(error, ValidationError):
        return "provider_schema_invalid"
    return ("provider_exception_" + type(error).__name__.lower())[:80]
