"""Synthetic tests for explicit TEST acceptance; no actual risk/engine qualification."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_content_live_rc2 import synthetic_material
from test_content_provider_workload_g import CHECKS

from agent_platform_api.content.live_domain import LiveQualification, LiveQualificationMaterial
from agent_platform_api.content_provider.domain import BrokerError, canonical, sha
from agent_platform_api.content_provider.g_domain import (
    QualificationReceipt,
    WorkloadIncarnation,
    security_waiver_for,
)
from agent_platform_api.content_provider.security_waiver import TestSecurityWaiver as SecurityWaiver

NOW = datetime(2026, 11, 2, tzinfo=UTC)


@pytest.fixture
def waiver():
    material = synthetic_material()
    return SecurityWaiver(
        open_findings=68,
        decision_digest=sha(b"synthetic decision"),
        scan_digest=sha(b"synthetic scan"),
        accepted_by=uuid4(),
        engine_instance=uuid4(),
        engine_artifact=material.profile.reference(),
        actor_id=uuid4(),
        asset_id=material.asset_id,
        generation_id=material.generation_id,
        source_digest=material.source_digest,
        configuration_digest=material.configuration_digest,
        waived_checks=(
            "no_unresolved_security_gate",
            "engine_only_broker",
            "no_secret_or_input_logs",
            "incarnation_isolated",
        ),
        issued_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )


def review(kind, waiver=None):
    checks = set(CHECKS[kind])
    removed = checks.intersection(waiver.waived_checks) if waiver else set()
    payload = dict(
        id=uuid4(),
        kind=kind,
        subject_digest="a" * 64,
        artifact_digests=(sha(b"synthetic measurement"),),
        checks=tuple(sorted(checks)),
        reviewer_id=uuid4(),
        review_digest="b" * 64,
        issued_at=NOW,
        expires_at=NOW + timedelta(minutes=10),
        tokens_per_byte=1 if kind == "model" else None,
        tokens_per_item=0 if kind == "model" else None,
    )
    if waiver:
        payload.update(
            security_waiver=waiver,
            reviewer_id=waiver.accepted_by,
            artifact_digests=(waiver.decision_digest, waiver.scan_digest),
            checks=tuple(
                sorted((checks - removed) | ({"test_security_waiver"} if removed else set()))
            ),
        )
        if kind == "engine":
            payload["subject_digest"] = waiver.engine_artifact.sha256
    return QualificationReceipt(**payload)


def change(model, **updates):
    return type(model).model_validate({**model.model_dump(), **updates})


@pytest.mark.parametrize("kind", tuple(CHECKS))
def test_original_strict_shape_and_checks_preserved(kind):
    value = review(kind)
    raw = value.model_dump(mode="json")
    assert "security_waiver" not in raw
    assert set(raw["checks"]) == set(CHECKS[kind])
    assert value.reference().sha256 == sha(canonical(raw))
    assert QualificationReceipt.model_validate(raw) == value
    with pytest.raises(ValidationError):
        change(value, checks=tuple(c for c in value.checks if c != value.checks[0]))


@pytest.mark.parametrize(
    "field,value",
    [
        ("environment", "PROD"),
        ("disposition", "admitted"),
        ("finding_status", "CLOSED"),
        ("open_findings", 0),
        ("waived_checks", ("no_proxy",)),
        ("waived_checks", ("provider_only_platform",)),
        ("waived_checks", ("exact_source_batches",)),
        ("waived_checks", ("token_bound_measured",)),
        ("waived_checks", ("conservative_rate",)),
        ("waived_checks", ("engine_only_broker",)),
        ("waived_checks", ("no_unresolved_security_gate", "no_unresolved_security_gate")),
        ("expires_at", NOW),
        ("expires_at", NOW + timedelta(hours=24, seconds=1)),
    ],
)
def test_only_explicit_finite_four_security_checks_may_be_accepted(waiver, field, value):
    with pytest.raises(ValidationError):
        change(waiver, **{field: value})


@pytest.mark.parametrize("kind", ["model", "transform", "tariff", "binding", "source"])
def test_functional_qualification_cannot_use_waiver(waiver, kind):
    with pytest.raises(ValidationError):
        review(kind, waiver)


@pytest.mark.parametrize("kind", ["engine", "network"])
def test_accepted_conditions_are_not_reported_as_passed(waiver, kind):
    value = review(kind, waiver)
    assert set(value.checks).isdisjoint(waiver.waived_checks)
    assert "test_security_waiver" in value.checks
    assert value.security_waiver.finding_status == "OPEN"
    with pytest.raises(ValidationError):
        change(value, checks=CHECKS[kind])
    with pytest.raises(ValidationError):
        change(value, security_waiver=None)
    with pytest.raises(ValidationError):
        change(value, reviewer_id=uuid4())
    with pytest.raises(ValidationError):
        change(value, artifact_digests=(waiver.scan_digest,))
    with pytest.raises(ValidationError):
        change(value, expires_at=waiver.expires_at + timedelta(seconds=1))


@pytest.mark.parametrize(
    "field",
    [
        "actor_id",
        "asset_id",
        "generation_id",
        "engine_instance",
        "source_digest",
        "configuration_digest",
        "engine_artifact",
    ],
)
def test_current_scope_must_match_every_exact_identity(waiver, field):
    values = {
        k: getattr(waiver, k)
        for k in (
            "actor_id",
            "asset_id",
            "generation_id",
            "source_digest",
            "configuration_digest",
            "engine_instance",
            "engine_artifact",
        )
    }
    waiver.require_scope(**values)
    if field.endswith("digest"):
        values[field] = "0" * 64
    elif field == "engine_artifact":
        values[field] = values[field].model_copy(update={"id": uuid4()})
    else:
        values[field] = uuid4()
    with pytest.raises(BrokerError, match="content_provider_denied"):
        waiver.require_scope(**values)


def incarnation(waiver, engine, network):
    return WorkloadIncarnation(
        id=uuid4(),
        engine_instance=waiver.engine_instance,
        token_digest="d" * 64,
        broker_endpoint="https://localhost:19449/v1",
        engine_artifact=waiver.engine_artifact,
        network_proof=network.reference(),
        qualification=engine.reference(),
        issued_at=NOW,
        expires_at=waiver.expires_at,
    )


def test_engine_and_network_cannot_borrow_different_or_missing_acceptance(waiver):
    engine, network = review("engine", waiver), review("network", waiver)
    inc = incarnation(waiver, engine, network)
    assert security_waiver_for(engine, network, inc) == waiver
    for other in [review("network"), review("network", change(waiver, actor_id=uuid4()))]:
        with pytest.raises(BrokerError):
            security_waiver_for(engine, other, inc)
    with pytest.raises(BrokerError):
        security_waiver_for(engine, network, inc.model_copy(update={"engine_instance": uuid4()}))


def test_scan_only_acceptance_retains_all_network_checks(waiver):
    value = change(waiver, waived_checks=("no_unresolved_security_gate",))
    assert set(review("network", value).checks) == set(CHECKS["network"])
    assert "no_unresolved_security_gate" not in review("engine", value).checks


def test_live_material_carries_exact_scope_and_legacy_shape(waiver):
    material = synthetic_material()
    assert "security_waiver" not in material.model_dump(mode="json")
    waiver = change(
        waiver,
        asset_id=material.asset_id,
        generation_id=material.generation_id,
        source_digest=material.source_digest,
        configuration_digest=material.configuration_digest,
        engine_artifact=material.profile.reference(),
    )
    data = {
        **material.model_dump(),
        "security_waiver": waiver,
        "issued_at": NOW,
        "expires_at": NOW + timedelta(minutes=10),
    }
    accepted = LiveQualificationMaterial.model_validate(data)
    q = LiveQualification(
        id=uuid4(), material=accepted, actor_id=waiver.actor_id, trace_id=uuid4(), created_at=NOW
    )
    assert q.material.security_waiver == waiver
    # A separately authorized publisher retains the producer's original material.
    publisher = change(q, actor_id=uuid4())
    assert publisher.material.security_waiver.actor_id == waiver.actor_id
    for field, value in [
        ("asset_id", uuid4()),
        ("generation_id", uuid4()),
        ("source_digest", "0" * 64),
        ("configuration_digest", "0" * 64),
        ("expires_at", NOW + timedelta(minutes=16)),
    ]:
        with pytest.raises(ValidationError):
            change(accepted, **{field: value})


def test_first_model_review_declares_dimensions_and_proves_bound_without_claiming_measurement():
    from agent_platform_api.content_provider.g_domain import PRE_DISPATCH_MODEL_CHECKS

    strict = review("model")
    prepared = change(
        strict,
        provenance="operator_reviewed_pre_dispatch",
        checks=tuple(sorted(PRE_DISPATCH_MODEL_CHECKS)),
    )
    assert "embedding_dimensions_measured" not in prepared.checks
    assert "token_bound_measured" not in prepared.checks
    assert "token_bound_source_verified" in prepared.checks
    with pytest.raises(ValidationError):
        change(prepared, tokens_per_byte=None)
    with pytest.raises(ValidationError):
        change(prepared, checks=strict.checks)
    with pytest.raises(ValidationError):
        change(prepared, provenance="operator_reviewed_measurement")


def test_first_transform_is_explicit_declaration_until_actual_readback():
    from agent_platform_api.content_provider.g_domain import (
        PRE_DISPATCH_MAPPED_CHECKS,
        PRE_DISPATCH_TRANSFORM_CHECKS,
    )

    prepared = change(
        review("transform"),
        provenance="operator_reviewed_pre_dispatch",
        checks=tuple(sorted(PRE_DISPATCH_TRANSFORM_CHECKS | PRE_DISPATCH_MAPPED_CHECKS)),
    )
    assert prepared.mapped_markdown_prepared
    assert not prepared.mapped_markdown_qualified
    assert "mapped_readback_and_embedding_envelopes_measured" not in prepared.checks
    with pytest.raises(ValidationError):
        change(prepared, provenance="operator_reviewed_measurement")
    with pytest.raises(ValidationError):
        change(
            prepared,
            checks=tuple(c for c in prepared.checks if c != "cl100k_asset_and_byte_bpe_verified"),
        )


@pytest.mark.parametrize("kind", ["engine", "network", "tariff", "binding", "source"])
def test_other_qualification_kinds_cannot_claim_pre_dispatch(kind):
    with pytest.raises(ValidationError):
        change(review(kind), provenance="operator_reviewed_pre_dispatch")


def test_prepared_material_cannot_issue_publication_without_actual_completion(waiver):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from agent_platform_api.content.domain import ContentError
    from agent_platform_api.content.live_publication import LivePublicationService
    from agent_platform_api.content_provider.g_issuer import GQualifiedEvidence

    repository = Mock()
    repository.completion.side_effect = ContentError("live_validation_unavailable")
    live = SimpleNamespace(evidence=GQualifiedEvidence(Mock()))
    # Run the production publication issuer path. A prepared material cannot replace
    # the actual durable completion it reads before creating a publisher qualification.
    service = object.__new__(LivePublicationService)
    service.repository = repository
    service.live = live
    record = SimpleNamespace(id=waiver.generation_id)
    with pytest.raises(ContentError, match="live_validation_unavailable"):
        service._issue_publication(record, Mock(), uuid4())
    repository.completion.assert_called_once_with(waiver.generation_id)
    repository.save_qualification.assert_not_called()


def test_scoped_prepared_qualification_cannot_bypass_missing_actual_validation(waiver):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from agent_platform_api.content.domain import ContentError
    from agent_platform_api.content.live_publication import LivePublicationService

    service = object.__new__(LivePublicationService)
    actor = SimpleNamespace(id=waiver.actor_id)
    record = SimpleNamespace(id=waiver.generation_id, source_revision=1)
    service.commands = SimpleNamespace(_publication_scope=Mock(return_value=record))
    service.live = SimpleNamespace(
        _qualify=Mock(
            return_value=SimpleNamespace(material=SimpleNamespace(security_waiver=waiver))
        )
    )
    service.repository = Mock()
    service.repository.completion.side_effect = ContentError("live_validation_unavailable")
    service.validation = Mock()
    command = SimpleNamespace(
        actor_id=actor.id,
        asset_id=waiver.asset_id,
        qualification_id=uuid4(),
        body=SimpleNamespace(generation_id=record.id, expected_revision=1),
    )
    with pytest.raises(ContentError, match="live_validation_unavailable"):
        service._scope(command, actor, uuid4())
    service.validation.completed_validation.assert_not_called()
