"""Actual owned PG/registry/governance; all positive qualification is contract_fixture only."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_admission import synthetic_evidence
from test_content_configuration_postgres import Fixture as ConfigurationFixture
from test_content_configuration_postgres import configured as configured
from test_content_http import scenario as scenario

from agent_platform_api import main
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.content.admission import (
    EngineDescriptor,
    KnowledgeProfiles,
    ProcessingDescriptor,
    QualificationEvidence,
)
from agent_platform_api.content.configuration import (
    CaptureConfiguredGeneration,
    ExactConfigurationReference,
)
from agent_platform_api.content.configuration_service import ConfiguredGenerationService
from agent_platform_api.content.configured_processing import (
    ConfiguredProcessingService,
    GovernedAction,
)
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.processing import Observation, ProcessingConflict, ProcessingState
from agent_platform_api.content.reference_resolution import KnowledgeReferenceResolver
from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_admission_repository import (
    AdmissionMigrationRunner,
    PostgresConfiguredProcessingRepository,
)
from agent_platform_api.persistence.content_processing_repository import (
    PostgresProcessingRepository,
    ProcessingMigrationRunner,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@dataclass
class SyntheticQualifications:
    values: dict[UUID, QualificationEvidence]

    def read(self, generation: UUID) -> QualificationEvidence:
        if generation not in self.values:
            raise ContentError("trusted_qualification_unavailable")
        return self.values[generation]


@dataclass
class Fixture:
    base: ConfigurationFixture
    service: ConfiguredProcessingService
    models: PostgresModelGovernanceRepository
    model_id: UUID
    egress: PostgresEgressRepository
    policy: EgressPolicy
    source: SyntheticQualifications
    generation: UUID
    legacy_state: ProcessingState

    def state(self) -> ProcessingState:
        return self.service.read(
            self.base.asset, self.generation, self.base.actor, uuid4()
        ).processing

    def command(
        self, action: GovernedAction, observation: Observation | None = None
    ) -> ProcessingState:
        result = self.service.command(
            self.base.asset,
            self.generation,
            action,
            self.state().state_revision,
            self.base.actor,
            uuid4(),
            uuid4(),
            observation=observation,
        )
        assert not result.execution_allowed
        return result.processing

    def claim(self) -> ProcessingState:
        self.command("queue")
        return self.command("claim")


def observed(state: ProcessingState, outcome: str) -> Observation:
    return Observation.model_validate(
        dict(
            generation_id=state.generation_id,
            attempt_id=state.attempt_id,
            fence=state.fence,
            outcome=outcome,
        )
    )


@pytest.fixture
def admission(configured: ConfigurationFixture) -> Iterator[Fixture]:
    f = configured
    processing = ProcessingMigrationRunner(f.scenario.dsn)
    processing.up()
    legacy = PostgresProcessingRepository(f.scenario.dsn).register(
        f.old_intent, f.actor.id, uuid4(), uuid4()
    )
    bridge = AdmissionMigrationRunner(f.scenario.dsn)
    bridge.up()
    with psycopg.connect(f.scenario.dsn) as connection:
        for name in ("0048_model_registry", "0017_egress_policies"):
            connection.execute((MIGRATION_ROOT / f"{name}.up.sql").read_text(encoding="utf-8"))
    try:
        rules = tuple(
            PermissionPolicy(
                uuid4(),
                f.scenario.role,
                PermissionDomain.PLATFORM,
                "read",
                resource,
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for resource in ("model_registry", "data_egress_policy")
        )
        f.scenario.rules = (*f.scenario.rules, *rules)
        f.scenario.grant(f.scenario.rules)
        models = PostgresModelGovernanceRepository(f.scenario.dsn)
        metadata = ModelConfiguration(
            name="Fixture Embedding",
            provider="fixture-provider",
            model_id="fixture-embedding",
            endpoint="https://embedding.invalid/v1",
            type="Embedding",
            location="cloud",
            environment="TEST",
        )
        model = models.save(
            "registry", metadata, f.actor.id, uuid4(), "synthetic metadata; no calls"
        )
        model_ref = ExactConfigurationReference(
            id=model.id, revision=1, sha256=sha256(metadata.model_dump_json().encode()).hexdigest()
        )
        egress = PostgresEgressRepository(f.scenario.dsn)
        policy = egress.save(
            EgressPolicy(
                id=uuid4(),
                revision=1,
                scope="platform",
                environment="TEST",
                destinations=(uuid4(),),
                classifications=("Public",),
            ),
            expected=None,
            actor_id=f.actor.id,
            trace_id=uuid4(),
        )
        old = f.content.intent(f.asset, f.old_intent, f.actor, uuid4()).generation
        engine = EngineDescriptor(
            id=uuid4(),
            revision=1,
            source_commit=old.engine_source_commit,
            image_digest=old.engine_image_digest,
        )
        profile = ProcessingDescriptor(
            id=uuid4(), revision=1, engine=engine.reference(), embedding=model_ref, dimensions=8
        )
        config = f.configuration.model_copy(
            update=dict(
                engine=engine.reference(),
                processing=profile.reference(),
                embedding=model_ref,
                egress=ExactConfigurationReference(
                    id=policy.id, revision=1, sha256=digest(policy.model_dump(mode="json"))
                ),
            )
        )
        service = ConfiguredGenerationService(f.content, f.service.repository, (config,))
        generation = service.capture(
            f.asset,
            CaptureConfiguredGeneration(
                expected_revision=1, configuration=config.reference(), idempotency_key=uuid4()
            ),
            f.actor,
            uuid4(),
        )
        references = KnowledgeReferenceResolver(
            f.content,
            ModelGovernanceService(models, f.scenario.secured.access),
            egress,
            KnowledgeProfiles(engines=(engine,), processing=(profile,)),
        )
        repository = PostgresConfiguredProcessingRepository(f.scenario.dsn)
        proof = synthetic_evidence(
            generation, references.resolve(generation, f.actor, uuid4()), repository.clock()
        )
        source = SyntheticQualifications({generation.id: proof})
        governed = ConfiguredProcessingService(
            service, references, repository, qualification_source=source
        )
        governed.register(f.asset, generation.id, f.actor, uuid4(), uuid4())
        yield Fixture(f, governed, models, model.id, egress, policy, source, generation.id, legacy)
    finally:
        # Explicit owned fixture teardown. A populated downgrade is separately proven to reject.
        with psycopg.connect(f.scenario.dsn) as connection:
            connection.execute("DROP TABLE platform_content.processing_admission")
        processing.down()
        bridge.down()
        with psycopg.connect(f.scenario.dsn) as connection:
            for name in ("0017_egress_policies", "0048_model_registry"):
                connection.execute(
                    (MIGRATION_ROOT / f"{name}.down.sql").read_text(encoding="utf-8")
                )


def test_real_references_resolve_but_default_qualification_still_denies(admission: Fixture) -> None:
    f = admission
    normal = ConfiguredProcessingService(
        f.service.configurations, f.service.references, f.service.repository
    )
    preflight = normal.preflight(f.base.asset, f.generation, f.base.actor, uuid4())
    assert preflight.references_resolved and not preflight.governance_permitted
    assert not preflight.execution_allowed and preflight.blockers == (
        "trusted_qualification_unavailable",
    )
    with pytest.raises(ContentError, match="trusted_qualification_unavailable"):
        normal.command(
            f.base.asset,
            f.generation,
            "queue",
            f.state().state_revision,
            f.base.actor,
            uuid4(),
            uuid4(),
        )
    assert f.state().state == "blocked"
    metadata = f.models.get("registry", f.model_id)
    assert (
        not metadata.effective
        and not metadata.runtime_eligible
        and metadata.verification_status == "unverified"
    )


@pytest.mark.parametrize("declared_dimensions", [8, 9])
def test_declared_embedding_dimensions_match_exact_processing_metadata(
    admission: Fixture, declared_dimensions: int
) -> None:
    f = admission
    current = f.models.get("registry", f.model_id)
    config = ModelConfiguration.model_validate(
        {**current.configuration.model_dump(), "embedding_dimensions": declared_dimensions}
    )
    stored = f.models.save("registry", config, f.base.actor.id, uuid4(), "dimension fixture")
    ref = ExactConfigurationReference(
        id=stored.id, revision=1, sha256=sha256(config.model_dump_json().encode()).hexdigest()
    )
    resolver = f.service.references
    profile = resolver.profiles.processing[0].model_copy(update={"embedding": ref})
    profiles = resolver.profiles.model_copy(update={"processing": (profile,)})
    generation = f.service.configurations.read(f.base.asset, f.generation, f.base.actor, uuid4())
    candidate = generation.model_copy(
        update={
            "configuration": generation.configuration.model_copy(
                update={"embedding": ref, "processing": profile.reference()}
            )
        }
    )
    reader = KnowledgeReferenceResolver(
        resolver.content, resolver.models, resolver.egress, profiles
    )
    if declared_dimensions == 9:
        with pytest.raises(ContentError, match="embedding_reference_conflict"):
            reader.resolve(candidate, f.base.actor, uuid4())
    else:
        assert reader.resolve(candidate, f.base.actor, uuid4()).dimensions == 8
    assert not stored.runtime_eligible and not stored.effective


def test_fixture_queue_claim_and_duplicate_receipts_reuse_one_journal(admission: Fixture) -> None:
    f = admission
    key = uuid4()
    action: GovernedAction = "queue"
    args = (f.base.asset, f.generation, action, 1, f.base.actor, uuid4(), key)
    first = f.service.command(*args)
    claimed = f.command("claim")
    repeated = f.service.command(*args)
    assert repeated == first and claimed.attempt == 1
    assert first.evidence_provenance == "contract_fixture" and not first.execution_allowed
    with psycopg.connect(f.base.scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*),bool_or(execution_allowed) FROM platform_content.processing_admission"
        ).fetchone() == (2, False)
    with pytest.raises(ProcessingConflict, match="idempotency_conflict"):
        f.service.command(f.base.asset, f.generation, "cancel", 1, f.base.actor, uuid4(), key)
    assert f.state() == claimed


@pytest.mark.parametrize(
    "resource,action",
    [
        ("knowledge_asset", "ingest"),
        ("file", "read"),
        ("model_registry", "read"),
        ("data_egress_policy", "read"),
    ],
)
def test_current_authority_revocation_denies_next_claim(
    admission: Fixture, resource: str, action: str
) -> None:
    f = admission
    f.command("queue")
    f.base.scenario.grant(
        tuple(r for r in f.base.scenario.rules if (r.resource_type, r.action) != (resource, action))
    )
    with pytest.raises(AccessDeniedError):
        f.service.command(f.base.asset, f.generation, "claim", 2, f.base.actor, uuid4(), uuid4())
    assert f.service.repository.state(f.service.repository.target(f.generation)).state == "queued"


@pytest.mark.parametrize("target", ["model", "egress"])
def test_reference_revision_drift_never_follows_latest(admission: Fixture, target: str) -> None:
    f = admission
    f.command("queue")
    if target == "model":
        current = f.models.get("registry", f.model_id)
        assert isinstance(current.configuration, ModelConfiguration)
        f.models.save(
            "registry",
            current.configuration,
            f.base.actor.id,
            uuid4(),
            "new fixture revision",
            identity=f.model_id,
            expected=1,
        )
    else:
        f.egress.save(
            f.policy.model_copy(update={"revision": 2}),
            expected=1,
            actor_id=f.base.actor.id,
            trace_id=uuid4(),
        )
    with pytest.raises(ContentError, match="reference_conflict"):
        f.command("claim")
    assert f.state().state == "queued"


@pytest.mark.parametrize(
    "field,value",
    [("provider", "wrong-provider"), ("dimensions", 16), ("endpoint_digest", "0" * 64)],
)
def test_wrong_evidence_cannot_append_transition_or_receipt(
    admission: Fixture, field: str, value: object
) -> None:
    f = admission
    data = f.source.values[f.generation].model_dump(mode="json")
    data["references"][field] = value
    f.source.values[f.generation] = QualificationEvidence.model_validate(data)
    with pytest.raises(ContentError, match="reference_mismatch"):
        f.command("queue")
    assert f.state().state_revision == 1
    with psycopg.connect(f.base.scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_content.processing_admission"
        ).fetchone() == (0,)


def test_expired_evidence_denies_claim_but_allows_authorized_cancel(admission: Fixture) -> None:
    f = admission
    f.command("queue")
    now = f.service.repository.clock()
    proof = f.source.values[f.generation]
    f.source.values[f.generation] = QualificationEvidence.model_validate(
        {
            **proof.model_dump(),
            "issued_at": now - timedelta(minutes=2),
            "expires_at": now - timedelta(minutes=1),
        }
    )
    with pytest.raises(ContentError, match="expired_or_future"):
        f.command("claim")
    assert f.command("cancel").state == "cancelled"


def test_same_evidence_identity_cannot_be_rebound_and_claim_rolls_back(admission: Fixture) -> None:
    f = admission
    f.command("queue")
    proof = f.source.values[f.generation]
    f.source.values[f.generation] = QualificationEvidence.model_validate(
        {**proof.model_dump(), "expires_at": proof.expires_at + timedelta(minutes=1)}
    )
    with pytest.raises(ContentError, match="identity_conflict"):
        f.command("claim")
    assert f.state().state == "queued" and f.state().attempt == 0


def test_legacy_journal_survives_bridge_and_future_legacy_intent_is_linked(
    admission: Fixture,
) -> None:
    f = admission
    repo = PostgresProcessingRepository(f.base.scenario.dsn)
    assert repo.state(f.base.old_intent) == f.legacy_state
    next_state = repo.act(f.base.old_intent, "cancel", 1, f.base.actor.id, uuid4(), uuid4())
    assert next_state.state == "cancelled"
    from test_content_persistence import ContentDatabase

    _, _, identity = ContentDatabase(
        f.base.scenario.dsn, f.base.content.repository, f.base.actor.id, f.base.scenario.secured
    ).seed()
    assert repo.register(identity, f.base.actor.id, uuid4(), uuid4()).state == "blocked"


def test_populated_downgrade_refuses_to_delete_configured_history(admission: Fixture) -> None:
    f = admission
    prior = f.state()
    with pytest.raises(psycopg.DatabaseError, match="history prevents downgrade"):
        AdmissionMigrationRunner(f.base.scenario.dsn).down()
    assert f.state() == prior


def test_old_attempt_and_foreign_generation_cannot_overwrite_current(admission: Fixture) -> None:
    f = admission
    first = f.claim()
    f.command("observe", observed(first, "no_effect"))
    second = f.claim()
    late = f.command("observe", observed(first, "complete"))
    assert late.state == "dispatching" and late.attempt_id == second.attempt_id
    foreign = observed(second, "complete").model_copy(update={"generation_id": uuid4()})
    with pytest.raises(ProcessingConflict, match="foreign_generation"):
        f.command("observe", foreign)
    assert f.state() == late


def test_readonly_reconcile_rechecks_revocation_and_deduplicates_receipt(
    admission: Fixture,
) -> None:
    f = admission
    claimed = f.claim()
    pending = f.command("observe", observed(claimed, "unknown"))
    calls: list[int] = []

    class Observer:
        def observe(self, state: ProcessingState) -> Observation:
            require_standalone_dispatch()
            calls.append(1)
            return observed(state, "complete")

    f.service.observer = Observer()
    key = uuid4()
    args = (f.base.asset, f.generation, pending.state_revision, f.base.actor, uuid4(), key)
    result = f.service.reconcile(*args)
    assert result.processing.state == "complete" and not result.execution_allowed
    assert f.service.reconcile(*args) == result and len(calls) == 1


def test_post_observation_revoke_discards_returned_result(admission: Fixture) -> None:
    f = admission
    pending = f.command("observe", observed(f.claim(), "unknown"))

    class Observer:
        def observe(self, state: ProcessingState) -> Observation:
            require_standalone_dispatch()
            f.base.scenario.grant(
                tuple(r for r in f.base.scenario.rules if r.resource_type != "model_registry")
            )
            return observed(state, "complete")

    f.service.observer = Observer()
    with pytest.raises(AccessDeniedError):
        f.service.reconcile(
            f.base.asset, f.generation, pending.state_revision, f.base.actor, uuid4(), uuid4()
        )
    assert f.state() == pending


def test_actual_factory_never_injects_fixture_qualification(
    admission: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = admission
    monkeypatch.setenv("PLATFORM_DATABASE_URL", f.base.scenario.dsn)
    monkeypatch.setattr(
        main, "build_access_application_from_environment", lambda: f.base.scenario.secured.access
    )
    generation = f.service.configurations.read(f.base.asset, f.generation, f.base.actor, uuid4())
    app = main.create_production_app(
        knowledge_configurations=(generation.configuration,),
        knowledge_profiles=f.service.references.profiles,
    )
    service = app.state.configured_processing_service
    assert isinstance(service, ConfiguredProcessingService)
    status = service.preflight(f.base.asset, f.generation, f.base.actor, uuid4())
    assert (
        status.references_resolved
        and not status.governance_permitted
        and not status.execution_allowed
    )
    assert not any("processing-target" in p for p in app.openapi()["paths"])


def test_bridge_roundtrip_preserves_legacy_and_unknown_dependents_block_down(
    configured: ConfigurationFixture,
) -> None:
    f = configured
    processing = ProcessingMigrationRunner(f.scenario.dsn)
    bridge = AdmissionMigrationRunner(f.scenario.dsn)
    processing.up()
    repo = PostgresProcessingRepository(f.scenario.dsn)
    old = repo.register(f.old_intent, f.actor.id, uuid4(), uuid4())
    bridge.up()
    try:
        with psycopg.connect(f.scenario.dsn) as connection:
            connection.execute(
                "CREATE VIEW platform_content.bridge_fixture_dependency AS "
                "SELECT id FROM platform_content.processing_target"
            )
        try:
            with pytest.raises(psycopg.DatabaseError):
                bridge.down()
            assert repo.state(f.old_intent) == old
            with psycopg.connect(f.scenario.dsn) as connection:
                assert connection.execute(
                    "SELECT count(*) FROM platform_content.processing_target"
                ).fetchone() == (1,)
        finally:
            with psycopg.connect(f.scenario.dsn) as connection:
                connection.execute("DROP VIEW platform_content.bridge_fixture_dependency")
        bridge.down()
        changed = repo.act(f.old_intent, "cancel", 1, f.actor.id, uuid4(), uuid4())
        bridge.up()
        assert repo.state(f.old_intent) == changed
    finally:
        bridge.down()
        processing.down()


def test_configured_claim_race_has_one_attempt_and_one_admission(admission: Fixture) -> None:
    f = admission
    queued = f.command("queue")

    def claim() -> str:
        try:
            result = f.service.command(
                f.base.asset,
                f.generation,
                "claim",
                queued.state_revision,
                f.base.actor,
                uuid4(),
                uuid4(),
            )
            assert result.processing.attempt == 1 and not result.execution_allowed
            return "claimed"
        except ProcessingConflict as error:
            assert str(error) == "processing_revision_conflict"
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: claim(), range(2)))
    assert sorted(results) == ["claimed", "conflict"]
    assert f.state().attempt == 1
    with psycopg.connect(f.base.scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_content.processing_admission"
        ).fetchone() == (2,)


def test_database_target_guard_rolls_back_foreign_generation_event(admission: Fixture) -> None:
    f = admission
    state = f.state()
    foreign = state.model_copy(update={"generation_id": uuid4(), "state_revision": 2})
    with psycopg.connect(f.base.scenario.dsn) as connection:
        before = connection.execute("SELECT count(*) FROM platform_content.outbox").fetchone()
    with pytest.raises(psycopg.DatabaseError, match="target identity mismatch"):
        with f.base.content.repository.transaction():
            f.service.repository._append(
                foreign,
                "queue",
                f.base.actor.id,
                uuid4(),
                uuid4(),
                digest("deliberately foreign fixture"),
                None,
                "applied",
            )
    assert f.state() == state
    with psycopg.connect(f.base.scenario.dsn) as connection:
        assert (
            connection.execute("SELECT count(*) FROM platform_content.outbox").fetchone() == before
        )


def test_evidence_expiring_during_readonly_observation_cannot_commit(admission: Fixture) -> None:
    f = admission
    pending = f.command("observe", observed(f.claim(), "unknown"))

    class Observer:
        def observe(self, state: ProcessingState) -> Observation:
            require_standalone_dispatch()
            proof = f.source.values[f.generation]
            now = f.service.repository.clock()
            f.source.values[f.generation] = QualificationEvidence.model_validate(
                {
                    **proof.model_dump(),
                    "issued_at": now - timedelta(minutes=2),
                    "expires_at": now - timedelta(minutes=1),
                }
            )
            return observed(state, "complete")

    f.service.observer = Observer()
    with pytest.raises(ContentError, match="expired_or_future"):
        f.service.reconcile(
            f.base.asset, f.generation, pending.state_revision, f.base.actor, uuid4(), uuid4()
        )
    assert f.state() == pending
