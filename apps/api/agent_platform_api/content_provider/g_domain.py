"""Approved G1/G2 values. Public confirmations only tighten retained operator ceilings."""

from datetime import timedelta
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    Field,
    SecretStr,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from agent_platform_api.content.configuration import ExactConfigurationReference as Reference
from agent_platform_api.knowledge_engine.rc2_source_mapping import (
    MAPPING_POLICY,
    MarkdownSourceMapping,
)

from .domain import (
    BudgetPolicy,
    Envelope,
    Hash,
    Positive,
    Purpose,
    SourceFile,
    Value,
    canonical,
    sha,
)

Name = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:/@-]{1,200}$")]


class Referenced(Value):
    id: UUID
    revision: int = Field(default=1, strict=True, ge=1)

    def reference(self) -> Reference:
        return Reference(
            id=self.id, revision=self.revision, sha256=sha(canonical(self.model_dump(mode="json")))
        )


class WorkloadIncarnation(Referenced):
    profile: Literal["content-embedding-broker/2"] = "content-embedding-broker/2"
    engine_instance: UUID
    token_digest: Hash
    broker_endpoint: str = Field(pattern=r"^https://localhost:[1-9][0-9]{0,4}/v1$")
    engine_artifact: Reference
    network_proof: Reference
    qualification: Reference
    issued_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def finite(self) -> Self:
        if not timedelta(0) < self.expires_at - self.issued_at <= timedelta(hours=24):
            raise ValueError("bounded_incarnation_required")
        if int(self.broker_endpoint.split(":")[-1].split("/")[0]) > 65535:
            raise ValueError("invalid_broker_port")
        return self


class IssuedWorkload(Value):
    incarnation: WorkloadIncarnation
    credential: SecretStr = Field(exclude=True, repr=False)


class QualifiedBinding(Referenced):
    incarnation: Reference
    provider_instance: Name
    dataset_tenant_model_ref: Name
    wire_model: Name
    model: Reference
    provider: str = Field(min_length=1, max_length=100)
    upstream_model: Name
    endpoint: str = Field(max_length=1000)
    allowed_addresses: tuple[str, ...] = Field(min_length=1, max_length=16)
    dimensions: int = Field(strict=True, ge=1, le=65536)
    credential: Reference
    credential_generation: UUID
    model_qualification: Reference
    configuration_readback: Reference
    transform_qualification: Reference
    processing: Reference
    provider_destination_id: UUID
    provider_egress: Reference
    engine_destination_id: UUID
    engine_endpoint: str = Field(pattern=r"^https://localhost:[1-9][0-9]{0,4}$")
    engine_egress: Reference
    issued_at: AwareDatetime
    expires_at: AwareDatetime


class SpendBounds(Value):
    max_requests: int = Field(strict=True, ge=1, le=100)
    max_input_bytes: Positive
    max_tokens: Positive
    max_cost_minor: Positive
    request_max_tokens: Positive
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def request_within_total(self) -> Self:
        if self.request_max_tokens > self.max_tokens:
            raise ValueError("per_request_above_total")
        return self


class OperatorCeiling(Referenced):
    """Operator-controlled retained approval; never accepted from a content HTTP request."""

    actor_id: UUID
    asset_id: UUID
    generation_id: UUID
    purpose: Purpose
    binding: Reference
    classification: Literal["Public", "Internal", "Sensitive", "Restricted"]
    bounds: SpendBounds
    rate_numerator: Positive
    rate_denominator: Positive
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    tariff_qualification: Reference
    reviewed_evidence: Reference
    issued_at: AwareDatetime

    @model_validator(mode="after")
    def finite(self) -> Self:
        if not timedelta(0) < self.bounds.expires_at - self.issued_at <= timedelta(hours=24):
            raise ValueError("bounded_operator_ceiling_required")
        return self


class BudgetModelSummary(Value):
    registry_id: UUID
    revision: int = Field(strict=True, ge=1)
    name: str = Field(min_length=1, max_length=200)
    provider: str = Field(min_length=1, max_length=100)
    model_id: Name
    credential_generation: UUID
    dimensions: int = Field(strict=True, ge=1, le=65536)


