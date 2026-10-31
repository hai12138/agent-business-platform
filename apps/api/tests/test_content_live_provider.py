"""Actual F broker ledger bridge; every authority/transport in these tests is synthetic."""

from uuid import uuid4

import pytest
from test_content_live_rc2 import synthetic_material
from test_content_provider_broker import build, material

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.configuration import (
    ConfiguredGeneration,
    LocalKnowledgeConfiguration,
)
from agent_platform_api.content.domain import ContentError, SourceRecord
from agent_platform_api.content.live_domain import LiveQualification, LiveQualificationMaterial
from agent_platform_api.content.live_provider import BrokerExecutionGuard, UnavailableLiveProvider
from agent_platform_api.content_provider.domain import BrokerError, sha


def scenario():
    seed, value = synthetic_material(), material("document_embedding")
    value = value.model_copy(update={"engine_artifact": seed.profile.reference()})
    f = build(value)
    c = value.context
    config = LocalKnowledgeConfiguration(
        id=uuid4(),
        revision=1,
        environment="TEST",
        engine=seed.profile.reference(),
        processing=seed.processing,
        embedding=value.model,
        egress=value.engine_egress,
    )
    generation = ConfiguredGeneration(
        id=c.generation_id,
        asset_id=c.asset_id,
        source_revision=c.source_revision,
        sources=tuple(
            SourceRecord(
                id=uuid4(), file_id=s.id, sha256=s.sha256, label="synthetic source", position=i
            )
            for i, s in enumerate(value.sources)
        ),
        source_digest=c.source_digest,
        configuration=config,
        configuration_digest=c.configuration_digest,
        actor_id=c.actor_id,
        trace_id=uuid4(),
        idempotency_key=uuid4(),
        request_digest="a" * 64,
        event_id=uuid4(),
        created_at=value.issued_at,
    )
    proof = LiveQualificationMaterial.model_validate(
        {
            **seed.model_dump(),
            "generation_id": c.generation_id,
            "asset_id": c.asset_id,
            "source_revision": c.source_revision,
            "source_digest": c.source_digest,
            "configuration_digest": c.configuration_digest,
            "egress": value.engine_egress,
            "embedding": {
                **seed.embedding.model_dump(),
                "model": value.model,
                "provider": value.provider,
                "model_id": value.upstream_model,
                "endpoint_digest": sha(value.endpoint.encode()),
                "credential": value.credential,
                "credential_generation": value.credential_generation,
                "qualification": value.model_qualification,
                "budget": value.policy.reference(),
                "egress": value.provider_egress,
                "dimensions": value.dimensions,
            },
        }
    )
    qualification = LiveQualification(
        id=uuid4(),
        material=proof,
        actor_id=f.actor.id,
        trace_id=uuid4(),
        created_at=value.issued_at,
    )
    return f, generation, qualification


def test_guard_returns_exact_command_handle_without_reserving_or_sending():
    f, g, q = scenario()
    handle = BrokerExecutionGuard(f.service).require(f.admission.context, g, q, f.actor, uuid4())
    assert handle == f.admission.engine_model_handle
    assert handle != q.material.embedding.engine_model
    assert f.credentials.calls == f.transport.calls == 0
    assert not f.repository.reservations(f.admission.id)


def test_admission_is_not_actual_embedding_completion_and_unknown_never_qualifies():
    f, g, q = scenario()
    guard = BrokerExecutionGuard(f.service)
    with pytest.raises(BrokerError, match="content_provider_unknown"):
        guard.require(f.admission.context, g, q, f.actor, uuid4(), completed=True)
    f.transport.fail = True
    with pytest.raises(BrokerError, match="content_provider_unknown"):
        f.execute()
    with pytest.raises(BrokerError, match="content_provider_unknown"):
        guard.require(f.admission.context, g, q, f.actor, uuid4(), completed=True)
    assert f.transport.calls == 1


def test_completed_reads_actual_accounting_and_rechecks_current_authority():
    f, g, q = scenario()
    f.execute()
    guard = BrokerExecutionGuard(f.service)
    assert guard.require(f.admission.context, g, q, f.actor, uuid4(), completed=True)
    f.authority.allowed = False
    with pytest.raises(BrokerError, match="content_provider_denied"):
        guard.require(f.admission.context, g, q, f.actor, uuid4(), completed=True)
    assert f.transport.calls == f.credentials.calls == 1


@pytest.mark.parametrize(
    "field",
    [
        "model",
        "provider",
        "model_id",
        "endpoint_digest",
        "credential",
        "credential_generation",
        "qualification",
        "budget",
        "egress",
        "dimensions",
    ],
)
def test_every_model_receipt_must_match_exactly(field):
    f, g, q = scenario()
    payload = q.model_dump()
    old = payload["material"]["embedding"][field]
    if isinstance(old, dict):
        payload["material"]["embedding"][field] = {**old, "id": uuid4()}
    elif field == "credential_generation":
        payload["material"]["embedding"][field] = uuid4()
    elif field == "dimensions":
        payload["material"]["embedding"][field] += 1
    elif field == "endpoint_digest":
        payload["material"]["embedding"][field] = "f" * 64
    else:
        payload["material"]["embedding"][field] += "-different"
    changed = LiveQualification.model_validate(payload)
    with pytest.raises(ContentError, match="content_provider_evidence_mismatch"):
        BrokerExecutionGuard(f.service).require(f.admission.context, g, changed, f.actor, uuid4())
    assert f.credentials.calls == f.transport.calls == 0


@pytest.mark.parametrize("change", ["actor", "service", "generation", "source", "engine", "egress"])
def test_foreign_context_sources_and_engine_are_not_borrowed(change):
    f, g, q = scenario()
    actor = f.actor
    if change == "actor":
        actor = Subject(uuid4(), SubjectKind.HUMAN)
    elif change == "service":
        actor = Subject(actor.id, SubjectKind.SERVICE)
    elif change == "generation":
        g = g.model_copy(update={"id": uuid4()})
    elif change == "source":
        g = g.model_copy(
            update={"sources": (g.sources[0].model_copy(update={"sha256": "f" * 64}),)}
        )
    elif change == "engine":
        q = q.model_copy(
            update={
                "material": q.material.model_copy(
                    update={
                        "profile": q.material.profile.model_copy(
                            update={"image_digest": "sha256:" + "f" * 64}
                        )
                    }
                )
            }
        )
    else:
        q = q.model_copy(
            update={
                "material": q.material.model_copy(
                    update={"egress": q.material.egress.model_copy(update={"id": uuid4()})}
                )
            }
        )
    with pytest.raises((ContentError, BrokerError)):
        BrokerExecutionGuard(f.service).require(f.admission.context, g, q, actor, uuid4())
    assert f.credentials.calls == f.transport.calls == 0


def test_default_guard_cannot_use_even_a_synthetic_valid_reference():
    f, g, q = scenario()
    with pytest.raises(ContentError, match="content_provider_execution_unavailable"):
        UnavailableLiveProvider().require(f.admission.context, g, q, f.actor, uuid4())


def test_selected_rc2_query_protocol_cannot_borrow_the_document_model_handle():
    from agent_platform_api.content.live_provider import query_context

    f, g, q = scenario()
    guard = BrokerExecutionGuard(f.service)
    assert guard.query_supported is False
    with pytest.raises(ContentError, match="rc2_query_workload_isolation_unavailable"):
        guard.require(query_context(g, uuid4(), f.actor), g, q, f.actor, uuid4())
    assert f.credentials.calls == f.transport.calls == 0
