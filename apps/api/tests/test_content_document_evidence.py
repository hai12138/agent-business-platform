"""Dedicated metadata evidence must not reopen a provider send or cached response."""

from datetime import timedelta
from types import SimpleNamespace as NS
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_content_live_provider import scenario
from test_content_provider_broker import material
from test_content_provider_workload_g import seed

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.live_service import LiveRc2Service
from agent_platform_api.content_provider.domain import BrokerError, Completion
from agent_platform_api.content_provider.g_evidence import successful_document_evidence
from agent_platform_api.content_provider.g_issuer import (
    GQualifiedEvidence,
    TrustedWorkloadIssuer,
)
from agent_platform_api.content_provider.g_repository import PostgresWorkloadLedger


def completed_document():
    f = seed(material("document_embedding"))
    f.execute()
    f.repository.clock = f.admission.expires_at + timedelta(seconds=1)
    return f, Subject(f.admission.context.actor_id, SubjectKind.HUMAN)


def test_expired_document_exposes_only_exact_references_and_no_cached_response_or_send():
    f, actor = completed_document()
    values = f.service.completion_evidence(f.admission.context, subject=actor, trace_id=uuid4())
    assert values == tuple(c.reference() for c in f.repository.results.values())
    assert all(set(v.model_dump()) == {"id", "revision", "sha256"} for v in values)
    assert f.authority.calls[-1] == "document_evidence"
    for call in (
        lambda: f.service.current(f.admission.context, subject=actor, trace_id=uuid4()),
        lambda: f.service.completed(f.admission.context, subject=actor, trace_id=uuid4()),
        f.execute,
    ):
        with pytest.raises(BrokerError):
            call()
    assert f.transport.calls == f.secrets.calls == len(f.repository.claims) == 1


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "unknown",
        "cancelled",
        "extra",
        "claim",
        "lease",
        "usage",
        "actor",
        "revoked",
        "authority",
    ],
)
def test_historical_evidence_rejects_missing_mismatched_or_revoked_facts(change):
    f, actor = completed_document()
    identity = next(iter(f.repository.results))
    result = f.repository.results[identity]
    if change == "missing":
        f.repository.results.clear()
    elif change in ("unknown", "cancelled"):
        f.repository.results[identity] = Completion(
            reservation_id=identity, disposition=change, trace_id=uuid4()
        )
    elif change == "extra":
        r = f.repository.requests[identity].model_copy(update={"id": uuid4()})
        f.repository.requests[r.id] = r
    elif change == "claim":
        f.repository.claims.clear()
    elif change == "lease":
        f.repository.requests[identity] = f.repository.requests[identity].model_copy(
            update={"lease_id": uuid4()}
        )
    elif change == "usage":
        f.repository.results[identity] = result.model_copy(
            update={"usage": result.usage.model_copy(update={"cost_minor": 10**9})}
        )
    elif change == "actor":
        actor = Subject(uuid4(), SubjectKind.HUMAN)
    elif change == "revoked":
        f.repository.revoked_leases.add(f.lease.id)
    else:
        f.authority.allowed = False
    with pytest.raises(BrokerError):
        f.service.completion_evidence(f.admission.context, subject=actor, trace_id=uuid4())
    assert f.transport.calls == f.secrets.calls == 1


def test_expired_query_cannot_use_document_evidence():
    f = seed()
    f.execute()
    f.repository.clock = f.admission.expires_at + timedelta(seconds=1)
    actor = Subject(f.admission.context.actor_id, SubjectKind.HUMAN)
    with pytest.raises(BrokerError):
        f.service.completion_evidence(f.admission.context, subject=actor, trace_id=uuid4())
    with pytest.raises(BrokerError):
        f.execute()
    assert f.transport.calls == 1


def test_evidence_requires_all_envelopes_not_first_success():
    f, actor = completed_document()
    extra = f.admission.envelopes[0].model_copy(update={"digest": "a" * 64})
    changed = f.admission.model_copy(update={"envelopes": (*f.admission.envelopes, extra)})
    with pytest.raises(BrokerError, match="unknown"):
        successful_document_evidence(f.repository, changed, f.lease.id)