class BudgetSourceSummary(Value):
    file_id: UUID
    name: str = Field(min_length=1, max_length=255)
    sha256: Hash
    byte_length: int = Field(strict=True, ge=1, le=1048576)


class BudgetDestinationSummary(Value):
    id: UUID
    purpose: Literal["engine", "provider"]
    endpoint: str = Field(min_length=1, max_length=1000)


class BudgetOffer(Value):
    schema_version: Literal["content-budget-offer/2"] = "content-budget-offer/2"
    actor_id: UUID
    asset_id: UUID
    generation_id: UUID
    purpose: Purpose
    command_key: UUID
    request_digest: Hash
    source_digest: Hash
    configuration_digest: Hash
    ceiling: Reference
    binding: Reference
    model: BudgetModelSummary
    classification: Literal["Public", "Internal", "Sensitive", "Restricted"]
    destinations: tuple[BudgetDestinationSummary, ...] = Field(min_length=2, max_length=2)
    sources: tuple[BudgetSourceSummary, ...] = Field(min_length=1, max_length=20)
    query: str | None = Field(default=None, min_length=1, max_length=500)
    bounds: SpendBounds
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    rate_numerator: Positive
    rate_denominator: Positive

    def digest(self) -> str:
        return sha(canonical(self.model_dump(mode="json")))


class OwnerBudgetConfirmation(SpendBounds):
    offer_digest: Hash


class OwnerConsent(Referenced):
    offer: BudgetOffer
    confirmed: OwnerBudgetConfirmation
    policy: BudgetPolicy
    trace_id: UUID
    created_at: AwareDatetime

    @model_validator(mode="after")
    def exact_tightening(self) -> Self:
        if self.confirmed.offer_digest != self.offer.digest():
            raise ValueError("stale_budget_offer")
        for name in (
            "max_requests",
            "max_input_bytes",
            "max_tokens",
            "max_cost_minor",
            "request_max_tokens",
            "expires_at",
        ):
            if getattr(self.confirmed, name) > getattr(self.offer.bounds, name):
                raise ValueError("budget_increase_forbidden")
            if getattr(self.policy, name) != getattr(self.confirmed, name):
                raise ValueError("policy_confirmation_mismatch")
        if (
            self.policy.owner_id,
            self.policy.asset_id,
            self.policy.generation_id,
            self.policy.purpose,
        ) != (
            self.offer.actor_id,
            self.offer.asset_id,
            self.offer.generation_id,
            self.offer.purpose,
        ) or (self.policy.currency, self.policy.rate_numerator, self.policy.rate_denominator) != (
            self.offer.currency,
            self.offer.rate_numerator,
            self.offer.rate_denominator,
        ):
            raise ValueError("consent_scope_mismatch")
        return self


# H is an explicit measured transform review, not inferred from a Markdown media type.
MAPPED_TRANSFORM_CHECKS = frozenset(
    {
        "policy:" + MAPPING_POLICY,
        "cl100k_asset_and_byte_bpe_verified",
        "general_512_zero_overlap_children_context_fixed",
        "mapped_readback_and_embedding_envelopes_measured",
    }
)


class MappedSourceDeclaration(Value):
    source_id: UUID
    file_id: UUID
    mapping: MarkdownSourceMapping


