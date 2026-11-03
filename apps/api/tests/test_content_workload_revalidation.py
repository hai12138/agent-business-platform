"""Retained evidence is not a new execution budget or an identity replacement."""

from datetime import timedelta
from types import SimpleNamespace as NS
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_content_provider_broker import material
from test_content_provider_workload_g import seed

from agent_platform_api.content_provider.domain import BrokerError, canonical
from agent_platform_api.content_provider.g_domain import OperatorCeiling, QualificationReceipt
from agent_platform_api.content_provider.g_issuer import TrustedWorkloadIssuer
from agent_platform_api.content_provider.g_revalidation import (
    KINDS,
    RevalidatedProof,
    WorkloadRevalidation,
)


def retained():
    f = seed(material("document_embedding"))
    f.execute()
    r = f.repository
    original = {key: canonical(value.model_dump(mode="json")) for key, value in r.facts.items()}
    r.clock = f.incarnation.expires_at + timedelta(seconds=1)
    r.parent = Mock(return_value=f.lease.expires_at)
    proofs = []
    for kind in KINDS:
        old = next(
            v for v in r.facts.values() if isinstance(v, QualificationReceipt) and v.kind == kind
        )
        new = QualificationReceipt.model_validate(
            {
                **old.model_dump(),
                "id": uuid4(),
                "issued_at": r.clock,
                "expires_at": r.clock + timedelta(hours=1),
            }
        )
        r.facts[new.id] = new
        proofs.append(
            RevalidatedProof(kind=kind, original=old.reference(), current=new.reference())
        )
    window = WorkloadRevalidation(
        id=uuid4(),
        actor_id=f.admission.context.actor_id,
        asset_id=f.admission.context.asset_id,
        generation_id=f.admission.context.generation_id,
        source_digest=f.admission.context.source_digest,
        configuration_digest=f.admission.context.configuration_digest,
        incarnation=f.incarnation.reference(),
        binding=f.binding.reference(),
        document_admission=f.admission.reference(),
        completions=tuple(c.reference() for c in r.results.values()),
        proofs=tuple(proofs),
        max_total_requests=2,
        max_total_cost_minor=100,
        currency=f.admission.policy.currency,
        artifact_digests=("a" * 64,),
        review_digest="b" * 64,
        issued_at=r.clock,
        expires_at=r.clock + timedelta(minutes=30),
    )
    r.facts[window.id] = window
    return f, window, original


def test_retained_window_validates_full_history_without_changing_it_or_sending():
    f, w, original = retained()
    f.repository.validate_revalidation(w)
    assert {
        key: canonical(f.repository.facts[key].model_dump(mode="json")) for key in original
    } == original
    assert f.transport.calls == f.secrets.calls == 1
    f.repository.parent.assert_called_once_with(
        f.admission.context, f.consent, admitting=False, document_evidence=True
    )
    with pytest.raises(BrokerError):
        f.execute()
    assert f.transport.calls == 1


@pytest.mark.parametrize(
    "change",
    [
        "actor",
        "source",
        "configuration",
        "binding",
        "incarnation",
        "admission",
        "completion",
        "revoked",
        "old_proof_revoked",
        "new_proof_revoked",
        "unknown",
        "parent",
        "expired",
        "future",
    ],
)
def test_retained_window_rejects_substitution_or_incomplete_history(change):
    f, w, _ = retained()
    r = f.repository
    field = {
        "actor": "actor_id",
        "source": "source_digest",
        "configuration": "configuration_digest",
    }.get(change)
    if field:
        w = w.model_copy(update={field: uuid4() if change == "actor" else "f" * 64})
    elif change in ("binding", "incarnation", "admission", "completion"):
        name = {"admission": "document_admission", "completion": "completions"}.get(change, change)
        ref = w.completions[0] if name == "completions" else getattr(w, name)
        ref = ref.model_copy(update={"sha256": "f" * 64})
        w = w.model_copy(update={name: (ref,) if name == "completions" else ref})
    elif change == "revoked":
        r.disabled_ids.add(w.id)
    elif change == "old_proof_revoked":
        r.disabled_ids.add(w.proofs[0].original.id)
    elif change == "new_proof_revoked":
        r.disabled_ids.add(w.proofs[0].current.id)
    elif change == "unknown":
        r.results.clear()
    elif change == "parent":
        r.parent.side_effect = BrokerError("content_provider_denied")
    elif change == "expired":
        r.clock = w.expires_at
    elif change == "future":
        r.clock = w.issued_at - timedelta(seconds=1)
    with pytest.raises(BrokerError):
        r.validate_revalidation(w)
    assert f.transport.calls == 1


