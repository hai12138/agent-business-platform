"""G3 immutable measured reports and owner-confirmed coverage; no HTTP proof issuance."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, field_validator, model_validator

from agent_platform_api.business.domain import Definition
from agent_platform_api.capability.models import ContractModel
from agent_platform_api.content_provider.g_domain import (
    MappedSourceDeclaration,
    OwnerBudgetConfirmation,
)
from agent_platform_api.knowledge_engine.domain import RetrievalObservation

from .configuration import ExactConfigurationReference
from .domain import digest
from .live_contracts import Diagnostic, PublicationSummary, RetrieveLive

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class RequirementChoice(ContractModel):
    id: UUID
    description: str = Field(min_length=1, max_length=1000)


class BusinessRequirements(ContractModel):
    business_id: UUID
    business_name: str = Field(min_length=1, max_length=160)
    business_revision: int = Field(ge=1, strict=True)
    requirements: tuple[RequirementChoice, ...] = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def unique_requirements(self) -> Self:
        if len({r.id for r in self.requirements}) != len(self.requirements):
            raise ValueError("duplicate_publication_requirement")
        return self


class RequirementPage(ContractModel):
    schema_version: Literal["content-live/2"] = "content-live/2"
    items: tuple[BusinessRequirements, ...] = Field(max_length=100)
    next_offset: int | None = Field(default=None, ge=0, strict=True)


class SourceQuote(ContractModel):
    # Original content must not inherit Definition.str_strip_whitespace.
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=False)
    id: Sha256
    source_id: UUID
    file_id: UUID
    sha256: Sha256
    start_byte: int = Field(ge=0, strict=True)
    end_byte: int = Field(ge=1, strict=True)
    text: str = Field(min_length=1, max_length=16000)

    @model_validator(mode="after")
    def exact_range(self) -> Self:
        if self.end_byte - self.start_byte != len(self.text.encode("utf-8", errors="strict")):
            raise ValueError("invalid_quote_byte_range")
        if self.id != digest(self.model_dump(mode="json", exclude={"id"})):
            raise ValueError("invalid_quote_digest")
        return self


class ExactSourceFidelity(ContractModel):
    source_id: UUID
    kind: Literal["exact_bytes"] = "exact_bytes"


class MappedSourceFidelity(ContractModel):
    source_id: UUID
    kind: Literal["mapped_markdown"] = "mapped_markdown"
    policy: Literal["rc2-md-heading-paragraph-map/1"]
    mapping_digest: Sha256
    original_bytes: int = Field(ge=1, le=512, strict=True)
    extracted_bytes: int = Field(ge=1, le=511, strict=True)

    @model_validator(mode="after")
    def only_structural_separators(self) -> Self:
        if self.original_bytes - self.extracted_bytes not in (1, 2):
            raise ValueError("invalid_mapped_separator_count")
        return self


SourceFidelity = Annotated[ExactSourceFidelity | MappedSourceFidelity, Field(discriminator="kind")]


def require_fidelity_sources(values: tuple[SourceFidelity, ...], sources: set[UUID]) -> None:
    if len(values) != len(sources) or {value.source_id for value in values} != sources:
        raise ValueError("source_fidelity_set_mismatch")


class ValidationReport(ContractModel):
    id: UUID
    digest: Sha256
    asset_id: UUID
    generation_id: UUID
    source_revision: int = Field(ge=1, strict=True)
    source_digest: Sha256
    business_id: UUID
    business_name: str = Field(min_length=1, max_length=160)
    business_revision: int = Field(ge=1, strict=True)
    requirements: tuple[RequirementChoice, ...] = Field(min_length=1, max_length=300)
    quotes: tuple[SourceQuote, ...] = Field(min_length=1, max_length=400)
    fidelity: tuple[SourceFidelity, ...] = Field(min_length=1, max_length=20)
    created_at: AwareDatetime

    @model_validator(mode="after")
    def unique_evidence(self) -> Self:
        if len({r.id for r in self.requirements}) != len(self.requirements):
            raise ValueError("duplicate_publication_requirement")
        if len({q.id for q in self.quotes}) != len(self.quotes):
            raise ValueError("duplicate_publication_quote")
        require_fidelity_sources(self.fidelity, {q.source_id for q in self.quotes})
        for source in self.fidelity:
            quotes = tuple(q for q in self.quotes if q.source_id == source.source_id)
            if len({(q.file_id, q.sha256) for q in quotes}) != 1:
                raise ValueError("publication_source_identity_mismatch")
            offset = 0
            for quote in quotes:
                if quote.start_byte != offset:
                    raise ValueError("invalid_publication_source_partition")
                offset = quote.end_byte
            if isinstance(source, MappedSourceFidelity) and source.original_bytes != offset:
                raise ValueError("mapped_publication_byte_count_mismatch")
        return self


class SourceMeasurement(Definition):
    source_id: UUID
    file_id: UUID
    sha256: Sha256
    media_type: Literal["text/plain", "text/markdown"]
    readback_digest: Sha256
    comparison_digest: Sha256
    chunk_count: int = Field(ge=1, le=20, strict=True)


class ReportRecord(Definition):
    report: ValidationReport
    command_id: UUID
    actor_id: UUID
    trace_id: UUID
    configuration_digest: Sha256
    mapping_digest: Sha256
    business_digest: Sha256
    completion: ExactConfigurationReference
    qualification: ExactConfigurationReference
    measurements: tuple[SourceMeasurement, ...] = Field(min_length=1, max_length=20)
    provider_completions: tuple[ExactConfigurationReference, ...] = Field(
        min_length=1, max_length=100
    )

    def calculated_digest(self) -> str:
        data = self.model_dump(mode="json")
        del data["report"]["digest"]
        return digest(data)

    @model_validator(mode="after")
    def exact_digest(self) -> Self:
        if self.report.digest != self.calculated_digest():
            raise ValueError("invalid_validation_report_digest")
        if len({s.source_id for s in self.measurements}) != len(self.measurements):
            raise ValueError("duplicate_source_measurement")
        require_fidelity_sources(self.report.fidelity, {s.source_id for s in self.measurements})
        for source in self.measurements:
            if any(
                (q.file_id, q.sha256) != (source.file_id, source.sha256)
                for q in self.report.quotes
                if q.source_id == source.source_id
            ):
                raise ValueError("report_measured_source_mismatch")
        if len({c.id for c in self.provider_completions}) != len(self.provider_completions):
            raise ValueError("duplicate_provider_completion")
        return self


class QuoteConfirmation(ContractModel):
    requirement_id: UUID
    quote_ids: tuple[Sha256, ...] = Field(min_length=1, max_length=20)
    confirmed: Literal[True]

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit_confirmation(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("explicit_confirmation_required")
        return True

    @model_validator(mode="after")
    def unique_quotes(self) -> Self:
        if len(set(self.quote_ids)) != len(self.quote_ids):
            raise ValueError("duplicate_quote_confirmation")
        return self


class PreparePublication(ContractModel):
    operation: Literal["prepare_publication"]
    generation_id: UUID
    expected_revision: int = Field(ge=1, strict=True)
    business_id: UUID
    business_revision: int = Field(ge=1, strict=True)
    requirement_ids: tuple[UUID, ...] = Field(min_length=1, max_length=300)
    idempotency_key: UUID

    @model_validator(mode="after")
    def unique_requirements(self) -> Self:
        if len(set(self.requirement_ids)) != len(self.requirement_ids):
            raise ValueError("duplicate_publication_requirement")
        return self


class PublishReport(ContractModel):
    operation: Literal["publish"]
    generation_id: UUID
    expected_revision: int = Field(ge=1, strict=True)
    report_id: UUID
    report_digest: Sha256
    confirmations: tuple[QuoteConfirmation, ...] = Field(min_length=1, max_length=300)
    idempotency_key: UUID

    @model_validator(mode="after")
    def unique_requirements(self) -> Self:
        if len({c.requirement_id for c in self.confirmations}) != len(self.confirmations):
            raise ValueError("duplicate_requirement_confirmation")
        return self


class ProcessLive(ContractModel):
    operation: Literal["process"]
    generation_id: UUID
    expected_revision: int = Field(ge=1, strict=True)
    idempotency_key: UUID
    budget: OwnerBudgetConfirmation


class RetrieveBudgeted(RetrieveLive):
    budget: OwnerBudgetConfirmation


class VerifyProcess(ContractModel):
    operation: Literal["verify_process"]
    generation_id: UUID
    expected_revision: int = Field(ge=1, strict=True)
    idempotency_key: UUID


PublicationBody = Annotated[PreparePublication | PublishReport, Field(discriminator="operation")]


StoredBody = Annotated[
    PreparePublication | PublishReport | ProcessLive | VerifyProcess,
    Field(discriminator="operation"),
]


class PublicationSummaryV2(PublicationSummary):
    report_id: UUID | None = None
    report_digest: Sha256 | None = None

    @model_validator(mode="after")
    def exact_report(self) -> Self:
        if (self.report_id is None) != (self.report_digest is None):
            raise ValueError("incomplete_publication_report")
        return self


class ReportResult(ContractModel):
    report: ValidationReport


class PublishedReportResult(ContractModel):
    publication: PublicationSummaryV2


class ProcessingSummary(ContractModel):
    generation_id: UUID
    processing_state: Literal["pending_verification", "complete"]
    completion_id: UUID | None

    @model_validator(mode="after")
    def exact_completion(self) -> Self:
        if (self.processing_state == "complete") != (self.completion_id is not None):
            raise ValueError("processing_completion_mismatch")
        return self


class ProcessingResult(ContractModel):
    processing: ProcessingSummary


class RetrievalResultV2(ContractModel):
    retrieval: RetrievalObservation


class PublicationReceipt(ContractModel):
    schema_version: Literal["content-live/2"] = "content-live/2"
    id: UUID
    asset_id: UUID
    generation_id: UUID
    operation: Literal["prepare_publication", "publish", "process", "verify_process", "retrieve"]
    idempotency_key: UUID
    status: Literal["accepted", "pending_verification", "completed", "blocked"]
    diagnostic_code: Diagnostic | None = None
    result: ReportResult | PublishedReportResult | ProcessingResult | RetrievalResultV2 | None = (
        None
    )

    @model_validator(mode="after")
    def exact_outcome(self) -> Self:
        if self.status == "completed":
            expected = {
                "prepare_publication": ReportResult,
                "publish": PublishedReportResult,
                "process": ProcessingResult,
                "verify_process": ProcessingResult,
                "retrieve": RetrievalResultV2,
            }[self.operation]
            if not isinstance(self.result, expected) or self.diagnostic_code is not None:
                raise ValueError("invalid_publication_outcome")
            if isinstance(self.result, (ReportResult, PublishedReportResult)):
                value = (
                    self.result.report
                    if isinstance(self.result, ReportResult)
                    else self.result.publication
                )
                if value.asset_id != self.asset_id or value.generation_id != self.generation_id:
                    raise ValueError("cross_generation_publication_outcome")
                if (
                    isinstance(self.result, PublishedReportResult)
                    and self.result.publication.report_id is None
                ):
                    raise ValueError("publication_report_required")
            elif isinstance(self.result, ProcessingResult):
                if self.result.processing.generation_id != self.generation_id:
                    raise ValueError("cross_generation_processing_outcome")
                expected_state = (
                    "pending_verification" if self.operation == "process" else "complete"
                )
                if self.result.processing.processing_state != expected_state:
                    raise ValueError("processing_operation_state_mismatch")
            elif (
                isinstance(self.result, RetrievalResultV2)
                and self.result.retrieval.generation_id != self.generation_id
            ):
                raise ValueError("cross_generation_retrieval_outcome")
        elif self.result is not None or (self.status == "blocked" and self.diagnostic_code is None):
            raise ValueError("invalid_publication_outcome")
        return self


class PublicationCommand(Definition):
    id: UUID
    asset_id: UUID
    actor_id: UUID
    trace_id: UUID
    request_digest: Sha256
    body: StoredBody
    qualification_id: UUID
    created_at: AwareDatetime


class CoverageAcceptance(Definition):
    id: UUID
    command_id: UUID
    report_id: UUID
    report_digest: Sha256
    actor_id: UUID
    trace_id: UUID
    confirmations: tuple[QuoteConfirmation, ...] = Field(min_length=1, max_length=300)
    created_at: AwareDatetime

    def reference(self) -> ExactConfigurationReference:
        return ExactConfigurationReference(
            id=self.id, revision=1, sha256=digest(self.model_dump(mode="json"))
        )


class VerificationProof(Definition):
    kind: Literal["source", "parser", "embedding", "completion"]
    reference: ExactConfigurationReference


class SourceValidation(Definition):
    id: UUID
    generation_id: UUID
    target_id: UUID
    state_revision: int = Field(ge=1, strict=True)
    attempt_id: UUID
    fence: UUID
    actor_id: UUID
    trace_id: UUID
    source_digest: Sha256
    configuration_digest: Sha256
    mapping_digest: Sha256
    qualification: ExactConfigurationReference
    measurements: tuple[SourceMeasurement, ...] = Field(min_length=1, max_length=20)
    quotes: tuple[SourceQuote, ...] = Field(min_length=1, max_length=400)
    fidelity: tuple[SourceFidelity, ...] = Field(min_length=1, max_length=20)
    mapped_sources: tuple[MappedSourceDeclaration, ...] = Field(max_length=20)
    provider_completions: tuple[ExactConfigurationReference, ...] = Field(
        min_length=1, max_length=100
    )
    created_at: AwareDatetime

    def reference(self) -> ExactConfigurationReference:
        return ExactConfigurationReference(
            id=self.id, revision=1, sha256=digest(self.model_dump(mode="json"))
        )

    def proof(
        self, kind: Literal["source", "parser", "embedding", "completion"]
    ) -> ExactConfigurationReference:
        from uuid import uuid5

        return ExactConfigurationReference(
            id=uuid5(self.id, kind),
            revision=1,
            sha256=digest({"kind": kind, "validation": self.reference().model_dump(mode="json")}),
        )

    @model_validator(mode="after")
    def exact_source_partition(self) -> Self:
        if len({s.source_id for s in self.measurements}) != len(self.measurements):
            raise ValueError("duplicate_source_measurement")
        if len({c.id for c in self.provider_completions}) != len(self.provider_completions):
            raise ValueError("duplicate_provider_completion")
        if len({q.id for q in self.quotes}) != len(self.quotes):
            raise ValueError("duplicate_source_quote")
        sources = {s.source_id for s in self.measurements}
        if {q.source_id for q in self.quotes} != sources:
            raise ValueError("source_quote_set_mismatch")
        require_fidelity_sources(self.fidelity, sources)
        mapped = {f.source_id: f for f in self.fidelity if isinstance(f, MappedSourceFidelity)}
        if len(self.mapped_sources) != len(mapped) or {
            s.source_id for s in self.mapped_sources
        } != set(mapped):
            raise ValueError("mapped_declaration_set_mismatch")
        for declared in self.mapped_sources:
            value = mapped[declared.source_id]
            measured = next(s for s in self.measurements if s.source_id == declared.source_id)
            if (
                value.mapping_digest,
                value.original_bytes,
                value.extracted_bytes,
                measured.file_id,
                measured.sha256,
                measured.media_type,
                measured.chunk_count,
            ) != (
                declared.mapping.digest(),
                declared.mapping.source_bytes,
                declared.mapping.extracted_bytes,
                declared.file_id,
                declared.mapping.source_sha256,
                "text/markdown",
                1,
            ):
                raise ValueError("mapped_fidelity_mismatch")
        for source in self.measurements:
            quotes = [q for q in self.quotes if q.source_id == source.source_id]
            if len(quotes) != source.chunk_count:
                raise ValueError("incomplete_source_quotes")
            offset = 0
            for quote in quotes:
                if quote.start_byte != offset or (quote.file_id, quote.sha256) != (
                    source.file_id,
                    source.sha256,
                ):
                    raise ValueError("invalid_source_partition")
                offset = quote.end_byte
        return self
