"""Owned PG + real catalog/current permission/journal. Live trust and transport are synthetic.

No engine, credential or model request is made, and no dependency admission is claimed.
The inherited database fixture validates the dedicated S1 DSN before any migration.
"""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.types.json import Jsonb
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_admission_postgres import Fixture as AdmissionFixture
from test_content_admission_postgres import admission as admission
from test_content_configuration_postgres import configured as configured
from test_content_http import scenario as scenario
from test_content_live_rc2 import reference, response, synthetic_material

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.configuration import (
    CaptureConfiguredGeneration,
    ConfiguredGeneration,
)
from agent_platform_api.content.configuration_service import ConfiguredGenerationService
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.live_domain import (
    CompletionMaterial,
    EngineMapping,
    LiveCompletion,
    LiveQualification,
    LiveQualificationMaterial,
    OperationKind,
    PublicationValidation,
)
from agent_platform_api.content.live_service import LiveRc2Service
from agent_platform_api.content.processing import ProcessingConflict, ProcessingState
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireRequest, Rc2WireResponse
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_live_repository import PostgresLiveContentRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]

TABLES = (
    "live_command_result",
    "live_command_claim",
    "live_command",
    "live_publication",
    "live_completion",
    "live_engine_mapping",
    "live_operation_result",
    "live_operation",
    "live_processing_admission",
    "live_qualification_revocation",
    "live_qualification",
)
PROPOSAL_ROOT = MIGRATION_ROOT.parent / "proposals"

FUNCTIONS = (
    "command_result",
    "command",
    "publication",
    "completion",
    "mapping",
    "result",
    "operation",
    "admission",
    "qualification",
)


