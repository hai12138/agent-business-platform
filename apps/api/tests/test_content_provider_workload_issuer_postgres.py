"""Actual isolated platform readers/permissions/credential metadata + synthetic measured receipts.
No candidate engine, provider network, retained TEST or real key is used.
"""

import base64
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4

import psycopg
import pytest
from pydantic import SecretStr
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_admission_postgres import admission as admission
from test_content_configuration_postgres import configured as configured
from test_content_http import scenario as scenario
from test_content_live_rc2_postgres import LiveFixture
from test_content_live_rc2_postgres import live as live
from test_content_provider_broker import SyntheticTransport, material
from test_content_provider_workload_g import seed
from test_content_provider_workload_g_postgres import PROPOSAL

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.configuration import (
    CaptureConfiguredGeneration,
    ConfiguredGeneration,
    ExactConfigurationReference,
    LocalKnowledgeConfiguration,
)
from agent_platform_api.content.configuration_service import ConfiguredGenerationService
from agent_platform_api.content.domain import (
    ContentError,
    DisableFile,
    Source,
    UpdateAsset,
    Upload,
    digest,
)
from agent_platform_api.content.live_contracts import LiveCommandRecord, RetrieveLive
from agent_platform_api.content.live_provider import query_context
from agent_platform_api.content_provider.authority import PlatformSecretResolver
from agent_platform_api.content_provider.domain import (
    Admission,
    BrokerError,
    Purpose,
    SourceFile,
    canonical,
    sha,
)
from agent_platform_api.content_provider.g_domain import (
    MAPPED_TRANSFORM_CHECKS,
    OperatorCeiling,
    OwnerBudgetConfirmation,
    OwnerConsent,
    QualificationReceipt,
    QualifiedBinding,
    WorkloadIncarnation,
)
from agent_platform_api.content_provider.g_issuer import (
    GQualifiedEvidence,
    TrustedWorkloadIssuer,
    credential_reference,
    model_subject,
    transform_subject,
)
from agent_platform_api.content_provider.g_repository import PostgresWorkloadLedger
from agent_platform_api.content_provider.g_service import GWorkloadBroker
from agent_platform_api.events.context import event_context
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.domain import ProvisionCredential
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_credentials.store import MemoryCredentialStore
from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.content_live_command_repository import (
    PostgresLiveCommandRepository,
)
from agent_platform_api.persistence.model_credential_migrations import (
    ModelCredentialMigrationRunner,
)

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@dataclass
class Actual:
    live: LiveFixture
    issuer: TrustedWorkloadIssuer
    service: GWorkloadBroker
    transport: SyntheticTransport
    consent: OwnerConsent
    admission: Admission
    token: SecretStr
    binding: QualifiedBinding

    def execute(self):
        return self.service.execute(
            self.token,
            self.admission.engine_instance,
            canonical({"model": self.binding.wire_model, "input": ["synthetic query"]}),
            uuid4(),
        )


@dataclass
class Prepared:
    live: LiveFixture
    issuer: TrustedWorkloadIssuer
    token: SecretStr
    binding: QualifiedBinding
    generation: ConfiguredGeneration
    ceiling: OperatorCeiling

    def add_ceiling(self, purpose: Purpose) -> OperatorCeiling:
        value = self.ceiling.model_copy(update={"id": uuid4(), "purpose": purpose})
        with (
            event_context(actor_id=self.live.actor.id, actor_kind="human", trace_id=uuid4()),
            self.issuer.repository.transaction(),
        ):
            self.issuer.repository.retain(value, self.live.actor.id, uuid4())
        return value


