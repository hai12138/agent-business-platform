"""G browser composition on real owned PG/current authority; all engine/model IO synthetic."""

import json
import sys
import threading
import time
import traceback
from collections.abc import Iterator
from dataclasses import dataclass, field
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from test_access_http import access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_admission_postgres import admission as admission
from test_content_configuration_postgres import configured as configured
from test_content_http import scenario as scenario
from test_content_live_rc2 import response
from test_content_live_rc2_postgres import live as live
from test_content_provider_broker import SyntheticTransport
from test_content_provider_workload_issuer_postgres import Prepared
from test_content_provider_workload_issuer_postgres import prepared as prepared
from test_content_publication_g_postgres import FUNCTIONS, PROPOSAL, TABLES

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import Blueprint, Metadata, Requirement, ResourceKind
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.live_commands import LiveCommandService
from agent_platform_api.content.live_contracts import RetrieveLive
from agent_platform_api.content.live_publication_domain import (
    PreparePublication,
    ProcessLive,
    PublicationReceipt,
    PublishReport,
    QuoteConfirmation,
    RetrieveBudgeted,
    VerifyProcess,
)
from agent_platform_api.content.live_service import LiveRc2Service
from agent_platform_api.content.live_v2_service import LiveV2Service
from agent_platform_api.content.live_validation import LiveExactTextValidator
from agent_platform_api.content_provider.authority import PlatformSecretResolver
from agent_platform_api.content_provider.domain import canonical
from agent_platform_api.content_provider.g_domain import (
    OwnerBudgetConfirmation,
    WorkloadIncarnation,
)
from agent_platform_api.content_provider.g_issuer import GExecutionGuard, GQualifiedEvidence
from agent_platform_api.content_provider.g_service import GWorkloadBroker
from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.content_live_publication_repository import (
    PostgresPublicationRepository,
)

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@dataclass
class BrowserFixture:
    prepared: Prepared
    service: LiveV2Service
    provider: SyntheticTransport
    broker: GWorkloadBroker
    requests: list = field(default_factory=list)
    lose_parse: bool = False
    source: bytes = b"synthetic query"
    filename: str = "source.txt"
    extraction: str = "synthetic query"
    readback_override: str | None = None
    mapped: bool = False

    @property
    def actor(self):
        return self.prepared.live.actor

    @property
    def generation(self):
        return self.prepared.generation

    def execute(self, body):
        app = self.prepared.live.base.base.scenario.secured.app
        path = f"/v1/knowledge-assets/{self.generation.asset_id}/live-v2"
        status, result = access_request(
            app, "POST", path + "/commands", body.model_dump(mode="json"), bearer("reader-token")
        )
        assert status == 202, result
        started = time.monotonic()
        deadline = started + 60
        next_sample = started + 2
        while time.monotonic() < deadline:
            if time.monotonic() >= next_sample:
                frames = sys._current_frames()
                for worker in threading.enumerate():
                    if worker.name == "explicit-content-publication" and worker.ident in frames:
                        print(
                            "G3 worker frames",
                            round(time.monotonic() - started, 2),
                            [
                                (f.filename.rsplit("/", 1)[-1], f.lineno, f.name)
                                for f in traceback.extract_stack(frames[worker.ident])
                            ],
                            flush=True,
                        )
                next_sample = time.monotonic() + 5
            status, result = access_request(
                app,
                "GET",
                path + "/command-receipts/" + str(body.idempotency_key),
                headers=bearer("reader-token"),
            )
            assert status == 200, result
            value = PublicationReceipt.model_validate(result)
            if value.status in ("completed", "blocked") or value.diagnostic_code is not None:
                print(
                    "G3 terminal receipt",
                    body.operation,
                    value.status,
                    round(time.monotonic() - started, 2),
                    flush=True,
                )
                return value
            time.sleep(0.02)
        stacks = []
        frames = sys._current_frames()
        for worker in threading.enumerate():
            if worker.name == "explicit-content-publication" and worker.ident in frames:
                stacks.append(
                    [
                        (f.filename.rsplit("/", 1)[-1], f.lineno, f.name)
                        for f in traceback.extract_stack(frames[worker.ident])
                    ]
                )
        pytest.fail(f"explicit command did not produce a durable receipt; worker frames={stacks}")

    def process(self):
        key = uuid4()
        app = self.prepared.live.base.base.scenario.secured.app
        status, data = access_request(
            app,
            "POST",
            f"/v1/knowledge-assets/{self.generation.asset_id}/live-v2/process-budget-offer",
            {
                "generation_id": str(self.generation.id),
                "expected_revision": self.generation.source_revision,
                "idempotency_key": str(key),
            },
            bearer("reader-token"),
        )
        assert status == 200, data

        return ProcessLive(
            operation="process",
            generation_id=self.generation.id,
            expected_revision=self.generation.source_revision,
            idempotency_key=key,
            budget=OwnerBudgetConfirmation(
                **data["offer"]["bounds"], offer_digest=data["offer_digest"]
            ),
        )

    def verify(self):
        return VerifyProcess(
            operation="verify_process",
            generation_id=self.generation.id,
            expected_revision=self.generation.source_revision,
            idempotency_key=uuid4(),
        )

    def send(self, request, qualification):
        self.requests.append(request)
        binding = self.prepared.binding
        if request.path.endswith("/documents"):
            assert self.source in request.body
            return response([{"id": "document", "dataset_id": "dataset"}])
        if request.path == "/api/v1/datasets":
            assert json.loads(request.body)["embedding_model"] == binding.dataset_tenant_model_ref
            return response({"id": "dataset"})
        if request.path.endswith("/chunks"):
            if self.mapped:
                with psycopg.connect(self.service.repository.dsn) as c:
                    manifest = c.execute(
                        "SELECT payload FROM platform_content_provider.g_manifest "
                        "WHERE payload->>'generation_id'=%s "
                        "AND payload->>'purpose'='document_embedding'",
                        (str(self.generation.id),),
                    ).fetchone()[0]
                assert manifest["profile"] == "rc2-source-manifest/2"
                assert len(manifest["mapped_sources"]) == 1
                assert manifest["mapped_sources"][0]["mapping"]["source_bytes"] == len(self.source)
            for text in (self.filename, self.extraction):
                self.broker.execute(
                    self.prepared.token,
                    self.broker.workloads.exact(
                        WorkloadIncarnation, binding.incarnation
                    ).engine_instance,
                    canonical({"model": binding.wire_model, "input": [text]}),
                    uuid4(),
                )
            if self.lose_parse:
                raise TimeoutError("synthetic parse acknowledgement lost")
            return response(None)
        if "/chunks?" in request.path:
            return response(
                {
                    "total": 1,
                    "chunks": [
                        {
                            "chunk_id": "chunk",
                            "content_with_weight": self.readback_override or self.extraction,
                            "available": True,
                        }
                    ],
                    "doc": {
                        "id": "document",
                        "dataset_id": "dataset",
                        "chunk_method": "general",
                        "pipeline_id": None,
                        "ingestion_status": "COMPLETED",
                        "status": "1",
                        "chunk_count": 1,
                    },
                }
            )
        assert request.path == "/api/v1/retrieval"
        query = json.loads(request.body)["question"]
        self.broker.execute(
            self.prepared.token,
            self.broker.workloads.exact(WorkloadIncarnation, binding.incarnation).engine_instance,
            canonical({"model": binding.wire_model, "input": [query]}),
            uuid4(),
        )
        return response(
            {
                "chunks": [
                    {
                        "id": "chunk",
                        "dataset_id": "dataset",
                        "document_id": "document",
                        "content": self.extraction,
                    }
                ]
            }
        )