@dataclass
class SyntheticEvidence:
    material: LiveQualificationMaterial

    def read(
        self, generation: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> LiveQualificationMaterial:
        return self.material


@dataclass
class SyntheticTransport:
    requests: list[Rc2WireRequest] = field(default_factory=list)
    before_response: Callable[[], None] | None = None
    lost: bool = False

    def send(self, request: Rc2WireRequest, qualification: LiveQualification) -> Rc2WireResponse:
        require_standalone_dispatch()
        self.requests.append(request)
        if self.before_response:
            self.before_response()
        if self.lost:
            raise TimeoutError("synthetic response lost")
        if request.path.endswith("/documents"):
            return response([{"id": "document", "dataset_id": "dataset"}])
        return response({"id": "dataset"} if request.path == "/api/v1/datasets" else None)


@dataclass
class SyntheticValidation:
    before_completion: Callable[[], None] | None = None
    before_publication: Callable[[], None] | None = None
    foreign_proof: bool = False

    def complete(
        self,
        generation: ConfiguredGeneration,
        state: ProcessingState,
        mappings: tuple[EngineMapping, ...],
        qualification: LiveQualification,
    ) -> CompletionMaterial:
        require_standalone_dispatch()
        if self.before_completion:
            self.before_completion()
        assert state.attempt_id is not None and state.fence is not None
        return CompletionMaterial(
            generation_id=uuid4() if self.foreign_proof else generation.id,
            attempt_id=state.attempt_id,
            fence=state.fence,
            source_digest=generation.source_digest,
            configuration_digest=generation.configuration_digest,
            mapping_digest=digest([m.model_dump(mode="json") for m in mappings]),
            qualification=qualification.reference(),
            source_verification=reference(),
            parser_verification=reference(),
            embedding_verification=reference(),
            completion_verification=reference(),
        )

    def publication(
        self, generation: ConfiguredGeneration, completion: LiveCompletion
    ) -> PublicationValidation:
        require_standalone_dispatch()
        if self.before_publication:
            self.before_publication()
        return PublicationValidation(
            generation_id=generation.id,
            completion=completion.reference(),
            source_digest=generation.source_digest,
            fidelity=reference(),
            coverage=reference(),
            human_acceptance=reference(),
        )


class SyntheticProviderGuard:
    """Explicit isolated qualification seam; never a live F admission/usage assertion."""

    query_supported = True

    def require(self, context, generation, qualification, actor, trace, *, completed=False):
        assert context.actor_id == actor.id
        assert context.generation_id == generation.id
        return qualification.material.embedding.engine_model


@dataclass
class SyntheticPublicationAuthority:
    allowed: set[UUID]

    def require(self, generation: ConfiguredGeneration, actor: Subject, trace: UUID) -> None:
        if actor.id not in self.allowed:
            raise AccessDeniedError()


@dataclass
class LiveFixture:
    base: AdmissionFixture
    service: LiveRc2Service
    generation: ConfiguredGeneration
    evidence: SyntheticEvidence
    transport: SyntheticTransport
    validation: SyntheticValidation
    authority: SyntheticPublicationAuthority

    @property
    def actor(self) -> Subject:
        return self.base.base.actor

    @property
    def asset(self) -> UUID:
        return self.generation.asset_id

    @property
    def repository(self) -> PostgresLiveContentRepository:
        return self.service.repository

    def state(self) -> ProcessingState:
        return self.repository.state(self.repository.target(self.generation.id))

    def qualify(
        self, actor: Subject | None = None, purpose: Literal["ingest", "publish"] = "ingest"
    ) -> LiveQualification:
        return self.service.issue_qualification(
            self.asset, self.generation.id, actor or self.actor, uuid4(), purpose=purpose
        )

    def command(
        self,
        action: Literal["queue", "claim", "expire", "cancel"],
        qualification: LiveQualification | None = None,
    ) -> ProcessingState:
        return self.service.command(
            self.asset,
            self.generation.id,
            action,
            self.state().state_revision,
            self.actor,
            uuid4(),
            uuid4(),
            qualification_id=qualification.id if qualification else None,
        )

    def claim(self) -> LiveQualification:
        qualification = self.qualify()
        self.command("queue", qualification)
        self.command("claim", qualification)
        return qualification

    def dispatch(
        self, qualification: LiveQualification, kind: OperationKind = "create_dataset"
    ) -> Any:
        return self.service.dispatch(
            self.asset,
            self.generation.id,
            qualification.id,
            kind,
            self.actor,
            uuid4(),
            source_id=self.generation.sources[0].id if kind == "upload_source" else None,
        )

    def pending(self) -> LiveQualification:
        qualification = self.claim()
        kinds: tuple[OperationKind, ...] = ("create_dataset", "upload_source", "parse_documents")
        for kind in kinds:
            assert self.dispatch(qualification, kind).disposition == "acknowledged"
        assert self.state().state == "pending_verification"
        return qualification

    def complete(self) -> tuple[LiveQualification, LiveCompletion]:
        qualification = self.pending()
        completion = self.service.complete(
            self.asset, self.generation.id, qualification.id, self.actor, uuid4(), uuid4()
        )
        return qualification, completion


@pytest.fixture
def live(admission: AdmissionFixture) -> Iterator[LiveFixture]:
    f = admission.base
    with psycopg.connect(f.scenario.dsn) as c:
        c.execute((PROPOSAL_ROOT / "0079_content_live_rc2.up.sql").read_text())
    try:
        seed = synthetic_material()
        old = admission.service.configurations.catalog.resolve(
            admission.service.configurations.repository.generation(
                admission.generation
            ).configuration.reference()
        )
        config = old.model_copy(
            update={"id": uuid4(), "engine": seed.profile.reference(), "processing": reference()}
        )
        configurations = ConfiguredGenerationService(f.content, f.service.repository, (config,))
        generation = configurations.capture(
            f.asset,
            CaptureConfiguredGeneration(
                expected_revision=1, configuration=config.reference(), idempotency_key=uuid4()
            ),
            f.actor,
            uuid4(),
        )
        material = LiveQualificationMaterial.model_validate(
            {
                **seed.model_dump(),
                "generation_id": generation.id,
                "asset_id": generation.asset_id,
                "source_revision": generation.source_revision,
                "source_digest": generation.source_digest,
                "configuration_digest": generation.configuration_digest,
                "processing": config.processing,
                "embedding": {**seed.embedding.model_dump(), "model": config.embedding},
                "egress": config.egress,
            }
        )
        evidence = SyntheticEvidence(material)
        transport, validation = SyntheticTransport(), SyntheticValidation()
        authority = SyntheticPublicationAuthority({f.actor.id})
        service = LiveRc2Service(
            configurations,
            PostgresLiveContentRepository(f.scenario.dsn),
            evidence=evidence,
            transport=transport,
            validation=validation,
            publication_authority=authority,
            provider=SyntheticProviderGuard(),
        )
        service.register(f.asset, generation.id, f.actor, uuid4(), uuid4())
        yield LiveFixture(
            admission, service, generation, evidence, transport, validation, authority
        )
    finally:
        # Owned fixture only: populated production down MUST reject instead of deleting history.
        # This cleanup is confined by the inherited strict S1 target validator.
        with psycopg.connect(f.scenario.dsn) as c:
            for table in TABLES:
                c.execute(sql.SQL("DROP TABLE platform_content.{}").format(sql.Identifier(table)))
            for name in FUNCTIONS:
                c.execute(
                    sql.SQL("DROP FUNCTION platform_content.{}()").format(
                        sql.Identifier("guard_live_" + name)
                    )
                )


def test_real_catalog_capture_complete_publication_and_legacy_guards(live: LiveFixture) -> None:
    f = live
    qualification, completion = f.complete()
    assert completion.material.generation_id == f.generation.id
    assert f.state().state == "complete"
    assert not f.generation.published and not f.generation.runtime_eligible
    assert not f.base.service.preflight(
        f.asset, f.base.generation, f.actor, uuid4()
    ).execution_allowed
    key = uuid4()
    publication = f.service.publish(
        f.asset, f.generation.id, qualification.id, f.actor, uuid4(), key
    )
    restarted = LiveRc2Service(
        f.service.configurations,
        PostgresLiveContentRepository(f.repository.dsn),
        evidence=f.evidence,
        publication_authority=f.authority,
    )
    assert (
        restarted.publish(f.asset, f.generation.id, qualification.id, f.actor, uuid4(), key)
        == publication
    )
    assert (
        publication.sources == f.generation.sources
        and publication.completion == completion.reference()
    )
    assert len(f.transport.requests) == 3
    with psycopg.connect(f.repository.dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_content.live_publication").fetchone() == (
            1,
        )
        assert c.execute(
            "SELECT count(*) FROM platform_content.processing_admission WHERE execution_allowed"
        ).fetchone() == (0,)


def test_unavailable_issuer_never_qualifies_metadata_or_calls_transport(live: LiveFixture) -> None:
    f = live
    unavailable = LiveRc2Service(f.service.configurations, f.repository)
    with pytest.raises(ContentError, match="trusted_live_qualification_unavailable"):
        unavailable.issue_qualification(f.asset, f.generation.id, f.actor, uuid4())
    assert not f.transport.requests and f.state().state == "blocked"


@pytest.mark.parametrize("change", ["model", "reranker", "configuration", "expired"])
def test_current_exact_evidence_drift_rejects_before_queue(live: LiveFixture, change: str) -> None:
    f = live
    q = f.qualify()
    values = f.evidence.material.model_dump()
    if change == "model":
        values["embedding"]["model"] = reference()
    elif change == "reranker":
        values["reranker"] = {**synthetic_material().embedding.model_dump(), "dimensions": None}
    elif change == "configuration":
        values["configuration_digest"] = "0" * 64
    else:
        values["issued_at"] = values["issued_at"].replace(year=2025)
        values["expires_at"] = values["expires_at"].replace(year=2025)
    f.evidence.material = LiveQualificationMaterial.model_validate(values)
    with pytest.raises(ContentError):
        f.command("queue", q)
    assert f.state().state == "blocked" and not f.transport.requests


def test_lost_response_records_unknown_and_restart_never_resends(live: LiveFixture) -> None:
    f = live
    q = f.claim()
    f.transport.lost = True
    result = f.dispatch(q)
    assert result.disposition == "unknown" and f.state().state == "pending_verification"
    f.service.repository = PostgresLiveContentRepository(f.repository.dsn)
    with pytest.raises(ProcessingConflict, match="not_dispatchable"):
        f.dispatch(q)
    with pytest.raises(ProcessingConflict, match="retry_requires_verified_no_effect"):
        f.command("queue", q)
    assert len(f.transport.requests) == 1
    assert f.repository.operation_result(result.operation_id) == result


def test_concurrent_identical_dispatch_commits_one_intent_and_one_send(live: LiveFixture) -> None:
    f = live
    q = f.claim()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: f.dispatch(q), range(2)))
    assert len(f.transport.requests) == 1
    assert any(r is not None and r.disposition == "acknowledged" for r in results)
    assert f.state().state == "dispatching"


