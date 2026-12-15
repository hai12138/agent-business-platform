from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, SecretStr, field_validator, model_validator

from agent_platform_api.business.domain import Definition

CredentialStatus = Literal["missing", "available", "expired", "revoked", "unavailable"]
TestStatus = Literal["accepted", "passed", "failed", "unknown", "blocked"]
TestCode = Literal["connection_test_denied", "connection_test_failed", "connection_test_unknown"]
Admission = Literal["unconfigured", "synthetic", "provider"]
Operation = Literal["provision", "revoke", "test"]
PROVISION_REASON = "TEST credential provisioned"
REVOKE_REASON = "TEST credential revoked"


class CredentialError(Exception):
    """Only platform-owned bounded codes; never include request or adapter detail."""

    def __init__(self, code: str) -> None:
        allowed = {
            "analyst_scope_denied",
            "provider_egress_denied",
            "credential_denied",
            "credential_test_only",
            "credential_unavailable",
            "credential_capacity_exceeded",
            "credential_revision_conflict",
            "credential_generation_conflict",
            "credential_idempotency_conflict",
            "credential_reentry_required",
            "credential_not_found",
            "credential_commit_unknown",
            "credential_store_configuration",
            "credential_invalid_secret",
            "connection_test_not_found",
            "connection_test_unconfigured",
            "connection_test_conflict",
            "connection_test_capacity_exceeded",
            "connection_test_busy",
            "model_configuration_unconfigured",
            "credential_reveal_unconfigured",
        }
        self.code = code if code in allowed else "credential_unavailable"
        super().__init__(self.code)


class CredentialState(Definition):
    registry_id: UUID
    registry_revision: int = Field(ge=1)
    credential_reference: str | None = Field(
        pattern=r"^credential://(?:test-memory|encrypted)/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
        r"[0-9a-f]{4}-[0-9a-f]{12}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
        r"[0-9a-f]{4}-[0-9a-f]{12}$"
    )
    generation: UUID | None
    owner_id: UUID | None
    status: CredentialStatus
    expires_at: datetime | None
    storage: Literal["process_memory", "encrypted_postgres"] = "process_memory"
    test_admission: Admission = "unconfigured"


class CredentialRevealStatus(Definition):
    registry_id: UUID
    registry_revision: int
    generation: UUID | None
    status: Literal["missing", "stored", "revoked", "expired", "unavailable"]
    feature_enabled: bool
    reveal_allowed: bool


class RevealCredential(Definition):
    model_config = ConfigDict(hide_input_in_errors=True)
    expected_revision: int = Field(ge=1, strict=True)
    generation: UUID
    confirmed: Literal[True]

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit_request(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("explicit_reveal_required")
        return True


class RevealedCredential(Definition):
    """Never serialize plaintext through generic domain dumps or repr."""

    registry_id: UUID
    registry_revision: int
    generation: UUID
    secret: SecretStr = Field(repr=False, exclude=True)


class ConnectionTest(Definition):
    id: UUID
    registry_id: UUID
    registry_revision: int = Field(ge=1)
    credential_generation: UUID
    status: TestStatus
    evidence_kind: Literal["synthetic_transport", "real_provider"] | None = None
    code: TestCode | None = None
    attempt_count: Literal[0, 1] = 0
    created_at: datetime
    completed_at: datetime | None = None
    provider_completion_id: UUID | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    # Why a blocked/failed/unknown test ended, from the provider completion of this claim.
    failure_code: str | None = Field(
        default=None, pattern=r"^[a-z][a-z0-9_]{2,79}$", exclude_if=lambda value: value is None
    )
    failure_detail: str | None = Field(
        default=None, max_length=300, exclude_if=lambda value: value is None
    )
    # An Embedding test that passed: the vector length the provider returned.
    measured_dimensions: int | None = Field(
        default=None, ge=1, le=65536, strict=True, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def provider_receipt_shape(self) -> "ConnectionTest":
        if self.provider_completion_id is not None and (
            self.provider_completion_id != self.id
            or self.status != "passed"
            or self.attempt_count != 1
            or self.completed_at is None
            or self.code is not None
            or self.evidence_kind is None
        ):
            raise ValueError("connection_test_receipt_conflict")
        if self.evidence_kind == "real_provider" and self.provider_completion_id is None:
            raise ValueError("connection_test_receipt_required")
        return self


class ProvisionCredential(Definition):
    model_config = ConfigDict(hide_input_in_errors=True)
    expected_revision: int = Field(ge=1, strict=True)
    secret: SecretStr = Field(repr=False, exclude=True)
    reason: str = Field(min_length=1, max_length=2000)
    idempotency_key: UUID

    @field_validator("secret")
    @classmethod
    def bounded_secret(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not 1 <= len(raw) <= 4096 or any(not 33 <= ord(c) <= 126 for c in raw):
            raise ValueError("credential_invalid_secret")
        return value

    @model_validator(mode="after")
    def no_secret_in_reason(self) -> "ProvisionCredential":
        if self.secret.get_secret_value() in self.reason:
            raise ValueError("credential_invalid_secret")
        return self


class RevokeCredential(Definition):
    expected_revision: int = Field(ge=1, strict=True)
    generation: UUID
    reason: str = Field(min_length=1, max_length=2000)
    idempotency_key: UUID


class RequestConnectionTest(Definition):
    expected_revision: int = Field(ge=1, strict=True)
    credential_generation: UUID
    idempotency_key: UUID


@dataclass(frozen=True, slots=True)
class CredentialBinding:
    registry_id: UUID
    registry_revision: int
    generation: UUID
    owner_id: UUID
    session_id: UUID
    provider: str
    model_id: str
    endpoint: str
    created_at: datetime
    expires_at: datetime | None
    revoked: bool = False
    storage: Literal["process_memory", "encrypted_postgres"] = "process_memory"

    @property
    def reference(self) -> str:
        scheme = "encrypted" if self.storage == "encrypted_postgres" else "test-memory"
        return f"credential://{scheme}/{self.session_id}/{self.generation}"


@dataclass(frozen=True, slots=True)
class CommandReceipt:
    actor_id: UUID
    idempotency_key: UUID
    operation: Operation
    registry_id: UUID
    expected_revision: int
    generation: UUID
    registry_revision: int
    reason: str | None = None
    test_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ConnectionTestRecord:
    result: ConnectionTest
    owner_id: UUID
    binding: CredentialBinding
    provider_admission_id: UUID | None = None
    requested_by: UUID | None = None


@dataclass(frozen=True, slots=True)
class SyntheticProbe:
    """Fixed probe with no caller-controlled content, URL or success declaration."""

    registry_id: UUID
    registry_revision: int
    credential_generation: UUID
    content: Literal["platform synthetic connection probe"] = field(
        default="platform synthetic connection probe", init=False
    )


@dataclass(frozen=True, slots=True)
class SyntheticResult:
    passed: bool
