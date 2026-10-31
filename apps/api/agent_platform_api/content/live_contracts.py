"""D1 closed TEST commands; no caller proof, engine IDs or automatic authority."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from agent_platform_api.capability.models import ContractModel
from agent_platform_api.knowledge_engine.domain import RetrievalInput, RetrievalObservation

from .live_domain import LivePublication
from .processing import Status


class RetrieveLive(RetrievalInput):
    limit: int = Field(ge=1, le=20, strict=True)
    operation: Literal["retrieve"]
    idempotency_key: UUID


class PublishLive(ContractModel):
    operation: Literal["publish"]
    generation_id: UUID
    expected_revision: int = Field(ge=1, strict=True)
    confirmed: Literal[True]
    idempotency_key: UUID

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit_confirmation(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("explicit_confirmation_required")
        return True


LiveCommandBody = Annotated[RetrieveLive | PublishLive, Field(discriminator="operation")]


class PublicationSummary(ContractModel):
    id: UUID
    asset_id: UUID
    source_revision: int = Field(ge=1, strict=True)
    generation_id: UUID
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def from_record(cls, value: LivePublication) -> "PublicationSummary":
        return cls.model_validate({key: getattr(value, key) for key in cls.model_fields})


Blocker = Literal[
    "live_unconfigured",
    "live_permission_denied",
    "live_qualification_unavailable",
    "live_completion_unavailable",
    "live_source_unavailable",
    "live_generation_selection_required",
    "live_generation_stale",
    "live_publication_unavailable",
    "live_legacy_revision_conflict",
]
Diagnostic = Literal[
    "live_execution_unavailable",
    "live_authority_changed",
    "live_evidence_changed",
    "live_response_unverified",
    "live_publication_conflict",
    "live_dispatch_unknown",
]


class LiveCapabilities(ContractModel):
    schema_version: Literal["content-live/1"] = "content-live/1"
    asset_id: UUID
    environment: Literal["TEST"] = "TEST"
    generation_id: UUID | None
    source_revision: int = Field(ge=1, strict=True)
    processing_state: Status | None
    retrieve_allowed: bool
    publish_allowed: bool
    blockers: tuple[Blocker, ...]
    current_publication: PublicationSummary | None


class RetrievalResult(ContractModel):
    retrieval: RetrievalObservation


class PublicationResult(ContractModel):
    publication: PublicationSummary


class LiveCommandReceipt(ContractModel):
    schema_version: Literal["content-live/1"] = "content-live/1"
    id: UUID
    asset_id: UUID
    generation_id: UUID
    operation: Literal["retrieve", "publish"]
    idempotency_key: UUID
    status: Literal["accepted", "pending_verification", "completed", "blocked"]
    diagnostic_code: Diagnostic | None = None
    result: RetrievalResult | PublicationResult | None = None

    @model_validator(mode="after")
    def exact_outcome(self) -> Self:
        if self.status == "completed":
            expected = RetrievalResult if self.operation == "retrieve" else PublicationResult
            if not isinstance(self.result, expected) or self.diagnostic_code is not None:
                raise ValueError("invalid_live_command_outcome")
            result = self.result
            if isinstance(result, RetrievalResult):
                if result.retrieval.generation_id != self.generation_id:
                    raise ValueError("foreign_live_command_generation")
            elif isinstance(result, PublicationResult):
                if (result.publication.asset_id, result.publication.generation_id) != (
                    self.asset_id,
                    self.generation_id,
                ):
                    raise ValueError("foreign_live_command_publication")
        elif self.result is not None or (self.status == "accepted" and self.diagnostic_code):
            raise ValueError("invalid_live_command_outcome")
        elif self.status == "blocked" and self.diagnostic_code is None:
            raise ValueError("live_command_diagnostic_required")
        return self


class LiveCommandRecord(ContractModel):
    id: UUID
    asset_id: UUID
    actor_id: UUID
    trace_id: UUID
    body: LiveCommandBody
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    qualification_id: UUID | None
    created_at: datetime
