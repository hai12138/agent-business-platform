"""Closed F1–F3 values. Constructing a value never grants current authority."""

import hashlib
import ipaddress
import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Any, Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from agent_platform_api.content.configuration import ExactConfigurationReference as Reference
from agent_platform_api.provider_boundary import model_destination_location

Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Positive = Annotated[int, Field(strict=True, gt=0, le=10**12)]
Purpose = Literal["document_embedding", "query_embedding"]


class BrokerError(Exception):
    def __init__(self, code: str = "content_provider_unavailable") -> None:
        allowed = {
            "content_provider_unavailable",
            "content_provider_denied",
            "content_provider_expired",
            "content_provider_invalid_request",
            "content_provider_invalid_response",
            "content_provider_conflict",
            "content_provider_budget_exhausted",
            "content_provider_unknown",
            "content_provider_cancelled",
        }
        self.code = code if code in allowed else "content_provider_unavailable"
        super().__init__(self.code)


class Value(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, hide_input_in_errors=True
    )


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


class WorkloadContext(Value):
    actor_id: UUID
    asset_id: UUID
    source_revision: int = Field(strict=True, ge=1)
    generation_id: UUID
    source_digest: Hash
    configuration_digest: Hash
    purpose: Purpose
    command_id: UUID | None = None
    target_id: UUID | None = None
    state_revision: int | None = Field(default=None, strict=True, ge=1)
    attempt_id: UUID | None = None
    fence: UUID | None = None

    @model_validator(mode="after")
    def exact_parent(self) -> Self:
        document = self.purpose == "document_embedding"
        fields = (self.target_id, self.state_revision, self.attempt_id, self.fence)
        if document and (self.command_id is not None or any(v is None for v in fields)):
            raise ValueError("document_attempt_required")
        if not document and (self.command_id is None or any(v is not None for v in fields)):
            raise ValueError("query_command_required")
        return self


class SourceFile(Value):
    id: UUID
    sha256: Hash


class Envelope(Value):
    """Exact ordered input manifest from verified sources, never engine input."""

    digest: Hash
    input_bytes: int = Field(strict=True, ge=1, le=32768)
    items: int = Field(strict=True, ge=1, le=16)
    max_tokens: Positive


class BudgetPolicy(Value):
    id: UUID
    revision: int = Field(strict=True, ge=1)
    approval: Reference
    owner_id: UUID
    asset_id: UUID
    generation_id: UUID
    purpose: Purpose
    max_requests: int = Field(strict=True, ge=1, le=100)
    max_input_bytes: Positive
    max_tokens: Positive
    max_cost_minor: Positive
    request_max_tokens: Positive
    rate_numerator: Positive
    rate_denominator: Positive
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    issued_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def finite_policy(self) -> Self:
        if not timedelta(0) < self.expires_at - self.issued_at <= timedelta(hours=24):
            raise ValueError("bounded_policy_lifetime_required")
        if self.request_max_tokens > self.max_tokens:
            raise ValueError("request_budget_exceeds_total")
        return self

    def cost(self, tokens: int) -> int:
        return (tokens * self.rate_numerator + self.rate_denominator - 1) // self.rate_denominator

    def reference(self) -> Reference:
        return Reference(
            id=self.id, revision=self.revision, sha256=sha(canonical(self.model_dump(mode="json")))
        )