@pytest.mark.parametrize("revocation", ["qualification", "file", "cancel"])
def test_revocation_during_io_retains_intent_without_accepting_result(
    live: LiveFixture, revocation: str
) -> None:
    f = live
    q = f.claim()

    def action() -> None:
        if revocation == "qualification":
            f.repository.revoke(q.id, f.actor.id, uuid4(), "credential_revoked")
        elif revocation == "file":
            f.base.base.scenario.grant(
                tuple(
                    r
                    for r in f.base.base.scenario.rules
                    if not (r.resource_type == "file" and r.action == "read")
                )
            )
        else:
            f.command("cancel")

    f.transport.before_response = action
    with pytest.raises((ContentError, AccessDeniedError, ProcessingConflict)):
        f.dispatch(q)
    state = f.state()
    assert state.attempt_id is not None
    operation = f.repository.operation(state.intent_id, state.attempt_id, "create_dataset", None)
    assert operation is not None and f.repository.operation_result(operation.id) is None
    assert not f.repository.mappings(f.generation.id) and len(f.transport.requests) == 1


@pytest.mark.parametrize("failure", ["foreign", "revoked", "atomic"])
def test_completion_rechecks_proof_and_commits_no_half_transition(
    live: LiveFixture, failure: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = live
    q = f.pending()
    before = f.state()
    if failure == "foreign":
        f.validation.foreign_proof = True
    elif failure == "revoked":
        f.validation.before_completion = lambda: f.repository.revoke(
            q.id, f.actor.id, uuid4(), "model_revoked"
        )
    else:

        def reject(*args: object, **kwargs: object) -> None:
            raise RuntimeError("synthetic commit path failure")

        monkeypatch.setattr(f.repository, "save_completion", reject)
    with pytest.raises((ContentError, RuntimeError)):
        f.service.complete(f.asset, f.generation.id, q.id, f.actor, uuid4(), uuid4())
    assert f.state() == before
    with pytest.raises(ContentError, match="live_completion_unavailable"):
        f.repository.completion(f.generation.id)


def test_publisher_is_independent_of_ingestion_actor_and_requires_current_authority(
    live: LiveFixture,
) -> None:
    f = live
    original, _ = f.complete()
    secured = f.base.base.scenario.secured
    user = secured.identities.create_platform_user()
    role = secured.roles.create_role(
        code="only-content-reader", name="Synthetic read only publisher"
    )
    secured.roles.assign_user(role.id, user.id)
    from dataclasses import replace

    from agent_platform_api.authorization.domain import PermissionDomain

    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
            replace(r, id=uuid4(), role_id=role.id)
            for r in f.base.base.scenario.rules
            if r.action == "read" and r.resource_type in ("file", "knowledge_asset")
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    publisher = Subject(id=user.id, kind=SubjectKind.HUMAN)
    f.authority.allowed.add(user.id)
    with pytest.raises(AccessDeniedError):
        f.qualify(publisher)
    own = f.qualify(publisher, "publish")
    with pytest.raises(ContentError, match="live_qualification_changed"):
        f.service.publish(f.asset, f.generation.id, original.id, publisher, uuid4(), uuid4())
    f.validation.before_publication = lambda: f.authority.allowed.clear()
    with pytest.raises(AccessDeniedError):
        f.service.publish(f.asset, f.generation.id, own.id, publisher, uuid4(), uuid4())
    f.validation.before_publication = None
    f.authority.allowed.add(user.id)
    publication = f.service.publish(f.asset, f.generation.id, own.id, publisher, uuid4(), uuid4())
    assert publication.actor_id == user.id and publication.qualification == own.reference()


@pytest.mark.parametrize(
    "field", ["issued_at", "expires_at", "actor_id", "trace_id", "generation_id"]
)
def test_sql_rejects_missing_or_inconsistent_qualification_payload(
    live: LiveFixture, field: str
) -> None:
    f = live
    q = f.qualify()
    with pytest.raises(
        (psycopg.errors.CheckViolation, psycopg.errors.RaiseException),
        match="live_qualification|invalid live qualification",
    ):
        with psycopg.connect(f.repository.dsn) as c:
            row = (
                c.cursor(row_factory=psycopg.rows.dict_row)
                .execute(
                    "SELECT * FROM platform_content.live_qualification WHERE id=%s",
                    (q.id,),
                )
                .fetchone()
            )
            assert row is not None
            row["id"] = uuid4()
            payload = row["payload"]
            payload["id"] = str(row["id"])
            if field in ("issued_at", "expires_at", "generation_id"):
                del payload["material"][field]
            else:
                payload[field] = str(uuid4())
            event = uuid4()
            c.execute(
                "INSERT INTO platform_content.outbox(id,payload) "
                "SELECT %s,payload FROM platform_content.outbox WHERE id=%s",
                (event, row["event_id"]),
            )
            row["event_id"], row["payload"] = event, Jsonb(payload)
            columns = tuple(row)
            c.execute(
                sql.SQL("INSERT INTO platform_content.live_qualification ({}) VALUES ({})").format(
                    sql.SQL(",").join(map(sql.Identifier, columns)),
                    sql.SQL(",").join(sql.Placeholder() for _ in columns),
                ),
                tuple(row.values()),
            )
    assert f.repository.qualification(q.id) == q


def test_populated_down_and_receipt_mutation_reject_without_history_loss(live: LiveFixture) -> None:
    f = live
    q = f.qualify()
    for statement in (
        "UPDATE platform_content.live_qualification SET actor_id=actor_id",
        "DELETE FROM platform_content.live_qualification",
    ):
        with pytest.raises(psycopg.Error):
            with psycopg.connect(f.repository.dsn) as c:
                c.execute(statement)
    with pytest.raises(psycopg.Error, match="retained live rc2 evidence"):
        with psycopg.connect(f.repository.dsn) as c:
            c.execute((PROPOSAL_ROOT / "0079_content_live_rc2.down.sql").read_text())
    assert f.repository.qualification(q.id) == q


class SyntheticProcessCrash(BaseException):
    pass


def test_crash_after_committed_intent_has_no_resend_after_reconstruction(live: LiveFixture) -> None:
    f = live
    q = f.claim()

    def crash() -> None:
        raise SyntheticProcessCrash()

    f.transport.before_response = crash
    with pytest.raises(SyntheticProcessCrash):
        f.dispatch(q)
    f.service.repository = PostgresLiveContentRepository(f.repository.dsn)
    f.transport.before_response = None
    assert f.dispatch(q) is None
    assert len(f.transport.requests) == 1 and f.state().state == "dispatching"


def test_empty_migration_roundtrip_preserves_old_journal(live: LiveFixture) -> None:
    f = live
    before = f.state()
    with psycopg.connect(f.repository.dsn) as c:
        c.execute((PROPOSAL_ROOT / "0079_content_live_rc2.down.sql").read_text())
        c.execute((PROPOSAL_ROOT / "0079_content_live_rc2.up.sql").read_text())
    assert f.state() == before
    assert f.base.state().state == "blocked"


def copied_row(c: Any, table: str, where: str, identity: UUID) -> dict[str, Any]:
    # Test-only table/where literals selected by cases below, never external input.
    row = (
        c.cursor(row_factory=psycopg.rows.dict_row)
        .execute(
            sql.SQL("SELECT * FROM platform_content.{} WHERE {}=%s").format(
                sql.Identifier(table), sql.Identifier(where)
            ),
            (identity,),
        )
        .fetchone()
    )
    assert row is not None
    if "id" in row:
        row["id"] = uuid4()
        row["payload"]["id"] = str(row["id"])
    event = uuid4()
    c.execute(
        "INSERT INTO platform_content.outbox(id,payload) SELECT %s,payload "
        "FROM platform_content.outbox WHERE id=%s",
        (event, row["event_id"]),
    )
    row["event_id"] = event
    return row


def insert_copied_row(c: Any, table: str, row: dict[str, Any]) -> None:
    row["payload"] = Jsonb(row["payload"])
    c.execute(
        sql.SQL("INSERT INTO platform_content.{} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(",").join(map(sql.Identifier, row)),
            sql.SQL(",").join(sql.Placeholder() for _ in row),
        ),
        tuple(row.values()),
    )


@pytest.mark.parametrize("change", ["target", "generation", "fence", "qualification", "actor"])
def test_sql_operation_payload_correlation_rejects_before_duplicate_key(
    live: LiveFixture, change: str
) -> None:
    f = live
    q = f.claim()
    result = f.dispatch(q)
    with pytest.raises(
        (psycopg.errors.CheckViolation, psycopg.errors.RaiseException),
        match="live_operation|invalid live operation",
    ):
        with psycopg.connect(f.repository.dsn) as c:
            row = copied_row(c, "live_operation", "id", result.operation_id)
            if change == "qualification":
                row["payload"]["qualification"]["sha256"] = "0" * 64
            else:
                key = {
                    "target": "target_id",
                    "generation": "generation_id",
                    "fence": "fence",
                    "actor": "actor_id",
                }[change]
                row["payload"][key] = str(uuid4())
            insert_copied_row(c, "live_operation", row)
    assert len(f.transport.requests) == 1


@pytest.mark.parametrize("change", ["payload", "missing_dataset", "unexpected_document"])
def test_sql_result_cannot_mint_wrong_acknowledged_identity(live: LiveFixture, change: str) -> None:
    f = live
    q = f.claim()
    result = f.dispatch(q)
    with pytest.raises(
        (psycopg.errors.CheckViolation, psycopg.errors.RaiseException),
        match="live_operation_result|invalid live result",
    ):
        with psycopg.connect(f.repository.dsn) as c:
            row = copied_row(c, "live_operation_result", "operation_id", result.operation_id)
            if change == "payload":
                row["payload"]["dataset_id"] = "foreign"
            elif change == "missing_dataset":
                row["dataset_id"] = row["payload"]["dataset_id"] = None
            else:
                row["document_id"] = row["payload"]["document_id"] = "unexpected"
            insert_copied_row(c, "live_operation_result", row)
    assert f.repository.mappings(f.generation.id) == ()


@pytest.mark.parametrize("change", ["generation", "fence", "actor", "qualification"])
def test_sql_completion_rejects_foreign_or_missing_payload_fields(
    live: LiveFixture, change: str
) -> None:
    f = live
    _, completion = f.complete()
    with pytest.raises(
        (psycopg.errors.CheckViolation, psycopg.errors.RaiseException),
        match="live_completion|invalid live completion",
    ):
        with psycopg.connect(f.repository.dsn) as c:
            row = copied_row(c, "live_completion", "id", completion.id)
            if change == "actor":
                del row["payload"]["actor_id"]
            elif change == "qualification":
                row["payload"]["material"]["qualification"]["sha256"] = "0" * 64
            else:
                row["payload"]["material"][
                    "generation_id" if change == "generation" else "fence"
                ] = str(uuid4())
            insert_copied_row(c, "live_completion", row)
    assert f.repository.completion(f.generation.id) == completion


@pytest.mark.parametrize(
    "change", ["asset", "generation", "sources", "qualification", "validation"]
)
def test_sql_publication_requires_exact_completed_generation_and_source_set(
    live: LiveFixture, change: str
) -> None:
    f = live
    q, _ = f.complete()
    publication = f.service.publish(f.asset, f.generation.id, q.id, f.actor, uuid4(), uuid4())
    with pytest.raises(
        (psycopg.errors.CheckViolation, psycopg.errors.RaiseException),
        match="live_publication|invalid live publication",
    ):
        with psycopg.connect(f.repository.dsn) as c:
            row = copied_row(c, "live_publication", "id", publication.id)
            if change in ("asset", "generation"):
                row["payload"][change + "_id"] = str(uuid4())
            elif change == "sources":
                row["payload"]["sources"] = []
            elif change == "qualification":
                row["payload"]["qualification"]["sha256"] = "0" * 64
            else:
                row["payload"]["validation"]["source_digest"] = "0" * 64
            insert_copied_row(c, "live_publication", row)
    assert (
        f.repository.publication_receipt(f.asset, f.actor.id, publication.command_key)
        == publication
    )


def test_missing_provider_guard_cannot_send_even_with_qualified_engine_references(live):
    from agent_platform_api.content.live_provider import UnavailableLiveProvider

    q = live.claim()
    live.service.provider = UnavailableLiveProvider()
    with pytest.raises(ContentError, match="content_provider_execution_unavailable"):
        live.dispatch(q)
    assert live.transport.requests == []
    assert (
        live.repository.operation(
            live.state().intent_id, live.state().attempt_id, "create_dataset", None
        )
        is None
    )


def test_provider_guard_revoked_during_completion_never_commits_complete(live):
    from agent_platform_api.content.live_provider import UnavailableLiveProvider

    q = live.pending()
    live.validation.before_completion = lambda: setattr(
        live.service, "provider", UnavailableLiveProvider()
    )
    with pytest.raises(ContentError, match="content_provider_execution_unavailable"):
        live.service.complete(live.asset, live.generation.id, q.id, live.actor, uuid4(), uuid4())
    assert live.state().state == "pending_verification"
    with pytest.raises(ContentError, match="live_completion_unavailable"):
        live.repository.completion(live.generation.id)
