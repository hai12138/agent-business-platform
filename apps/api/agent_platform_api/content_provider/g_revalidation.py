"""Append-only current evidence for a retained, already processed TEST workload.

This record does not replace an identity, a dispatch, or a spend allocation. Consumers
retain its exact reference. Reading it never signs another window.
"""

from datetime import datetime, timedelta
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.content.configuration import ExactConfigurationReference as Reference

from .domain import BrokerError, Hash, Positive, Value
from .g_domain import QualificationReceipt, Referenced

ProofKind = Literal["engine", "network", "model", "transform", "binding", "tariff", "source"]
KINDS = ("engine", "network", "model", "transform", "binding", "tariff", "source")


class RevalidatedProof(Value):
    kind: ProofKind
    original: Reference
    current: Reference


class WorkloadRevalidation(Referenced):
    environment: Literal["TEST"] = "TEST"
    actor_id: UUID
    asset_id: UUID
    generation_id: UUID
    source_digest: Hash
    configuration_digest: Hash
    incarnation: Reference
    binding: Reference
    document_admission: Reference
    completions: tuple[Reference, ...] = Field(min_length=1, max_length=100)
    proofs: tuple[RevalidatedProof, ...] = Field(min_length=7, max_length=7)
    max_total_requests: int = Field(strict=True, ge=2, le=100)
    max_total_cost_minor: Positive
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    artifact_digests: tuple[Hash, ...] = Field(min_length=1, max_length=20)
    review_digest: Hash
    issued_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def finite_original_scope(self) -> Self:
        if not timedelta(0) < self.expires_at - self.issued_at <= timedelta(hours=24):
            raise ValueError("bounded_revalidation_required")
        if tuple(p.kind for p in self.proofs) != KINDS:
            raise ValueError("seven_exact_revalidation_proofs_required")
        originals = {p.original.id for p in self.proofs}
        currents = {p.current.id for p in self.proofs}
        if len(originals) != 7 or len(currents) != 7 or originals & currents:
            raise ValueError("independent_revalidation_proofs_required")
        if len({c.id for c in self.completions}) != len(self.completions):
            raise ValueError("duplicate_revalidation_completion")
        if len(set(self.artifact_digests)) != len(self.artifact_digests):
            raise ValueError("duplicate_revalidation_artifact")
        return self

    def current_reference(self, original: Reference) -> Reference:
        rows = [p.current for p in self.proofs if p.original == original]
        if len(rows) != 1:
            raise BrokerError("content_provider_denied")
        return rows[0]


def validate_revalidated_proof(
    window: WorkloadRevalidation,
    proof: RevalidatedProof,
    original: QualificationReceipt,
    current: QualificationReceipt,
    now: datetime,
) -> None:
    """New evidence may change its measurement artifacts, never its semantic scope."""
    if (
        original.reference() != proof.original
        or current.reference() != proof.current
        or original.kind != proof.kind
        or current.kind != proof.kind
        or current.reviewer_id != window.actor_id
        or not current.issued_at
        <= window.issued_at
        <= now
        < window.expires_at
        <= current.expires_at
    ):
        raise BrokerError("content_provider_denied")
    for name in ("subject_digest", "tokens_per_byte", "tokens_per_item", "provenance", "checks"):
        if getattr(original, name) != getattr(current, name):
            raise BrokerError("content_provider_denied")
    old, new = original.security_waiver, current.security_waiver
    if (old is None) != (new is None):
        raise BrokerError("content_provider_denied")
    if old is not None and new is not None:
        changes = {"issued_at", "expires_at", "decision_digest"}
        if old.model_dump(exclude=changes) != new.model_dump(exclude=changes):
            raise BrokerError("content_provider_denied")