class Admission(Value):
    id: UUID
    revalidation: Reference | None = None
    profile: Literal["content-embedding-broker/1", "content-embedding-broker/2"] = (
        "content-embedding-broker/1"
    )
    context: WorkloadContext
    policy: BudgetPolicy
    model: Reference
    provider: str = Field(min_length=1, max_length=100)
    upstream_model: str = Field(pattern=r"^[A-Za-z0-9._:/-]{1,200}$")
    endpoint: str = Field(max_length=1000)
    allowed_addresses: tuple[str, ...] = Field(min_length=1, max_length=16)
    dimensions: int = Field(strict=True, ge=1, le=65536)
    credential: Reference
    credential_generation: UUID
    model_qualification: Reference
    source_manifest: Reference
    sources: tuple[SourceFile, ...] = Field(min_length=1, max_length=20)
    classification: Literal["Public", "Internal", "Sensitive", "Restricted"]
    engine_egress: Reference
    provider_egress: Reference
    engine_artifact: Reference
    network_proof: Reference
    engine_binding: Reference
    engine_instance: UUID
    engine_model_handle: str = Field(pattern=r"^[A-Za-z0-9._-]{1,128}$")
    envelopes: tuple[Envelope, ...] = Field(min_length=1, max_length=100)
    issued_at: AwareDatetime
    expires_at: AwareDatetime
    deadline_seconds: int = Field(strict=True, ge=1, le=30)

    @model_validator(mode="after")
    def closed_scope(self) -> Self:
        if self.revalidation is not None and (
            self.profile != "content-embedding-broker/2"
            or self.context.purpose != "query_embedding"
        ):
            raise ValueError("revalidation_cannot_admit_document")
        p, c = self.policy, self.context
        if (p.owner_id, p.asset_id, p.generation_id, p.purpose) != (
            c.actor_id,
            c.asset_id,
            c.generation_id,
            c.purpose,
        ):
            raise ValueError("policy_scope_mismatch")
        if not p.issued_at <= self.issued_at < self.expires_at <= p.expires_at:
            raise ValueError("admission_policy_lifetime_mismatch")
        target = urlsplit(self.endpoint)
        if (
            target.scheme not in ("https", "http")
            or not target.hostname
            or target.username
            or target.password
            or target.query
            or target.fragment
            or not target.path.endswith("/embeddings")
            or any(ord(x) < 33 for x in self.endpoint)
        ):
            raise ValueError("exact_https_embeddings_endpoint_required")
        _ = target.port
        if len(set(self.allowed_addresses)) != len(self.allowed_addresses):
            raise ValueError("duplicate_address")
        for address in self.allowed_addresses:
            parsed = ipaddress.ip_address(address)
            if (
                str(parsed) != address
                or model_destination_location(target.scheme, (address,)) is None
            ):
                raise ValueError("public_pinned_address_required")
        if (
            self.allowed_addresses
            and model_destination_location(target.scheme, self.allowed_addresses) is None
        ):
            raise ValueError("public_pinned_address_required")  # mixed public and private
        if len({x.id for x in self.sources}) != len(self.sources):
            raise ValueError("duplicate_source")
        if len({e.digest for e in self.envelopes}) != len(self.envelopes):
            raise ValueError("duplicate_envelope")
        for envelope in self.envelopes:
            if (
                envelope.max_tokens > p.request_max_tokens
                or p.cost(envelope.max_tokens) > p.max_cost_minor
            ):
                raise ValueError("envelope_exceeds_budget")
            if c.purpose == "query_embedding" and (
                envelope.items != 1 or envelope.input_bytes > 2000
            ):
                raise ValueError("query_envelope_exceeds_limit")
        if c.purpose == "query_embedding" and len(self.envelopes) != 1:
            raise ValueError("one_exact_query_required")
        proofs = (
            self.model_qualification,
            self.source_manifest,
            self.engine_egress,
            self.provider_egress,
            self.engine_artifact,
            self.network_proof,
            self.engine_binding,
            self.credential,
        )
        expected = len(proofs) - (self.engine_egress == self.provider_egress)
        if len({v.id for v in proofs}) != expected:
            raise ValueError("independent_proofs_required")
        return self

    @model_serializer(mode="wrap")
    def unchanged_original_shape(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if self.revalidation is None:
            data.pop("revalidation", None)
        return data

    def reference(self) -> Reference:
        return Reference(
            id=self.id, revision=1, sha256=sha(canonical(self.model_dump(mode="json")))
        )


class Lease(Value):
    id: UUID
    admission_id: UUID
    token_digest: Hash
    issued_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def finite_lifetime(self) -> Self:
        if not timedelta(0) < self.expires_at - self.issued_at <= timedelta(seconds=300):
            raise ValueError("bounded_lease_required")
        return self


class IssuedLease(Value):
    lease: Lease
    credential: SecretStr = Field(repr=False, exclude=True)


class Reservation(Value):
    id: UUID
    lease_id: UUID
    admission_id: UUID
    request_digest: Hash
    envelope_digest: Hash
    ordinal: int = Field(strict=True, ge=1, le=100)
    max_tokens: Positive
    max_cost_minor: Positive
    input_bytes: Positive
    trace_id: UUID


class Usage(Value):
    input_tokens: int = Field(strict=True, ge=0, le=10**12)
    total_tokens: int = Field(strict=True, ge=0, le=10**12)
    cost_minor: int = Field(strict=True, ge=0, le=10**24)
    provider_request_id: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def embeddings_usage(self) -> Self:
        if self.input_tokens != self.total_tokens:
            raise ValueError("contradictory_embedding_usage")
        return self


class Completion(Value):
    reservation_id: UUID
    disposition: Literal["succeeded", "rejected", "unknown", "cancelled"]
    response_digest: Hash | None = None
    usage: Usage | None = None
    response: bytes | None = Field(default=None, max_length=4194304, repr=False)
    trace_id: UUID

    def reference(self) -> Reference:
        return Reference(
            id=self.reservation_id,
            revision=1,
            sha256=sha(canonical(self.model_dump(mode="json", exclude={"response"}))),
        )

    @model_validator(mode="after")
    def result_shape(self) -> Self:
        if self.disposition in ("succeeded", "rejected") and (
            self.usage is None or self.response_digest is None
        ):
            raise ValueError("known_completion_requires_usage")
        if self.disposition == "succeeded":
            if self.response is None or sha(self.response) != self.response_digest:
                raise ValueError("success_response_digest_mismatch")
        elif self.response is not None:
            raise ValueError("unaccepted_response_must_be_withheld")
        if self.disposition in ("unknown", "cancelled") and (self.usage or self.response_digest):
            raise ValueError("unknown_cannot_fabricate_usage")
        return self


@dataclass(frozen=True)
class InternalWorkloadLease:
    """Trusted /2 matcher result; never an HTTP credential or caller-supplied identity."""

    lease: Lease
