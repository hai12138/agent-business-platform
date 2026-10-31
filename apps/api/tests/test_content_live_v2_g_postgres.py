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
            assert b"synthetic query" in request.body
            return response([{"id": "document", "dataset_id": "dataset"}])
        if request.path == "/api/v1/datasets":
            assert json.loads(request.body)["embedding_model"] == binding.dataset_tenant_model_ref
            return response({"id": "dataset"})
        if request.path.endswith("/chunks"):
            for text in ("source.txt", "synthetic query"):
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
                            "content_with_weight": "synthetic query",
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
                        "content": "synthetic query",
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
