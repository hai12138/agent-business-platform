"""Qualification contract; metadata and contract fixtures never authorize external execution."""

from datetime import datetime, timedelta
from typing import Literal, Protocol, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.business.domain import Definition

from .configuration import ConfiguredGeneration, ExactConfigurationReference
from .domain import ContentError, digest
from .processing import ProcessingState


class EngineDescriptor(Definition):
    id: UUID
    revision: int = Field(ge=1, strict=True)
    source_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    image_digest: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    adapter_profile: Literal["ragflow0272.pending_admission.v1"] = (
        "ragflow0272.pending_admission.v1"
    )

    def reference(self) -> ExactConfigurationReference:
        return ExactConfigurationReference(
            id=self.id, revision=self.revision, sha256=digest(self.model_dump(mode="json"))
        )


class ProcessingDescriptor(Definition):
    id: UUID
    revision: int = Field(ge=1, strict=True)
    engine: ExactConfigurationReference
    embedding: ExactConfigurationReference
    dimensions: int = Field(ge=1, le=65536, strict=True)

    def reference(self) -> ExactConfigurationReference:
        return ExactConfigurationReference(
            id=self.id, revision=self.revision, sha256=digest(self.model_dump(mode="json"))
        )


class KnowledgeProfiles(Definition):
    engines: tuple[EngineDescriptor, ...] = Field(default=(), max_length=32)
    processing: tuple[ProcessingDescriptor, ...] = Field(default=(), max_length=32)

    @model_validator(mode="after")
    def unique(self) -> Self:
        for records in (self.engines, self.processing):
            if len({(r.id, r.revision) for r in records}) != len(records):
                raise ValueError("duplicate_knowledge_descriptor")
        return self


class ResolvedKnowledgeReferences(Definition):
    configuration_digest: str
    engine: ExactConfigurationReference
    processing: ExactConfigurationReference
    embedding: ExactConfigurationReference
    egress: ExactConfigurationReference
    provider: str
    model_id: str
    endpoint_digest: str
    dimensions: int


class QualificationEvidence(Definition):
    """Only a trusted reader may supply this. This release supports contract fixtures only."""

    id: UUID
    provenance: Literal["contract_fixture"]
    generation_id: UUID
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    references: ResolvedKnowledgeReferences
    engine_receipt: ExactConfigurationReference
    embedding_receipt: ExactConfigurationReference
    credential_receipt: ExactConfigurationReference
    budget_receipt: ExactConfigurationReference
    egress_receipt: ExactConfigurationReference
    issued_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def receipt_roles_and_lifetime(self) -> Self:
        ids = [
            r.id
            for r in (
                self.engine_receipt,
                self.embedding_receipt,
                self.credential_receipt,
                self.budget_receipt,
                self.egress_receipt,
            )
        ]
        if len(set(ids)) != len(ids):
            raise ValueError("ambiguous_qualification_receipts")
        if not timedelta(0) < self.expires_at - self.issued_at <= timedelta(hours=24):
            raise ValueError("invalid_qualification_lifetime")
        return self


class QualificationSource(Protocol):
    """Trusted in-process test seam, never a caller body or unverified network response."""

    def read(self, generation: UUID) -> QualificationEvidence: ...


class UnavailableQualificationSource:
    def read(self, generation: UUID) -> QualificationEvidence:
        raise ContentError("trusted_qualification_unavailable")


class AdmissionPreflight(Definition):
    generation_id: UUID
    references_resolved: bool
    governance_permitted: bool = False
    execution_allowed: Literal[False] = False
    evidence_provenance: Literal["unavailable", "contract_fixture"] = "unavailable"
    blockers: tuple[str, ...]


class ConfiguredProcessingStatus(Definition):
    processing: ProcessingState
    execution_allowed: Literal[False] = False
    evidence_provenance: Literal["unavailable", "contract_fixture"] = "unavailable"


def validate_qualification(
    generation: ConfiguredGeneration,
    references: ResolvedKnowledgeReferences,
    evidence: QualificationEvidence,
    now: datetime,
) -> QualificationEvidence:
    evidence = QualificationEvidence.model_validate(evidence.model_dump())
    if now.tzinfo is None or not evidence.issued_at <= now < evidence.expires_at:
        raise ContentError("qualification_expired_or_future")
    if (
        evidence.generation_id != generation.id
        or evidence.source_digest != generation.source_digest
    ):
        raise ContentError("qualification_generation_mismatch")
    if evidence.references != references:
        raise ContentError("qualification_reference_mismatch")
    return evidence