@pytest.fixture
def browser(prepared: Prepared) -> Iterator[BrowserFixture]:
    prepared.add_ceiling("document_embedding")
    parent = prepared.live.base.base.scenario
    parent.rules = (
        *parent.rules,
        *(
            PermissionPolicy(
                uuid4(),
                parent.role,
                PermissionDomain.PLATFORM,
                action,
                resource,
                DecisionEffect.ALLOW,
                environment=(
                    "TEST" if resource == "knowledge_asset" else parent.secured.access.environment
                ),
            )
            for resource, action in (
                ("knowledge_asset", "publish"),
                ("business_definition", "read"),
            )
        ),
    )
    parent.grant(parent.rules)
    dsn = prepared.issuer.repository.dsn
    business = BusinessMigrationRunner(dsn)
    business.up()
    with psycopg.connect(dsn) as c:
        c.execute((PROPOSAL / "content_publication_g.up.sql").read_text())
    try:
        repository = PostgresPublicationRepository(dsn)
        transport = SyntheticTransport()
        broker = GWorkloadBroker(
            prepared.issuer.repository,
            authority=prepared.issuer,
            credentials=PlatformSecretResolver(prepared.issuer.credentials),
            transport=transport,
        )
        live = LiveRc2Service(
            prepared.issuer.configurations,
            repository,
            evidence=GQualifiedEvidence(prepared.issuer),
            provider=GExecutionGuard(broker),
        )
        validation = LiveExactTextValidator(live, broker, repository)
        live.validation = validation
        service = LiveV2Service(
            LiveCommandService(live, repository), repository, validation, issuer=prepared.issuer
        )
        value = BrowserFixture(prepared, service, transport, broker)
        live.transport = value
        parent.secured.app.state.content_live_v2_service = service
        yield value
    finally:
        # Drain explicit test workers before owned fixture DDL; no signals or force killing.
        for worker in threading.enumerate():
            if worker.name == "explicit-content-publication":
                worker.join(timeout=30)
        with psycopg.connect(dsn) as c:
            c.execute("DROP TRIGGER guard_g_release_atomic ON platform_content.live_publication")
            for table in TABLES:
                c.execute(
                    sql.SQL("DROP TABLE platform_content.{} CASCADE").format(sql.Identifier(table))
                )
            for function in FUNCTIONS:
                c.execute(
                    sql.SQL("DROP FUNCTION platform_content.{}()").format(sql.Identifier(function))
                )
        business.down()


