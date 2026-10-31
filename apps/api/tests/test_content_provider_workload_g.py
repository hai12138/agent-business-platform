"""Synthetic-only G semantics. No source-derived fact is presented as actual rc2 qualification."""

import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal
from uuid import uuid4

import pytest
from pydantic import SecretStr, ValidationError
from test_content_provider_broker import (
    MemoryLedger,
    SyntheticAuthority,
    SyntheticSecrets,
    SyntheticTransport,
    material,
    reference,
)

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content_provider.domain import (
    Admission,
    BrokerError,
    InternalWorkloadLease,
    Lease,
    canonical,
    sha,
)
from agent_platform_api.content_provider.g_domain import (
    BudgetDestinationSummary,
    BudgetModelSummary,
    BudgetOffer,
    BudgetSourceSummary,
    EnvelopeOwnership,
    OperatorCeiling,
    OwnerBudgetConfirmation,
    OwnerConsent,
    QualificationReceipt,
    QualifiedBinding,
    SourceManifest,
    SpendBounds,
    WorkloadIncarnation,
    envelope_match_digest,
)
from agent_platform_api.content_provider.g_repository import PostgresWorkloadLedger
from agent_platform_api.content_provider.g_service import GWorkloadBroker, token_digest
from agent_platform_api.content_provider.service import ContentProviderBroker

CHECKS: dict[
    Literal["engine", "network", "model", "transform", "tariff", "binding", "source"],
    tuple[str, ...],
] = {
    "engine": ("exact_artifact", "public_api", "no_unresolved_security_gate"),
    "network": (
        "engine_only_broker",
        "provider_only_platform",
        "no_proxy",
        "no_redirect",
        "no_secret_or_input_logs",
        "incarnation_isolated",
    ),
    "model": (
        "exact_model_credential",
        "embedding_dimensions_measured",
        "finite_response_profile",
        "token_bound_measured",
    ),
    "transform": (
        "exact_source_batches",
        "no_trimming",
        "no_cache_omission",
        "fixed_parser_configuration",
    ),
    "tariff": ("exact_currency", "conservative_rate", "current_provider_tariff"),
    "binding": (
        "public_readback",
        "exact_wire_to_tenant_mapping",
        "workload_token_only",
        "no_setup_provider_dispatch",
    ),
    "source": ("exact_source_hashes", "classification_reviewed", "exact_configuration"),
}


class MemoryWorkloads(MemoryLedger, PostgresWorkloadLedger):
    def __init__(self):
        super().__init__()
        self.facts = {}
        self.links = {}
        self.owners = {}
        self.disabled_ids = set()

    def read(self, kind, identity, *, lock=False):
        value = self.facts[identity]
        assert isinstance(value, kind)
        return value

    def exact(self, kind, ref):
        value = self.read(kind, ref.id)
        if value.reference() != ref or self.disabled(ref.id):
            raise BrokerError("content_provider_denied")
        return value

    def disabled(self, identity):
        return identity in self.disabled_ids

    def authenticate(self, digest, engine):
        rows = [
            v
            for v in self.facts.values()
            if isinstance(v, WorkloadIncarnation)
            and v.token_digest == digest
            and v.engine_instance == engine
        ]
        if (
            len(rows) != 1
            or self.disabled(rows[0].id)
            or not rows[0].issued_at <= self.now() < rows[0].expires_at
        ):
            raise BrokerError("content_provider_denied")
        return rows[0]

    def binding_for_wire(self, incarnation, wire):
        rows = [
            v
            for v in self.facts.values()
            if isinstance(v, QualifiedBinding)
            and v.incarnation.id == incarnation
            and v.wire_model == wire
        ]
        if len(rows) != 1:
            raise BrokerError("content_provider_denied")
        return self.exact(QualifiedBinding, rows[0].reference())

    def link(self, admission):
        return self.links[admission]

    def ownership(self, incarnation, digest):
        return self.owners.get((incarnation, digest))

    def own(self, value, actor):
        old = self.ownership(value.incarnation_id, value.match_digest)
        if old and old != value:
            raise BrokerError("content_provider_conflict")
        self.owners[value.incarnation_id, value.match_digest] = value


@dataclass
class GFixture:
    repository: MemoryWorkloads
    admission: Admission
    incarnation: WorkloadIncarnation
    binding: QualifiedBinding
    consent: OwnerConsent
    manifest: SourceManifest
    lease: Lease
    token: SecretStr
    authority: SyntheticAuthority
    secrets: SyntheticSecrets
    transport: SyntheticTransport
    service: GWorkloadBroker

    def execute(self, body=None):
        return self.service.execute(
            self.token,
            self.incarnation.engine_instance,
            body or canonical({"model": self.binding.wire_model, "input": ["synthetic query"]}),
            uuid4(),
        )


