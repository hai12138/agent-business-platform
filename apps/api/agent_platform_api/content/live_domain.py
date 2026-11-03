"""Additive rc2 receipt values; constructing a value never issues live authority."""

from datetime import timedelta
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from agent_platform_api.business.domain import Definition
from agent_platform_api.content_provider.security_waiver import TestSecurityWaiver

from .configuration import ExactConfigurationReference
from .domain import SourceRecord, digest

RC2_PROFILE = "ragflow100rc2.qualified.v1"
RC2_SOURCE = "ac29b4b29928ca65d3efca19b6cfae3f86069b81"


class Rc2Descriptor(Definition):
    id: UUID
    revision: int = Field(ge=1, strict=True)
    adapter_profile: Literal["ragflow100rc2.qualified.v1"] = "ragflow100rc2.qualified.v1"
    source_commit: Literal["ac29b4b29928ca65d3efca19b6cfae3f86069b81"] = (
        "ac29b4b29928ca65d3efca19b6cfae3f86069b81"
    )
    image_digest: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    platform: Literal["linux/arm64", "linux/amd64"]
    dependency_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    parser: Literal["general"] = "general"

    def reference(self) -> ExactConfigurationReference:
        return ExactConfigurationReference(
            id=self.id, revision=self.revision, sha256=digest(self.model_dump(mode="json"))
        )


class LiveModelBinding(Definition):
    model: ExactConfigurationReference
    provider: str = Field(min_length=1, max_length=100)
    model_id: str = Field(min_length=1, max_length=200)
    endpoint_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    credential: ExactConfigurationReference
    credential_generation: UUID
    qualification: ExactConfigurationReference
    budget: ExactConfigurationReference
    egress: ExactConfigurationReference
    engine_model: str = Field(min_length=1, max_length=300)
    dimensions: int | None = Field(default=None, ge=1, le=65536, strict=True)

    @model_validator(mode="after")
    def bounded_metadata(self) -> Self:
        for value in (self.provider, self.model_id, self.engine_model):
            if not value.strip() or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value):
                raise ValueError("invalid_live_model_metadata")
        return self