@pytest.fixture
def prepared(live: LiveFixture, request: pytest.FixtureRequest) -> Iterator[Prepared]:
    base = live.base.base
    options = request.param if isinstance(getattr(request, "param", None), dict) else {}
    source = options.get("source", b"synthetic query")
    media_type = options.get("media_type", "text/plain")
    assert isinstance(source, bytes) and media_type in ("text/plain", "text/markdown")
    dsn = base.scenario.dsn
    migration = ModelCredentialMigrationRunner(dsn)
    migration.up()
    with psycopg.connect(dsn) as c:
        c.execute((PROPOSAL / "content_provider_broker_f.up.sql").read_text())
        c.execute((PROPOSAL / "content_provider_workload_g.up.sql").read_text())
    try:
        extra = tuple(
            PermissionPolicy(
                uuid4(),
                base.scenario.role,
                PermissionDomain.PLATFORM,
                action,
                kind,
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for kind, actions in [
                ("model_registry", ("read", "update")),
                ("model_credential", ("read", "provision", "use", "revoke")),
                ("knowledge_asset", ("retrieve",)),
            ]
            for action in actions
        )
        base.scenario.rules = (*base.scenario.rules, *extra)
        base.scenario.grant(base.scenario.rules)
        meta = ModelConfiguration(
            name="Synthetic G Embedding",
            provider="synthetic",
            model_id="fixture-embedding",
            endpoint="https://provider.example.test/v1/embeddings",
            type="Embedding",
            location="cloud",
            environment="TEST",
            embedding_dimensions=2,
        )
        record = live.base.models.save(
            "registry", meta, live.actor.id, uuid4(), "synthetic metadata"
        )
        credentials = ModelCredentialService(
            PostgresCredentialRepository(dsn),
            PlatformCredentialAuthority(base.scenario.secured.access),
            MemoryCredentialStore(),
        )
        state = credentials.provision(
            record.id,
            ProvisionCredential(
                expected_revision=record.revision,
                secret=SecretStr("synthetic-provider-key"),
                reason="synthetic fixture",
                idempotency_key=uuid4(),
            ),
            live.actor,
            uuid4(),
        )
        assert state.generation is not None
        key = credentials.use_binding(
            record.id, state.registry_revision, state.generation, live.actor, uuid4()
        )
        models = ModelGovernanceService(live.base.models, base.scenario.secured.access)
        record = models.get("registry", record.id, live.actor, uuid4())
        modelref = ExactConfigurationReference(
            id=record.id,
            revision=record.revision,
            sha256=sha(record.configuration.model_dump_json().encode()),
        )
        destinations = (uuid4(), uuid4())
        engine = live.base.egress.save(
            live.base.policy.model_copy(
                update={
                    "revision": 2,
                    "destinations": destinations,
                    "classifications": ("Internal",),
                }
            ),
            expected=1,
            actor_id=live.actor.id,
            trace_id=uuid4(),
        )
        provider = live.base.egress.save(
            engine.model_copy(update={"id": uuid4(), "revision": 1}),
            expected=None,
            actor_id=live.actor.id,
            trace_id=uuid4(),
        )
        engref = ExactConfigurationReference(
            id=engine.id, revision=engine.revision, sha256=digest(engine.model_dump(mode="json"))
        )
        provref = ExactConfigurationReference(
            id=provider.id,
            revision=provider.revision,
            sha256=digest(provider.model_dump(mode="json")),
        )
        config = LocalKnowledgeConfiguration.model_validate(
            {
                **live.generation.configuration.model_dump(),
                "id": uuid4(),
                "embedding": modelref,
                "egress": engref,
            }
        )
        configurations = ConfiguredGenerationService(
            base.content, base.service.repository, (config,)
        )
        uploaded = base.content.upload(
            Upload(
                name="fixture.md" if media_type == "text/markdown" else "fixture.txt",
                media_type=media_type,
                environment="TEST",
                content_base64=base64.b64encode(source).decode(),
                idempotency_key=uuid4(),
            ),
            live.actor,
            uuid4(),
        )
        revised = base.content.update(
            live.asset,
            UpdateAsset(
                expected_revision=1,
                name="Synthetic G sources",
                sources=(Source(file_id=uploaded.resource_id, label="Exact plain source"),),
                reason="new isolated source",
                idempotency_key=uuid4(),
            ),
            live.actor,
            uuid4(),
        )
        assert revised.accepted_revision == 2
        generation = configurations.capture(
            live.asset,
            CaptureConfiguredGeneration(
                expected_revision=2, configuration=config.reference(), idempotency_key=uuid4()
            ),
            live.actor,
            uuid4(),
        )
        original = material()
        if options:
            # Synthetic H review explicitly approves a finite ceiling for title+Chinese body.
            original = original.model_copy(
                update={
                    "policy": original.policy.model_copy(
                        update={
                            "max_tokens": 2048,
                            "max_cost_minor": 2048,
                            "request_max_tokens": 1024,
                        }
                    )
                }
            )
        context = query_context(generation, uuid4(), live.actor)
        original = Admission.model_validate(
            {
                **original.model_dump(),
                "context": context,
                "policy": original.policy.model_copy(
                    update={
                        "owner_id": live.actor.id,
                        "asset_id": live.asset,
                        "generation_id": generation.id,
                    }
                ),
                "model": modelref,
                "credential": credential_reference(key),
                "credential_generation": key.generation,
                "engine_artifact": config.engine,
                "engine_egress": engref,
                "provider_egress": provref,
                "sources": tuple(
                    SourceFile(id=s.file_id, sha256=s.sha256) for s in generation.sources
                ),
            }
        )
        f = seed(original)
        q = {v.kind: v for v in f.repository.facts.values() if isinstance(v, QualificationReceipt)}
        if options.get("mapped", False):
            q["transform"] = QualificationReceipt.model_validate(
                {
                    **q["transform"].model_dump(),
                    "checks": (*q["transform"].checks, *sorted(MAPPED_TRANSFORM_CHECKS)),
                }
            )
        review_kind = getattr(request, "param", None)
        if isinstance(review_kind, str):
            assert review_kind in q
            q[review_kind] = q[review_kind].model_copy(
                update={"expires_at": original.issued_at + timedelta(seconds=45)}
            )
        inc = f.incarnation
        q["engine"] = q["engine"].model_copy(update={"subject_digest": inc.engine_artifact.sha256})
        q["network"] = q["network"].model_copy(
            update={
                "subject_digest": sha(
                    canonical(
                        {
                            "engine_instance": str(inc.engine_instance),
                            "broker_endpoint": inc.broker_endpoint,
                            "artifact": inc.engine_artifact.model_dump(mode="json"),
                        }
                    )
                )
            }
        )
        inc = inc.model_copy(
            update={
                "qualification": q["engine"].reference(),
                "network_proof": q["network"].reference(),
            }
        )
        b = f.binding.model_copy(
            update={
                "incarnation": inc.reference(),
                "processing": config.processing,
                "engine_destination_id": destinations[0],
                "provider_destination_id": destinations[1],
            }
        )
        q["model"] = q["model"].model_copy(update={"subject_digest": model_subject(b)})
        q["transform"] = q["transform"].model_copy(
            update={"subject_digest": transform_subject(b, inc)}
        )
        q["binding"] = q["binding"].model_copy(
            update={
                "subject_digest": sha(
                    canonical(
                        {
                            "incarnation": b.incarnation.model_dump(mode="json"),
                            "provider_instance": b.provider_instance,
                            "dataset_tenant_model_ref": b.dataset_tenant_model_ref,
                            "wire_model": b.wire_model,
                            "dimensions": b.dimensions,
                        }
                    )
                )
            }
        )
        q["tariff"] = q["tariff"].model_copy(
            update={
                "subject_digest": sha(
                    canonical({"currency": "USD", "numerator": 1, "denominator": 1})
                )
            }
        )
        q["source"] = q["source"].model_copy(
            update={
                "subject_digest": sha(
                    canonical(
                        {
                            "generation": str(generation.id),
                            "source_digest": generation.source_digest,
                            "configuration_digest": generation.configuration_digest,
                            "classification": "Internal",
                        }
                    )
                )
            }
        )
        b = b.model_copy(
            update={
                "model_qualification": q["model"].reference(),
                "transform_qualification": q["transform"].reference(),
                "configuration_readback": q["binding"].reference(),
            }
        )
        ceiling = next(
            v for v in f.repository.facts.values() if isinstance(v, OperatorCeiling)
        ).model_copy(
            update={
                "binding": b.reference(),
                "tariff_qualification": q["tariff"].reference(),
                "reviewed_evidence": q["source"].reference(),
            }
        )
        r = PostgresWorkloadLedger(dsn)
        with (
            event_context(actor_id=live.actor.id, actor_kind="human", trace_id=uuid4()),
            r.transaction(),
        ):
            for fact in [*q.values(), inc, b, ceiling]:
                r.retain(fact, live.actor.id, uuid4())
        issuer = TrustedWorkloadIssuer(
            configurations,
            models,
            credentials,
            live.base.egress,
            r,
            profiles=(live.evidence.material.profile,),
        )
        yield Prepared(live, issuer, f.token, b, generation, ceiling)
    finally:
        with psycopg.connect(dsn) as c:
            c.execute("DROP SCHEMA platform_content_provider CASCADE")
        migration.down()


def build_actual(prepared: Prepared) -> Actual:
    live, issuer, generation = prepared.live, prepared.issuer, prepared.generation
    r = issuer.repository
    dsn = r.dsn
    body = RetrieveLive(
        operation="retrieve",
        generation_id=generation.id,
        query="synthetic query",
        limit=3,
        idempotency_key=uuid4(),
    )
    request_digest = digest({"asset": live.asset, "body": body.model_dump(mode="json")})
    offer = issuer.offer(
        generation,
        live.actor,
        uuid4(),
        purpose="query_embedding",
        command_key=body.idempotency_key,
        request_digest=request_digest,
        query=body.query,
    )
    consent = issuer.confirm(
        offer,
        OwnerBudgetConfirmation(**offer.bounds.model_dump(), offer_digest=offer.digest()),
        live.actor,
        uuid4(),
    )
    commands = PostgresLiveCommandRepository(dsn)
    command = LiveCommandRecord(
        id=uuid4(),
        asset_id=live.asset,
        actor_id=live.actor.id,
        trace_id=uuid4(),
        body=body,
        request_digest=request_digest,
        qualification_id=None,
        created_at=r.now(),
    )
    with (
        event_context(actor_id=live.actor.id, actor_kind="human", trace_id=uuid4()),
        r.transaction(),
    ):
        commands.save_command(command)
        admitted = issuer.admit(
            query_context(generation, command.id, live.actor), consent.id, live.actor, uuid4()
        )
    with (
        event_context(actor_id=live.actor.id, actor_kind="human", trace_id=uuid4()),
        r.transaction(),
    ):
        assert commands.claim(command)
    transport = SyntheticTransport()
    service = GWorkloadBroker(
        r,
        authority=issuer,
        credentials=PlatformSecretResolver(issuer.credentials),
        transport=transport,
    )
    return Actual(
        live, issuer, service, transport, consent, admitted, prepared.token, prepared.binding
    )


@pytest.fixture
def actual(prepared: Prepared) -> Actual:
    return build_actual(prepared)


def test_concrete_issuer_uses_current_platform_authority_stable_material_and_one_send(
    actual: Actual,
):
    x = actual
    generation = x.issuer.configurations.read(
        x.admission.context.asset_id, x.admission.context.generation_id, x.live.actor, uuid4()
    )
    source = GQualifiedEvidence(x.issuer, x.consent.id)
    a = source.read(generation, x.live.actor, uuid4())
    b = source.read(generation, x.live.actor, uuid4())
    assert (
        a == b
        and a.issuer == x.consent.reference()
        and a.embedding.budget == x.consent.policy.reference()
    )
    assert source.read_qualified(generation, x.live.actor, uuid4(), a) == a
    first = x.execute()
    assert x.execute() == first and x.transport.calls == 1
    assert (
        len(x.service.completed(x.admission.context, subject=x.live.actor, trace_id=uuid4())) == 1
    )


def test_concrete_issuer_credential_use_revocation_blocks_cached_read(actual: Actual):
    x = actual
    x.execute()
    scenario = x.live.base.base.scenario
    scenario.grant(
        tuple(
            p
            for p in scenario.rules
            if not (p.resource_type == "model_credential" and p.action == "use")
        )
    )
    with pytest.raises(AccessDeniedError):
        x.execute()
    assert x.transport.calls == 1


def test_concrete_issuer_current_file_disable_blocks_dispatch(actual: Actual):
    x = actual
    x.issuer.content.disable(
        "file",
        x.admission.sources[0].id,
        DisableFile(reason="synthetic revocation", idempotency_key=uuid4()),
        x.live.actor,
        uuid4(),
    )
    with pytest.raises(ContentError):
        x.execute()
    assert x.transport.calls == 0


@pytest.mark.parametrize(
    "prepared",
    ["engine", "network", "model", "transform", "binding", "tariff", "source"],
    indirect=True,
)
def test_every_required_review_bounds_stable_material_lease_and_cached_reply(
    actual: Actual, monkeypatch
):
    x = actual
    r = x.issuer.repository
    ceiling = r.exact(OperatorCeiling, x.consent.offer.ceiling)
    incarnation = r.exact(WorkloadIncarnation, x.binding.incarnation)
    refs = (
        incarnation.qualification,
        incarnation.network_proof,
        x.binding.model_qualification,
        x.binding.transform_qualification,
        x.binding.configuration_readback,
        ceiling.tariff_qualification,
        ceiling.reviewed_evidence,
    )
    deadline = min(r.exact(QualificationReceipt, ref).expires_at for ref in refs)
    generation = x.issuer.configurations.read(
        x.admission.context.asset_id, x.admission.context.generation_id, x.live.actor, uuid4()
    )
    material = x.issuer.material(x.consent.id, generation, x.live.actor, uuid4())
    assert material.expires_at == deadline < x.consent.policy.expires_at
    assert x.admission.expires_at == r.link(x.admission.id)[3].expires_at == deadline
    assert x.issuer.material(x.consent.id, generation, x.live.actor, uuid4()) == material
    x.execute()
    assert x.transport.calls == 1
    monkeypatch.setattr(r, "now", lambda: deadline + timedelta(microseconds=1))
    with pytest.raises(BrokerError):
        x.execute()
    assert x.transport.calls == 1


@pytest.mark.parametrize("prepared", ["network"], indirect=True)
def test_review_deadline_before_first_dispatch_produces_zero_send(actual: Actual, monkeypatch):
    r = actual.issuer.repository
    monkeypatch.setattr(r, "now", lambda: actual.admission.expires_at + timedelta(microseconds=1))
    with pytest.raises(BrokerError):
        actual.execute()
    assert actual.transport.calls == 0 and r.reservations(actual.admission.id) == ()


@pytest.mark.parametrize("prepared", ["transform"], indirect=True)
def test_direct_sql_admission_cannot_exceed_an_exact_review_deadline(
    prepared: Prepared, monkeypatch
):
    r = prepared.issuer.repository
    save = r.save_admission

    def unsafe_direct_insert(value: Admission, trace):
        save(value.model_copy(update={"expires_at": value.policy.expires_at}), trace)

    monkeypatch.setattr(r, "save_admission", unsafe_direct_insert)
    with pytest.raises(psycopg.Error, match="G qualification deadline"):
        build_actual(prepared)