def seed(admission: Admission | None = None) -> GFixture:
    a = admission or material()
    r = MemoryWorkloads()
    now = a.issued_at
    proofs = {}
    for kind, checks in CHECKS.items():
        proofs[kind] = QualificationReceipt(
            id=uuid4(),
            kind=kind,
            subject_digest="1" * 64,
            tokens_per_byte=1 if kind == "model" else None,
            tokens_per_item=0 if kind == "model" else None,
            artifact_digests=("2" * 64,),
            checks=checks,
            reviewer_id=a.context.actor_id,
            review_digest="3" * 64,
            issued_at=now,
            expires_at=a.expires_at,
        )
        r.facts[proofs[kind].id] = proofs[kind]
    token = SecretStr("s" * 43)
    inc = WorkloadIncarnation(
        id=uuid4(),
        engine_instance=a.engine_instance,
        token_digest=token_digest(token),
        broker_endpoint="https://localhost:19991/v1",
        engine_artifact=a.engine_artifact,
        network_proof=proofs["network"].reference(),
        qualification=proofs["engine"].reference(),
        issued_at=now,
        expires_at=a.expires_at,
    )
    binding = QualifiedBinding(
        id=uuid4(),
        incarnation=inc.reference(),
        provider_instance="synthetic-instance",
        dataset_tenant_model_ref="synthetic-tenant-model",
        wire_model="fixed-wire",
        **{
            k: getattr(a, k)
            for k in (
                "model",
                "provider",
                "upstream_model",
                "endpoint",
                "allowed_addresses",
                "dimensions",
                "credential",
                "credential_generation",
                "engine_egress",
                "provider_egress",
            )
        },
        model_qualification=proofs["model"].reference(),
        configuration_readback=proofs["binding"].reference(),
        transform_qualification=proofs["transform"].reference(),
        processing=reference(),
        provider_destination_id=uuid4(),
        engine_destination_id=uuid4(),
        engine_endpoint="https://localhost:19992",
        issued_at=now,
        expires_at=a.expires_at,
    )
    bounds = SpendBounds(
        **a.policy.model_dump(
            include={
                "max_requests",
                "max_input_bytes",
                "max_tokens",
                "max_cost_minor",
                "request_max_tokens",
                "expires_at",
            }
        )
    )
    ceiling = OperatorCeiling(
        id=uuid4(),
        actor_id=a.context.actor_id,
        asset_id=a.context.asset_id,
        generation_id=a.context.generation_id,
        purpose=a.context.purpose,
        binding=binding.reference(),
        classification="Internal",
        bounds=bounds,
        rate_numerator=1,
        rate_denominator=1,
        currency="USD",
        tariff_qualification=proofs["tariff"].reference(),
        reviewed_evidence=proofs["source"].reference(),
        issued_at=now,
    )
    policy = a.policy.model_copy(update={"approval": ceiling.reference()})
    offer = BudgetOffer(
        actor_id=a.context.actor_id,
        asset_id=a.context.asset_id,
        generation_id=a.context.generation_id,
        purpose=a.context.purpose,
        command_key=uuid4(),
        request_digest="4" * 64,
        source_digest=a.context.source_digest,
        configuration_digest=a.context.configuration_digest,
        ceiling=ceiling.reference(),
        binding=binding.reference(),
        model=BudgetModelSummary(
            registry_id=a.model.id,
            revision=a.model.revision,
            name="synthetic embedding",
            provider=a.provider,
            model_id=a.upstream_model,
            credential_generation=a.credential_generation,
            dimensions=a.dimensions,
        ),
        classification="Internal",
        destinations=(
            BudgetDestinationSummary(
                id=binding.engine_destination_id, purpose="engine", endpoint=binding.engine_endpoint
            ),
            BudgetDestinationSummary(
                id=binding.provider_destination_id, purpose="provider", endpoint=binding.endpoint
            ),
        ),
        sources=tuple(
            BudgetSourceSummary(file_id=s.id, name="source.txt", sha256=s.sha256, byte_length=15)
            for s in a.sources
        ),
        query="synthetic query" if a.context.purpose == "query_embedding" else None,
        bounds=bounds,
        currency="USD",
        rate_numerator=1,
        rate_denominator=1,
    )
    consent = OwnerConsent(
        id=uuid4(),
        offer=offer,
        confirmed=OwnerBudgetConfirmation(**bounds.model_dump(), offer_digest=offer.digest()),
        policy=policy,
        trace_id=uuid4(),
        created_at=now,
    )
    manifest = SourceManifest(
        id=uuid4(),
        generation_id=a.context.generation_id,
        source_digest=a.context.source_digest,
        configuration_digest=a.context.configuration_digest,
        purpose=a.context.purpose,
        transform=binding.transform_qualification,
        sources=a.sources,
        envelopes=a.envelopes,
        query_digest=sha(b"synthetic query") if offer.query else None,
    )
    a = Admission.model_validate(
        {
            **a.model_dump(),
            "profile": "content-embedding-broker/2",
            "policy": policy,
            "source_manifest": manifest.reference(),
            "engine_binding": binding.reference(),
            "network_proof": inc.network_proof,
            "model_qualification": binding.model_qualification,
            "engine_model_handle": "gslot-" + a.id.hex,
            "expires_at": min(a.expires_at, now + timedelta(seconds=240)),
        }
    )
    lease = Lease(
        id=uuid4(), admission_id=a.id, token_digest="f" * 64, issued_at=now, expires_at=a.expires_at
    )
    r.facts.update({v.id: v for v in (inc, binding, ceiling, consent, manifest)})
    r.policies[policy.id] = policy
    r.admissions[a.id] = a
    r.leases[lease.id] = lease
    r.links[a.id] = (consent, binding, manifest, lease)
    for e in a.envelopes:
        r.own(
            EnvelopeOwnership(
                incarnation_id=inc.id,
                binding_id=binding.id,
                match_digest=envelope_match_digest(
                    inc.id, binding.wire_model, binding.dimensions, e.digest
                ),
                envelope_digest=e.digest,
                admission_id=a.id,
                consent_id=consent.id,
                lease_id=lease.id,
                trace_id=uuid4(),
            ),
            a.context.actor_id,
        )
    auth, secret, transport = SyntheticAuthority(a), SyntheticSecrets(), SyntheticTransport()
    service = GWorkloadBroker(r, authority=auth, credentials=secret, transport=transport)
    return GFixture(
        r, a, inc, binding, consent, manifest, lease, token, auth, secret, transport, service
    )