@pytest.mark.parametrize(
    "change",
    ["subject_digest", "tokens_per_byte", "checks", "provenance", "reviewer_id", "expired"],
)
def test_new_evidence_cannot_change_original_semantics(change):
    f, w, _ = retained()
    pair = w.proofs[2]
    old = f.repository.facts[pair.current.id]
    update = {
        "subject_digest": "f" * 64,
        "tokens_per_byte": 2,
        "checks": (),
        "provenance": "operator_reviewed_pre_dispatch",
        "reviewer_id": uuid4(),
        "expired": w.issued_at - timedelta(seconds=1),
    }
    new = old.model_copy(update={"expires_at" if change == "expired" else change: update[change]})
    f.repository.facts[new.id] = new
    w = w.model_copy(
        update={
            "proofs": tuple(
                p.model_copy(update={"current": new.reference()}) if p == pair else p
                for p in w.proofs
            )
        }
    )
    with pytest.raises(BrokerError):
        f.repository.validate_revalidation(w)


def test_window_shape_and_document_ceiling_reject_renewable_execution():
    f, w, _ = retained()
    for change in (
        {"expires_at": w.issued_at + timedelta(hours=25)},
        {"proofs": w.proofs[::-1]},
        {"completions": w.completions * 2},
    ):
        with pytest.raises(ValidationError):
            WorkloadRevalidation.model_validate({**w.model_dump(), **change})
    ceiling = next(v for v in f.repository.facts.values() if isinstance(v, OperatorCeiling))
    with pytest.raises(ValidationError):
        OperatorCeiling.model_validate({**ceiling.model_dump(), "revalidation": w.reference()})
    with pytest.raises(ValidationError):
        type(f.admission).model_validate(
            {**f.admission.model_dump(), "revalidation": w.reference()}
        )


def test_legacy_canonical_facts_omit_optional_revalidation():
    f, _, _ = retained()
    assert "revalidation" not in f.admission.model_dump()
    ceiling = next(v for v in f.repository.facts.values() if isinstance(v, OperatorCeiling))
    assert "revalidation" not in ceiling.model_dump()


@pytest.mark.parametrize("allocated", ["original", "query", "unknown"])
def test_total_budget_includes_every_prior_admission_and_actual_document_spend(
    monkeypatch, allocated
):
    from contextlib import nullcontext

    import agent_platform_api.content_provider.g_repository as module

    f, w, _ = retained()
    r = f.repository
    rows = [(f.admission.id,)] + ([] if allocated == "original" else [(uuid4(),)])
    connection = NS(execute=Mock(return_value=NS(fetchall=lambda: rows)))
    monkeypatch.setattr(module, "platform_connection", lambda _: nullcontext(connection))
    r.dsn = "synthetic"
    context = f.admission.context.model_copy(update={"purpose": "query_embedding"})
    if allocated == "original":
        r.require_revalidation_query_budget(w, context, 1)
        with pytest.raises(BrokerError, match="budget_exhausted"):
            r.require_revalidation_query_budget(w, context, w.max_total_cost_minor)
    else:
        with pytest.raises(BrokerError, match="budget_exhausted"):
            r.require_revalidation_query_budget(w, context, 1)
    assert f.transport.calls == 1


def test_new_current_review_is_exact_not_latest_and_deadline_is_fixed():
    f, w, _ = retained()
    issuer = object.__new__(TrustedWorkloadIssuer)
    issuer.repository = f.repository
    old = f.repository.facts[w.proofs[0].original.id]
    assert (
        issuer._review(old.reference(), old.kind, old.subject_digest, w).reference()
        == w.proofs[0].current
    )
    with pytest.raises(BrokerError):
        issuer._review(old.reference(), old.kind, old.subject_digest)
    ceiling = next(v for v in f.repository.facts.values() if isinstance(v, OperatorCeiling))
    assert issuer._review_deadline(f.binding, f.incarnation, ceiling, w) == w.expires_at


def test_retained_window_must_leave_room_for_only_one_query():
    f, w, _ = retained()
    spent = sum(c.usage.cost_minor for c in f.repository.results.values())
    with pytest.raises(BrokerError, match="budget_exhausted"):
        f.repository.validate_revalidation(w.model_copy(update={"max_total_cost_minor": spent}))
    ceiling = next(v for v in f.repository.facts.values() if isinstance(v, OperatorCeiling))
    with pytest.raises(ValidationError):
        OperatorCeiling.model_validate(
            {
                **ceiling.model_dump(),
                "purpose": "query_embedding",
                "revalidation": w.reference(),
                "bounds": {**ceiling.bounds.model_dump(), "max_requests": 2},
            }
        )