def test_real_current_g_composition_process_verify_publish_and_budgeted_query(browser):
    f = browser
    app = f.prepared.live.base.base.scenario.secured.app
    path = f"/v1/knowledge-assets/{f.generation.asset_id}/live-v2/capabilities"
    status, caps = access_request(app, "GET", path, headers=bearer("reader-token"))
    assert status == 200 and caps["generation_id"] == str(f.generation.id), caps
    assert caps["processing_state"] is None and caps["process_allowed"] is True
    processed = f.execute(f.process())
    assert processed.status == "completed", processed
    assert processed.result.processing.processing_state == "pending_verification"
    assert processed.result.processing.completion_id is None
    assert f.provider.calls == 2
    status, caps = access_request(app, "GET", path, headers=bearer("reader-token"))
    assert status == 200 and caps["processing_state"] == "pending_verification", caps
    assert caps["verify_process_allowed"] is True and caps["process_allowed"] is False
    completed = f.execute(f.verify())
    assert completed.status == "completed", completed
    assert completed.result.processing.completion_id is not None and f.provider.calls == 2
    status, caps = access_request(app, "GET", path, headers=bearer("reader-token"))
    assert status == 200 and caps["processing_state"] == "complete", caps
    assert caps["prepare_publication_allowed"] is True
    requirement = uuid4()
    business = PostgresBusinessRepository(f.service.repository.dsn).create(
        Blueprint(
            metadata=Metadata(name="Browser path", purpose="Synthetic G3 acceptance"),
            requirements=(
                Requirement(
                    id=requirement,
                    kind=ResourceKind.KNOWLEDGE,
                    description="Exact synthetic source",
                    confirmed=True,
                ),
            ),
        ),
        f.actor.id,
        uuid4(),
    )
    prepared = f.execute(
        PreparePublication(
            operation="prepare_publication",
            generation_id=f.generation.id,
            expected_revision=f.generation.source_revision,
            business_id=business.id,
            business_revision=1,
            requirement_ids=(requirement,),
            idempotency_key=uuid4(),
        )
    )
    assert prepared.status == "completed", prepared
    report = prepared.result.report
    released = f.execute(
        PublishReport(
            operation="publish",
            generation_id=f.generation.id,
            expected_revision=f.generation.source_revision,
            report_id=report.id,
            report_digest=report.digest,
            confirmations=(
                QuoteConfirmation(
                    requirement_id=requirement, quote_ids=(report.quotes[0].id,), confirmed=True
                ),
            ),
            idempotency_key=uuid4(),
        )
    )
    assert released.status == "completed", released
    assert f.service.content.repository.published_coverage(f.generation.asset_id, 2) == (
        "Exact synthetic source",
    )
    body = RetrieveLive(
        operation="retrieve",
        generation_id=f.generation.id,
        query="Who handles request",
        limit=3,
        idempotency_key=uuid4(),
    )
    from agent_platform_api.content_provider.g_domain import BudgetOffer

    status, offered = access_request(
        app,
        "POST",
        path.removesuffix("/capabilities") + "/budget-offer",
        body.model_dump(mode="json", exclude={"operation"}),
        bearer("reader-token"),
    )
    assert status == 200, offered
    offer = BudgetOffer.model_validate(offered["offer"])
    assert offered["offer_digest"] == offer.digest()
    result = f.execute(
        RetrieveBudgeted(
            **body.model_dump(),
            budget=OwnerBudgetConfirmation(
                **offer.bounds.model_dump(), offer_digest=offer.digest()
            ),
        )
    )
    assert result.status == "completed", result
    assert result.result.retrieval.passages[0].text == "synthetic query"
    assert f.provider.calls == 3
    assert (
        f.execute(
            RetrieveBudgeted(
                **body.model_dump(),
                budget=OwnerBudgetConfirmation(
                    **offer.bounds.model_dump(), offer_digest=offer.digest()
                ),
            )
        )
        == result
    )
    assert f.provider.calls == 3