def test_fixed_workload_exact_replay_restart_and_no_tenant_alias_leak():
    f = seed()
    first = f.execute()
    assert json.loads(first)["model"] == "fixed-wire"
    assert f.binding.dataset_tenant_model_ref.encode() not in first
    f.service = GWorkloadBroker(
        f.repository, authority=f.authority, credentials=f.secrets, transport=f.transport
    )
    assert f.execute() == first
    assert f.transport.calls == f.secrets.calls == 1
    assert len(f.repository.requests) == len(f.repository.claims) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"model": "other", "input": ["synthetic query"]},
        {"model": "fixed-wire", "input": ["different"]},
        {"model": "fixed-wire", "input": ["synthetic query"], "dimensions": True},
        {"model": "fixed-wire", "input": ["synthetic query"], "actor_id": str(uuid4())},
        {"model": "fixed-wire", "input": [["synthetic query"]]},
    ],
)
def test_no_input_or_identity_expansion(body):
    f = seed()
    with pytest.raises(BrokerError):
        f.execute(canonical(body))
    assert f.transport.calls == f.secrets.calls == len(f.repository.requests) == 0


@pytest.mark.parametrize("mode", ["succeeded", "unknown", "cancelled"])
def test_ownership_never_moves_after_terminal_or_unknown(mode):
    f = seed()
    old = next(iter(f.repository.owners.values()))
    if mode == "unknown":
        f.transport.fail = True
        with pytest.raises(BrokerError, match="unknown"):
            f.execute()
    elif mode == "cancelled":
        f.service.cancel(InternalWorkloadLease(f.lease), f.incarnation.engine_instance, uuid4())
    else:
        f.execute()
    changed = old.model_copy(update={"admission_id": uuid4(), "consent_id": uuid4()})
    with pytest.raises(BrokerError, match="conflict"):
        f.repository.own(changed, uuid4())
    assert f.repository.ownership(old.incarnation_id, old.match_digest) == old
    calls = f.transport.calls
    if mode == "succeeded":
        f.execute()
    else:
        with pytest.raises(BrokerError):
            f.execute()
    assert f.transport.calls == calls


@pytest.mark.parametrize("target", ["incarnation", "binding", "authority"])
def test_current_revocation_blocks_cached_answer_without_new_effect(target):
    f = seed()
    f.execute()
    if target == "authority":
        f.authority.allowed = False
    else:
        f.repository.disabled_ids.add(getattr(f, target).id)
    with pytest.raises(BrokerError):
        f.execute()
    assert f.transport.calls == f.secrets.calls == 1


def test_v1_credentials_cannot_dispatch_v2_and_internal_lease_not_public():
    f = seed()
    old = ContentProviderBroker(
        f.repository, authority=f.authority, credentials=f.secrets, transport=f.transport
    )
    with pytest.raises(BrokerError):
        old.execute(f.token, f.incarnation.engine_instance, b"{}", uuid4())
    with pytest.raises(BrokerError):
        f.service.execute(
            InternalWorkloadLease(f.lease), f.incarnation.engine_instance, b"{}", uuid4()
        )
    with pytest.raises(BrokerError):
        old.issue_lease(
            f.admission.id, Subject(f.admission.context.actor_id, SubjectKind.HUMAN), uuid4()
        )
    assert f.transport.calls == f.secrets.calls == 0


@pytest.mark.parametrize(
    "field",
    ["max_requests", "max_input_bytes", "max_tokens", "max_cost_minor", "request_max_tokens"],
)
def test_owner_confirmation_cannot_expand_operator_offer(field):
    f = seed()
    v = f.consent.model_dump()
    v["confirmed"][field] += 1
    v["policy"][field] += 1
    with pytest.raises(ValidationError):
        OwnerConsent.model_validate(v)


def test_missing_measured_token_bound_is_not_qualification():
    f = seed()
    q = next(
        v
        for v in f.repository.facts.values()
        if isinstance(v, QualificationReceipt) and v.kind == "model"
    )
    with pytest.raises(ValidationError):
        QualificationReceipt.model_validate({**q.model_dump(), "tokens_per_byte": None})