class LiveQualificationMaterial(Definition):
    """Read only from a trusted deployment-owned current evidence source, never HTTP input."""

    security_waiver: TestSecurityWaiver | None = None
    revalidation: ExactConfigurationReference | None = None
    issuer: ExactConfigurationReference
    generation_id: UUID
    asset_id: UUID
    source_revision: int = Field(ge=1, strict=True)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    configuration_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    profile: Rc2Descriptor
    engine_qualification: ExactConfigurationReference
    processing: ExactConfigurationReference
    embedding: LiveModelBinding
    reranker: LiveModelBinding | None = None
    egress: ExactConfigurationReference
    issued_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def bounded_qualification(self) -> Self:
        if not timedelta(0) < self.expires_at - self.issued_at <= timedelta(hours=24):
            raise ValueError("invalid_live_qualification_lifetime")
        waiver = self.security_waiver
        if waiver is not None and (
            waiver.asset_id != self.asset_id
            or waiver.generation_id != self.generation_id
            or waiver.source_digest != self.source_digest
            or waiver.configuration_digest != self.configuration_digest
            or waiver.engine_artifact != self.profile.reference()
            or waiver.issued_at > self.issued_at
            or waiver.expires_at < self.expires_at
        ):
            raise ValueError("live_security_waiver_scope_mismatch")
        if self.embedding.dimensions is None:
            raise ValueError("embedding_dimension_required")
        if self.reranker is not None and self.reranker.dimensions is not None:
            raise ValueError("reranker_has_no_embedding_dimension")
        proofs = [
            self.engine_qualification,
            self.embedding.qualification,
            self.embedding.credential,
            self.embedding.budget,
            self.embedding.egress,
        ]
        if self.reranker is not None:
            proofs.extend(
                (
                    self.reranker.qualification,
                    self.reranker.credential,
                    self.reranker.budget,
                    self.reranker.egress,
                )
            )
        if len({p.id for p in proofs}) != len(proofs):
            raise ValueError("ambiguous_live_receipt_roles")
        return self

    @model_serializer(mode="wrap")
    def unchanged_strict_shape(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if self.security_waiver is None:
            data.pop("security_waiver", None)
        if self.revalidation is None:
            data.pop("revalidation", None)
        return data


class LiveQualification(Definition):
    id: UUID
    provenance: Literal["trusted_live_rc2"] = "trusted_live_rc2"
    material: LiveQualificationMaterial
    actor_id: UUID
    trace_id: UUID
    created_at: AwareDatetime

    def reference(self) -> ExactConfigurationReference:
        return ExactConfigurationReference(
            id=self.id, revision=1, sha256=digest(self.model_dump(mode="json"))
        )


OperationKind = Literal["create_dataset", "upload_source", "parse_documents"]


class LiveOperation(Definition):
    id: UUID
    target_id: UUID
    state_revision: int = Field(ge=1, strict=True)
    generation_id: UUID
    attempt_id: UUID
    fence: UUID
    qualification: ExactConfigurationReference
    kind: OperationKind
    source_id: UUID | None = None
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    actor_id: UUID
    trace_id: UUID
    created_at: AwareDatetime

    @model_validator(mode="after")
    def source_operation(self) -> Self:
        if (self.kind == "upload_source") != (self.source_id is not None):
            raise ValueError("invalid_operation_source")
        return self


class EngineMapping(Definition):
    generation_id: UUID
    source_id: UUID
    file_id: UUID
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    operation_id: UUID
    dataset_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$", repr=False)
    document_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$", repr=False)


class OperationResult(Definition):
    operation_id: UUID
    disposition: Literal["acknowledged", "unknown"]
    response_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$", repr=False)
    document_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$", repr=False)

    @model_validator(mode="after")
    def uncertain_has_no_mapping(self) -> Self:
        if self.disposition == "unknown" and (self.dataset_id or self.document_id):
            raise ValueError("unknown_operation_has_no_trusted_identity")
        if self.document_id is not None and self.dataset_id is None:
            raise ValueError("document_requires_dataset")
        return self


class CompletionMaterial(Definition):
    """Trusted validator output; raw engine DONE/chunk counts cannot construct authority."""

    generation_id: UUID
    attempt_id: UUID
    fence: UUID
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    configuration_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    mapping_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    qualification: ExactConfigurationReference
    source_verification: ExactConfigurationReference
    parser_verification: ExactConfigurationReference
    embedding_verification: ExactConfigurationReference
    completion_verification: ExactConfigurationReference

    @model_validator(mode="after")
    def independent_receipts(self) -> Self:
        refs = (
            self.source_verification,
            self.parser_verification,
            self.embedding_verification,
            self.completion_verification,
        )
        if len({r.id for r in refs}) != len(refs):
            raise ValueError("ambiguous_completion_receipts")
        return self


class LiveCompletion(Definition):
    id: UUID
    target_id: UUID
    state_revision: int = Field(ge=1, strict=True)
    material: CompletionMaterial
    actor_id: UUID
    trace_id: UUID
    created_at: AwareDatetime

    def reference(self) -> ExactConfigurationReference:
        return ExactConfigurationReference(
            id=self.id, revision=1, sha256=digest(self.model_dump(mode="json"))
        )


class PublicationValidation(Definition):
    generation_id: UUID
    completion: ExactConfigurationReference
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    fidelity: ExactConfigurationReference
    coverage: ExactConfigurationReference
    human_acceptance: ExactConfigurationReference


class LivePublication(Definition):
    id: UUID
    asset_id: UUID
    source_revision: int = Field(ge=1, strict=True)
    generation_id: UUID
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    sources: tuple[SourceRecord, ...] = Field(min_length=1, max_length=20)
    completion: ExactConfigurationReference
    qualification: ExactConfigurationReference
    validation: PublicationValidation
    actor_id: UUID
    trace_id: UUID
    command_key: UUID
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: AwareDatetime

    @model_validator(mode="after")
    def exact_validation(self) -> Self:
        if (
            self.validation.generation_id != self.generation_id
            or self.validation.completion != self.completion
            or self.validation.source_digest != self.source_digest
        ):
            raise ValueError("publication_validation_mismatch")
        if len({s.id for s in self.sources}) != len(self.sources):
            raise ValueError("duplicate_publication_source")
        return self