def test_lost_parse_ack_retains_cross_protocol_lock_and_never_resends(browser):
    f = browser
    f.lose_parse = True
    body = f.process()
    result = f.execute(body)
    assert result.status == "pending_verification" and result.result is None
    count = len(f.requests)
    f.service.execute(result.id)
    assert len(f.requests) == count and f.provider.calls == 2
    with pytest.raises(ContentError, match="pending_command"):
        f.service.accept(f.generation.asset_id, f.verify(), f.actor, uuid4())
    with pytest.raises(ContentError, match="pending_command"):
        f.service.commands.accept(
            f.generation.asset_id,
            RetrieveLive(
                operation="retrieve",
                generation_id=f.generation.id,
                query="Who handles request",
                limit=3,
                idempotency_key=uuid4(),
            ),
            f.actor,
            uuid4(),
        )


def test_process_budget_http_offer_is_readonly_and_confirmation_is_exact(browser):
    f = browser
    app = f.prepared.live.base.base.scenario.secured.app
    path = f"/v1/knowledge-assets/{f.generation.asset_id}/live-v2"
    payload = {
        "generation_id": str(f.generation.id),
        "expected_revision": 2,
        "idempotency_key": str(uuid4()),
    }
    status, body = access_request(
        app, "POST", path + "/process-budget-offer", payload, bearer("reader-token")
    )
    assert status == 200, body
    with psycopg.connect(f.service.repository.dsn) as c:
        assert (
            c.execute("SELECT count(*) FROM platform_content_provider.g_consent").fetchone()[0] == 0
        )
        assert (
            c.execute("SELECT count(*) FROM platform_content.live_publication_command").fetchone()[
                0
            ]
            == 0
        )
    invalid = payload | {
        "operation": "process",
        "budget": body["offer"]["bounds"] | {"offer_digest": "0" * 64},
    }
    assert (
        access_request(app, "POST", path + "/commands", invalid, bearer("reader-token"))[0] == 409
    )
    assert f.provider.calls == 0 and f.requests == []


H_SOURCE = "# 报修知识\n\n提交后由设备管理员处理。\n".encode()
H_EXTRACTED = "# 报修知识\n提交后由设备管理员处理。"
H_PREPARED = {"source": H_SOURCE, "media_type": "text/markdown", "mapped": True}


def use_mapped_source(f: BrowserFixture, *, qualified: bool = True) -> None:
    f.source, f.filename, f.extraction, f.mapped = H_SOURCE, "source.md", H_EXTRACTED, qualified