def test_current_reader_keeps_ceiling_expiry_but_evidence_reaches_current_authority():
    f, actor = completed_document()
    from agent_platform_api.content_provider.g_domain import OperatorCeiling

    ceiling = next(v for v in f.repository.facts.values() if isinstance(v, OperatorCeiling))
    f.repository.clock = ceiling.bounds.expires_at + timedelta(seconds=1)
    issuer = object.__new__(TrustedWorkloadIssuer)
    issuer.repository = f.repository
    issuer.configurations = NS(read=Mock(side_effect=RuntimeError("current_authority_checked")))
    generation = NS(asset_id=ceiling.asset_id, id=ceiling.generation_id)
    with pytest.raises(BrokerError, match="expired"):
        issuer._current(generation, ceiling, actor, uuid4())
    issuer.configurations.read.assert_not_called()
    with pytest.raises(RuntimeError, match="current_authority_checked"):
        issuer._current(generation, ceiling, actor, uuid4(), document_evidence=True)
    issuer.configurations.read.assert_called_once()


def test_new_qualification_has_new_identity_preserves_original_and_uses_existing_save():
    f, generation, original = scenario()
    current = original.material.model_copy(
        update={"expires_at": original.material.expires_at + timedelta(hours=1)}
    )
    live = object.__new__(LiveRc2Service)
    saved = []
    live.repository = NS(
        qualification_for_document_evidence=lambda identity: original,
        clock=lambda: original.created_at + timedelta(minutes=16),
        save_qualification=lambda value: saved.append(value) or value,
        existing_document_evidence_qualification=lambda *args: None,
    )
    live.evidence = NS(read_document_evidence=lambda *args: current)
    live._authorize = lambda *args: generation
    new = live.issue_document_evidence_qualification(generation, original, f.actor, uuid4())
    assert new.id != original.id and new.material == current and saved == [new]
    assert new.material.issuer == original.material.issuer
    assert new.material.embedding.budget == original.material.embedding.budget
    assert original.material.expires_at < new.material.expires_at
    assert f.transport.calls == f.credentials.calls == 0


@pytest.mark.parametrize("change", ["origin", "actor", "source", "expired_proof"])
def test_new_verification_qualification_rejects_bad_origin_and_invalid_material(change):
    f, generation, original = scenario()
    current = original.material.model_copy(
        update={"expires_at": original.material.expires_at + timedelta(hours=1)}
    )
    live = object.__new__(LiveRc2Service)
    saved = Mock()
    retained = original.model_copy(update={"id": uuid4()}) if change == "origin" else original
    actor = Subject(uuid4(), SubjectKind.HUMAN) if change == "actor" else f.actor
    if change == "source":
        current = current.model_copy(update={"source_digest": "f" * 64})
    if change == "expired_proof":
        current = current.model_copy(update={"expires_at": original.material.expires_at})
    live.repository = NS(
        qualification_for_document_evidence=lambda identity: retained,
        clock=lambda: original.material.expires_at + timedelta(seconds=1),
        save_qualification=saved,
        existing_document_evidence_qualification=lambda *args: None,
    )
    live.evidence = NS(read_document_evidence=lambda *args: current)
    live._authorize = lambda *args: generation
    with pytest.raises(ContentError):
        live.issue_document_evidence_qualification(generation, original, actor, uuid4())
    saved.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        None,
        "origin_revoked",
        "origin_missing",
        "origin_id",
        "issuer",
        "source",
        "cancelled",
        "attempt",
        "state",
    ],
)
def test_original_dispatch_proof_stays_bound_and_revocable_after_new_qualification(
    monkeypatch, change
):
    from contextlib import nullcontext

    import agent_platform_api.content_provider.g_repository as module
    from agent_platform_api.content.domain import digest
    from agent_platform_api.content.processing import ProcessingState

    base, generation, original = scenario()
    f = seed(base.admission)
    context = f.admission.context
    original = original.model_copy(
        update={"material": original.material.model_copy(update={"issuer": f.consent.reference()})}
    )
    original_state = ProcessingState(
        intent_id=context.target_id,
        generation_id=context.generation_id,
        asset_id=context.asset_id,
        source_revision=context.source_revision,
        state_revision=context.state_revision,
        state="dispatching",
        attempt=1,
        attempt_id=context.attempt_id,
        fence=context.fence,
        lease_until=f.admission.expires_at,
    )
    latest = original_state.model_copy(
        update={"state": "complete", "state_revision": original_state.state_revision + 2}
    )
    origin = original
    if change == "origin_id":
        origin = origin.model_copy(update={"id": uuid4()})
    if change == "issuer":
        origin = origin.model_copy(
            update={
                "material": origin.material.model_copy(
                    update={"issuer": origin.material.issuer.model_copy(update={"id": uuid4()})}
                )
            }
        )
    if change == "source":
        origin = origin.model_copy(
            update={"material": origin.material.model_copy(update={"source_digest": "f" * 64})}
        )
    if change == "cancelled":
        latest = latest.model_copy(update={"cancel_requested": True})
    if change == "attempt":
        latest = latest.model_copy(update={"attempt_id": uuid4()})
    if change == "state":
        latest = latest.model_copy(update={"state": "dispatching"})
    row = (
        origin.model_dump(mode="json"),
        digest(origin.model_dump(mode="json")),
        change == "origin_revoked",
    )

    class Connection:
        def execute(self, sql, params):
            assert sql.startswith("SELECT ")
            if "live_publication_command" in sql:
                return NS(fetchall=lambda: [(uuid4(), original.id)])
            if "live_processing_admission" in sql:
                return NS(fetchone=lambda: None if change == "origin_missing" else row)
            if "ORDER BY state_revision" in sql:
                return NS(fetchone=lambda: (latest.model_dump(mode="json"),))
            return NS(fetchone=lambda: (original_state.model_dump(mode="json"),))

    monkeypatch.setattr(module, "platform_connection", lambda *args: nullcontext(Connection()))
    r = object.__new__(PostgresWorkloadLedger)
    r.dsn = "synthetic-only"
    r.now = lambda: f.admission.expires_at + timedelta(minutes=16)
    if change:
        with pytest.raises(BrokerError):
            r.parent(context, f.consent, admitting=False, document_evidence=True)
    else:
        assert (
            r.parent(context, f.consent, admitting=False, document_evidence=True)
            == original_state.lease_until
        )
        with pytest.raises(BrokerError, match="expired"):
            r.parent(context, f.consent, admitting=False)
        with pytest.raises(BrokerError):
            r.parent(context, f.consent, admitting=True, document_evidence=True)