class SourceManifest(Referenced):
    profile: Literal["rc2-exact-text-manifest/1", "rc2-source-manifest/2"] = (
        "rc2-exact-text-manifest/1"
    )
    generation_id: UUID
    source_digest: Hash
    configuration_digest: Hash
    purpose: Purpose
    transform: Reference
    sources: tuple[SourceFile, ...] = Field(min_length=1, max_length=20)
    envelopes: tuple[Envelope, ...] = Field(min_length=1, max_length=100)
    query_digest: Hash | None = None
    mapped_sources: tuple[MappedSourceDeclaration, ...] = Field(default=(), max_length=20)

    @model_validator(mode="after")
    def declared_mapping(self) -> Self:
        if self.profile == "rc2-exact-text-manifest/1":
            if self.mapped_sources:
                raise ValueError("exact_manifest_cannot_claim_mapping")
            return self
        if self.purpose != "document_embedding" or not self.mapped_sources:
            raise ValueError("mapped_document_declaration_required")
        sources = {s.id: s.sha256 for s in self.sources}
        if len({d.source_id for d in self.mapped_sources}) != len(self.mapped_sources) or len(
            {d.file_id for d in self.mapped_sources}
        ) != len(self.mapped_sources):
            raise ValueError("duplicate_mapped_source")
        for declaration in self.mapped_sources:
            if (
                sources.get(declaration.file_id) != declaration.mapping.source_sha256
                or declaration.mapping.transform != self.transform
            ):
                raise ValueError("mapped_source_scope_mismatch")
        return self

    @model_serializer(mode="wrap")
    def unchanged_exact_shape(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if self.profile == "rc2-exact-text-manifest/1":
            data.pop("mapped_sources", None)
        return data


class EnvelopeOwnership(Value):
    incarnation_id: UUID
    binding_id: UUID
    match_digest: Hash
    envelope_digest: Hash
    admission_id: UUID
    consent_id: UUID
    lease_id: UUID
    trace_id: UUID


def envelope_match_digest(
    incarnation: UUID, wire_model: str, dimensions: int, envelope_digest: str
) -> str:
    return sha(
        canonical(
            {
                "incarnation": str(incarnation),
                "model": wire_model,
                "dimensions": dimensions,
                "input_digest": envelope_digest,
            }
        )
    )


def match_digest(incarnation: UUID, binding: QualifiedBinding, inputs: list[str]) -> str:
    return envelope_match_digest(
        incarnation, binding.wire_model, binding.dimensions, sha(canonical(inputs))
    )


class QualificationReceipt(Referenced):
    """Deployment operator's immutable review of measured artifacts, never a content request."""

    provenance: Literal["operator_reviewed_measurement"] = "operator_reviewed_measurement"
    kind: Literal["engine", "network", "model", "transform", "tariff", "binding", "source"]
    subject_digest: Hash
    tokens_per_byte: int | None = Field(default=None, strict=True, ge=1, le=100)
    tokens_per_item: int | None = Field(default=None, strict=True, ge=0, le=10000)
    artifact_digests: tuple[Hash, ...] = Field(min_length=1, max_length=20)
    checks: tuple[str, ...] = Field(min_length=1, max_length=32)
    reviewer_id: UUID
    review_digest: Hash
    issued_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def complete_review(self) -> Self:
        required = {
            "engine": {"exact_artifact", "public_api", "no_unresolved_security_gate"},
            "network": {
                "engine_only_broker",
                "provider_only_platform",
                "no_proxy",
                "no_redirect",
                "no_secret_or_input_logs",
                "incarnation_isolated",
            },
            "model": {
                "exact_model_credential",
                "embedding_dimensions_measured",
                "finite_response_profile",
                "token_bound_measured",
            },
            "transform": {
                "exact_source_batches",
                "no_trimming",
                "no_cache_omission",
                "fixed_parser_configuration",
            },
            "tariff": {"exact_currency", "conservative_rate", "current_provider_tariff"},
            "binding": {
                "public_readback",
                "exact_wire_to_tenant_mapping",
                "workload_token_only",
                "no_setup_provider_dispatch",
            },
            "source": {"exact_source_hashes", "classification_reviewed", "exact_configuration"},
        }
        if (self.kind == "model") != (
            self.tokens_per_byte is not None and self.tokens_per_item is not None
        ):
            raise ValueError("measured_token_bound_required_only_for_model")
        if self.kind != "model" and (
            self.tokens_per_byte is not None or self.tokens_per_item is not None
        ):
            raise ValueError("unexpected_token_bound")
        expected = required[self.kind]
        if self.kind == "transform" and "policy:" + MAPPING_POLICY in self.checks:
            expected = expected | MAPPED_TRANSFORM_CHECKS
        if set(self.checks) != expected or len(set(self.checks)) != len(self.checks):
            raise ValueError("incomplete_qualification_review")
        if not timedelta(0) < self.expires_at - self.issued_at <= timedelta(hours=24):
            raise ValueError("bounded_qualification_required")
        return self

    @property
    def mapped_markdown_qualified(self) -> bool:
        return self.kind == "transform" and MAPPED_TRANSFORM_CHECKS.issubset(self.checks)