@pytest.mark.parametrize("prepared", [H_PREPARED], indirect=True)
def test_h_mapped_original_report_and_human_publication_follow_predispatch_manifest(browser):
    f = browser
    use_mapped_source(f)
    assert f.execute(f.process()).status == "completed"
    assert f.execute(f.verify()).status == "completed"
    original = f.service.repository.source_validation(
        f.generation.id,
        f.service.repository.completion(f.generation.id).material.attempt_id,
        f.service.repository.completion(f.generation.id).material.fence,
    )
    assert len(original.fidelity) == len(original.mapped_sources) == 1
    assert original.fidelity[0].kind == "mapped_markdown"
    assert original.fidelity[0].original_bytes == len(H_SOURCE)
    assert original.fidelity[0].extracted_bytes == len(H_SOURCE) - 2
    assert original.quotes[0].text.encode() == H_SOURCE
    assert original.fidelity[0].mapping_digest == original.mapped_sources[0].mapping.digest()
    requirement = uuid4()
    business = PostgresBusinessRepository(f.service.repository.dsn).create(
        Blueprint(
            metadata=Metadata(name="Mapped original", purpose="Synthetic H"),
            requirements=(
                Requirement(
                    id=requirement,
                    kind=ResourceKind.KNOWLEDGE,
                    description="Original mapped coverage",
                    confirmed=True,
                ),
            ),
        ),
        f.actor.id,
        uuid4(),
    )
    prepared = f.execute(
        PreparePublication(
            operation="prepare_publication",
            generation_id=f.generation.id,
            expected_revision=2,
            business_id=business.id,
            business_revision=1,
            requirement_ids=(requirement,),
            idempotency_key=uuid4(),
        )
    )
    assert prepared.status == "completed"
    report = prepared.result.report
    assert report.fidelity == original.fidelity
    assert report.quotes[0].text.encode() == H_SOURCE
    published = f.execute(
        PublishReport(
            operation="publish",
            generation_id=f.generation.id,
            expected_revision=2,
            report_id=report.id,
            report_digest=report.digest,
            confirmations=(
                QuoteConfirmation(
                    requirement_id=requirement, quote_ids=(report.quotes[0].id,), confirmed=True
                ),
            ),
            idempotency_key=uuid4(),
        )
    )
    assert published.status == "completed" and f.provider.calls == 2
    assert f.service.content.repository.published_coverage(f.generation.asset_id, 2) == (
        "Original mapped coverage",
    )


@pytest.mark.parametrize("prepared", [H_PREPARED | {"mapped": False}], indirect=True)
def test_h_markdown_media_without_specific_qualification_stays_exact_and_rejects(browser):
    f = browser
    use_mapped_source(f, qualified=False)
    assert f.execute(f.process()).status == "completed"
    result = f.execute(f.verify())
    assert result.status == "blocked" and f.provider.calls == 2
    assert f.service.repository.current_publication(f.generation.asset_id, 2) is None
    with pytest.raises(ContentError, match="live_completion_unavailable"):
        f.service.repository.completion(f.generation.id)


@pytest.mark.parametrize("prepared", [H_PREPARED], indirect=True)
def test_h_unexpected_readback_rejects_then_explicit_same_path_verify_has_no_new_spend(browser):
    f = browser
    use_mapped_source(f)
    assert f.execute(f.process()).status == "completed"
    f.readback_override = H_EXTRACTED + "额外内容"
    rejected = f.execute(f.verify())
    assert rejected.status == "blocked" and f.provider.calls == 2
    assert f.service.repository.current_publication(f.generation.asset_id, 2) is None
    f.readback_override = None
    accepted = f.execute(f.verify())
    assert accepted.status == "completed" and f.provider.calls == 2
    assert accepted.result.processing.processing_state == "complete"


@pytest.mark.parametrize("prepared", [H_PREPARED], indirect=True)
def test_h_sql_cannot_downgrade_or_forge_retained_mapping_validation(browser):
    import copy

    from psycopg.types.json import Jsonb

    f = browser
    use_mapped_source(f)
    assert f.execute(f.process()).status == "completed"
    assert f.execute(f.verify()).status == "completed"
    with psycopg.connect(f.service.repository.dsn) as c:
        original = c.execute(
            "SELECT payload FROM platform_content.live_source_validation"
        ).fetchone()[0]
    for mutation, error in (
        ("exact", "mapped manifest cannot become exact fidelity"),
        ("digest", "mapped digest mismatch"),
        ("transform", "mapped declaration was not retained before dispatch"),
    ):
        value = copy.deepcopy(original)
        identity = uuid4()
        value["id"] = str(identity)
        if mutation == "exact":
            value["fidelity"] = [
                {"source_id": value["fidelity"][0]["source_id"], "kind": "exact_bytes"}
            ]
            value["mapped_sources"] = []
        elif mutation == "digest":
            value["fidelity"][0]["mapping_digest"] = "0" * 64
        else:
            value["mapped_sources"][0]["mapping"]["transform"]["id"] = str(uuid4())
        # Deliberately bypass Pydantic. Each rejection must come from its precise DB guard,
        # before duplicate immutable parent/event constraints could mask a missing check.
        with pytest.raises(psycopg.errors.RaiseException, match=error):
            with psycopg.connect(f.service.repository.dsn) as c:
                c.execute(
                    "INSERT INTO platform_content.live_source_validation "
                    "(id,generation_id,actor_id,attempt_id,fence,digest,payload,event_id) "
                    "SELECT %s,generation_id,actor_id,attempt_id,fence,digest,%s,event_id "
                    "FROM platform_content.live_source_validation LIMIT 1",
                    (identity, Jsonb(value)),
                )
    with psycopg.connect(f.service.repository.dsn) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_content.live_source_validation"
        ).fetchone() == (1,)
    assert f.provider.calls == 2