def test_independent_publisher_reads_own_files_but_retains_producer_evidence_authority():
    from contextlib import nullcontext

    base, generation, original = scenario()
    f = seed(base.admission)
    original = original.model_copy(
        update={"material": original.material.model_copy(update={"issuer": f.consent.reference()})}
    )
    renewed = original.material.model_copy(
        update={"expires_at": original.material.expires_at + timedelta(hours=1)}
    )
    publisher = Subject(uuid4(), SubjectKind.HUMAN)
    issuer = NS(
        repository=NS(transaction=nullcontext, exact=lambda *args: f.consent),
        configurations=NS(read=Mock()),
        content=NS(download=Mock()),
        material=Mock(return_value=renewed),
    )
    evidence = object.__new__(GQualifiedEvidence)
    evidence.issuer = issuer
    assert (
        evidence.read_document_evidence(generation, publisher, uuid4(), original.material)
        == renewed
    )
    assert issuer.configurations.read.call_args.args[2] == publisher
    assert all(call.args[1] == publisher for call in issuer.content.download.call_args_list)
    assert issuer.material.call_args.args[2].id == original.actor_id
    assert issuer.material.call_args.kwargs == {"document_evidence": True}
    issuer.material.reset_mock()
    assert evidence.read_qualified(generation, publisher, uuid4(), renewed) == renewed
    assert issuer.material.call_args.args[2].id == original.actor_id
    assert issuer.material.call_args.kwargs == {"document_evidence": True}


def test_repeated_readback_reuses_exact_current_qualification_without_new_save():
    base, generation, original = scenario()
    renewed = original.model_copy(
        update={
            "id": uuid4(),
            "material": original.material.model_copy(
                update={"expires_at": original.material.expires_at + timedelta(hours=1)}
            ),
        }
    )
    live = object.__new__(LiveRc2Service)
    save = Mock()
    live.repository = NS(
        qualification_for_document_evidence=lambda *args: original,
        clock=lambda: original.material.expires_at + timedelta(seconds=1),
        existing_document_evidence_qualification=lambda *args: renewed,
        save_qualification=save,
    )
    live.evidence = NS(read_document_evidence=lambda *args: renewed.material)
    live._authorize = lambda *args: generation
    assert (
        live.issue_document_evidence_qualification(generation, original, base.actor, uuid4())
        is renewed
    )
    save.assert_not_called()
