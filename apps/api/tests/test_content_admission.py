"""Synthetic qualification contract only; no verified model, engine or external effect."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.content.admission import (
    QualificationEvidence,
    ResolvedKnowledgeReferences,
    UnavailableQualificationSource,
    validate_qualification,
)
from agent_platform_api.content.configuration import (
    ConfiguredGeneration,
    ExactConfigurationReference,
    LocalKnowledgeConfiguration,
)
from agent_platform_api.content.domain import ContentError, SourceRecord, digest


def exact(label: str) -> ExactConfigurationReference:
    return ExactConfigurationReference(id=uuid4(), revision=1, sha256=digest({"fixture": label}))


def synthetic_evidence(
    generation: ConfiguredGeneration,
    resolved: ResolvedKnowledgeReferences,
    now: datetime,
) -> QualificationEvidence:
    return QualificationEvidence(
        id=uuid4(),
        provenance="contract_fixture",
        generation_id=generation.id,
        source_digest=generation.source_digest,
        references=resolved,
        engine_receipt=exact("engine"),
        embedding_receipt=exact("embedding"),
        credential_receipt=exact("credential"),
        budget_receipt=exact("budget"),
        egress_receipt=exact("egress"),
        issued_at=now - timedelta(seconds=1),
        expires_at=now + timedelta(minutes=10),
    )


def fixture() -> tuple[
    ConfiguredGeneration, ResolvedKnowledgeReferences, QualificationEvidence, datetime
]:
    now = datetime(2026, 10, 4, tzinfo=UTC)
    config = LocalKnowledgeConfiguration(
        id=uuid4(),
        revision=1,
        environment="TEST",
        engine=exact("engine"),
        processing=exact("processing"),
        embedding=exact("embedding"),
        egress=exact("egress"),
    )
    sources = (
        SourceRecord(
            id=uuid4(), file_id=uuid4(), sha256=digest("fixture bytes"), label="Fixture", position=0
        ),
    )
    generation = ConfiguredGeneration(
        id=uuid4(),
        asset_id=uuid4(),
        source_revision=1,
        sources=sources,
        source_digest=digest([s.model_dump(mode="json") for s in sources]),
        configuration=config,
        configuration_digest=config.reference().sha256,
        actor_id=uuid4(),
        trace_id=uuid4(),
        idempotency_key=uuid4(),
        request_digest=digest("fixture request"),
        event_id=uuid4(),
        created_at=now,
    )
    resolved = ResolvedKnowledgeReferences(
        configuration_digest=generation.configuration_digest,
        engine=config.engine,
        processing=config.processing,
        embedding=config.embedding,
        egress=config.egress,
        provider="fixture",
        model_id="fixture-embedding",
        endpoint_digest=digest("fixture endpoint"),
        dimensions=8,
    )
    return generation, resolved, synthetic_evidence(generation, resolved, now), now


def test_complete_contract_fixture_is_not_a_production_qualification_source() -> None:
    generation, resolved, evidence, now = fixture()
    assert validate_qualification(generation, resolved, evidence, now) == evidence
    with pytest.raises(ContentError, match="trusted_qualification_unavailable"):
        UnavailableQualificationSource().read(generation.id)


@pytest.mark.parametrize(
    "field,value",
    [
        ("provider", "other-provider"),
        ("model_id", "other-model"),
        ("dimensions", 16),
        ("endpoint_digest", "0" * 64),
        ("configuration_digest", "0" * 64),
    ],
)
def test_evidence_must_match_exact_resolved_provider_model_dimension(
    field: str, value: object
) -> None:
    generation, resolved, evidence, now = fixture()
    data = evidence.model_dump(mode="json")
    data["references"][field] = value
    changed = QualificationEvidence.model_validate(data)
    with pytest.raises(ContentError, match="reference_mismatch"):
        validate_qualification(generation, resolved, changed, now)


@pytest.mark.parametrize("delta", [-601, 2])
def test_expired_or_future_evidence_rejects(delta: int) -> None:
    generation, resolved, evidence, now = fixture()
    data = evidence.model_dump()
    data.update(
        issued_at=now + timedelta(seconds=delta), expires_at=now + timedelta(seconds=delta + 600)
    )
    with pytest.raises(ContentError, match="expired_or_future"):
        validate_qualification(
            generation, resolved, QualificationEvidence.model_validate(data), now
        )


@pytest.mark.parametrize(
    "field,value", [("generation_id", str(uuid4())), ("source_digest", "0" * 64)]
)
def test_foreign_generation_or_source_cannot_reuse_evidence(field: str, value: object) -> None:
    generation, resolved, evidence, now = fixture()
    changed = QualificationEvidence.model_validate({**evidence.model_dump(), field: value})
    with pytest.raises(ContentError, match="generation_mismatch"):
        validate_qualification(generation, resolved, changed, now)


@pytest.mark.parametrize(
    "field,value",
    [("ready", True), ("provenance", "platform_qualification"), ("issuer_verified", True)],
)
def test_caller_claims_cannot_create_live_qualification(field: str, value: object) -> None:
    _, _, evidence, _ = fixture()
    with pytest.raises(ValidationError):
        QualificationEvidence.model_validate({**evidence.model_dump(), field: value})


def test_receipt_roles_and_long_lifetime_are_not_interchangeable() -> None:
    _, _, evidence, now = fixture()
    with pytest.raises(ValidationError, match="ambiguous_qualification_receipts"):
        QualificationEvidence.model_validate(
            {**evidence.model_dump(), "budget_receipt": evidence.engine_receipt}
        )
    with pytest.raises(ValidationError, match="invalid_qualification_lifetime"):
        QualificationEvidence.model_validate(
            {**evidence.model_dump(), "expires_at": now + timedelta(days=2)}
        )