@pytest.mark.parametrize("prepared", [H_PREPARED], indirect=True)
def test_h_concrete_reader_preserves_producer_and_independent_publisher_authority(browser):
    from dataclasses import replace

    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.authorization.errors import AccessDeniedError

    f = browser
    use_mapped_source(f)
    assert f.execute(f.process()).status == "completed"
    assert f.execute(f.verify()).status == "completed"
    producer = f.actor
    scenario = f.prepared.live.base.base.scenario
    secured = scenario.secured
    user = secured.identities.create_platform_user()
    role = secured.roles.create_role(code="h-publisher", name="Independent mapped publisher")
    secured.roles.assign_user(role.id, user.id)
    rules = tuple(
        replace(rule, id=uuid4(), role_id=role.id)
        for rule in scenario.rules
        if rule.action == "read"
        or (rule.resource_type == "knowledge_asset" and rule.action == "publish")
    )
    assert not any(rule.action in ("ingest", "use", "retrieve") for rule in rules)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        rules,
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    publisher = Subject(id=user.id, kind=SubjectKind.HUMAN)
    with pytest.raises(AccessDeniedError):
        f.service.live._authorize(f.generation.asset_id, f.generation.id, publisher, uuid4())
    requirement = uuid4()
    business = PostgresBusinessRepository(f.service.repository.dsn).create(
        Blueprint(
            metadata=Metadata(name="Independent H", purpose="Original producer proof"),
            requirements=(
                Requirement(
                    id=requirement,
                    kind=ResourceKind.KNOWLEDGE,
                    description="Independent original coverage",
                    confirmed=True,
                ),
            ),
        ),
        producer.id,
        uuid4(),
    )
    body = PreparePublication(
        operation="prepare_publication",
        generation_id=f.generation.id,
        expected_revision=2,
        business_id=business.id,
        business_revision=1,
        requirement_ids=(requirement,),
        idempotency_key=uuid4(),
    )
    accepted = f.service.accept(f.generation.asset_id, body, publisher, uuid4())
    f.service.execute(accepted.id)
    completed = f.service.receipt(f.generation.asset_id, body.idempotency_key, publisher, uuid4())
    assert completed.status == "completed"
    report = completed.result.report
    assert (
        report.fidelity[0].kind == "mapped_markdown" and report.quotes[0].text.encode() == H_SOURCE
    )
    publish = PublishReport(
        operation="publish",
        generation_id=f.generation.id,
        expected_revision=2,
        report_id=report.id,
        report_digest=report.digest,
        confirmations=(
            QuoteConfirmation(
                requirement_id=requirement, quote_ids=(report.quotes[0].id,), confirmed=True
            ),
        ),
        idempotency_key=uuid4(),
    )
    accepted = f.service.accept(f.generation.asset_id, publish, publisher, uuid4())
    f.service.execute(accepted.id)
    released = f.service.receipt(f.generation.asset_id, publish.idempotency_key, publisher, uuid4())
    assert released.status == "completed" and f.provider.calls == 2
    completion = f.service.repository.completion(f.generation.id)
    measured = f.service.repository.source_validation(
        f.generation.id, completion.material.attempt_id, completion.material.fence
    )
    assert measured.actor_id == completion.actor_id == producer.id
    assert (
        f.service.repository.current_publication(f.generation.asset_id, 2).actor_id == publisher.id
    )
    assert report.fidelity == measured.fidelity
