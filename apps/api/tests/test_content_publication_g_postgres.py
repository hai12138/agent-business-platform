"""Owned G3 publication tests: real PG/grants/source bytes, synthetic engine/provider IO."""

from collections.abc import Iterator
from dataclasses import dataclass
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.types.json import Jsonb
from test_access_http import access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_admission_postgres import admission as admission
from test_content_configuration_postgres import configured as configured
from test_content_http import scenario as scenario
from test_content_live_commands_postgres import Commands
from test_content_live_commands_postgres import commands as commands
from test_content_live_rc2 import response
from test_content_live_rc2_postgres import live as live
from test_content_provider_broker import Fixture
from test_content_provider_broker_postgres import PROPOSAL
from test_content_provider_broker_postgres import pg as pg

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint, Metadata, Requirement, ResourceKind
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.live_publication import LivePublicationService
from agent_platform_api.content.live_publication_domain import (
    PreparePublication,
    PublishReport,
    QuoteConfirmation,
)
from agent_platform_api.content.live_validation import LiveExactTextValidator
from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.content_live_publication_repository import (
    PostgresPublicationRepository,
)

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]
TABLES = (
    "live_publication_result",
    "live_coverage_acceptance",
    "live_validation_report",
    "live_publication_claim",
    "live_publication_command",
    "live_source_validation",
)
FUNCTIONS = (
    "guard_g_command_result",
    "guard_g_publication_command",
    "guard_g_acceptance",
    "guard_g_report",
    "guard_g_source_validation",
    "guard_g_release_atomic",
)


@dataclass
class PublicationFixture:
    commands: Commands
    provider: Fixture
    service: LivePublicationService
    business: UUID
    requirement: UUID

    def prepare(self) -> PreparePublication:
        return PreparePublication(
            operation="prepare_publication",
            generation_id=self.commands.live.generation.id,
            expected_revision=1,
            business_id=self.business,
            business_revision=1,
            requirement_ids=(self.requirement,),
            idempotency_key=uuid4(),
        )

    def execute(self, body):
        f = self.commands.live
        receipt = self.service.accept(f.asset, body, f.actor, uuid4())
        self.service.execute(receipt.id)
        return self.service.receipt(f.asset, body.idempotency_key, f.actor, uuid4())

    def report(self):
        receipt = self.execute(self.prepare())
        assert receipt.status == "completed", receipt
        return receipt.result.report

    def publish(self, report):
        return PublishReport(
            operation="publish",
            generation_id=report.generation_id,
            expected_revision=1,
            report_id=report.id,
            report_digest=report.digest,
            confirmations=(
                QuoteConfirmation(
                    requirement_id=self.requirement,
                    quote_ids=(report.quotes[0].id,),
                    confirmed=True,
                ),
            ),
            idempotency_key=uuid4(),
        )


@pytest.fixture
def publication(
    commands: Commands, pg: Fixture, monkeypatch: pytest.MonkeyPatch
) -> Iterator[PublicationFixture]:
    f = commands.live
    runner = BusinessMigrationRunner(f.repository.dsn)
    runner.up()
    with psycopg.connect(f.repository.dsn) as c:
        c.execute((PROPOSAL / "content_publication_g.up.sql").read_text())
    try:
        scenario = f.base.base.scenario
        scenario.rules = (
            *scenario.rules,
            PermissionPolicy(
                uuid4(),
                scenario.role,
                PermissionDomain.PLATFORM,
                "read",
                "business_definition",
                DecisionEffect.ALLOW,
            ),
        )
        scenario.grant(scenario.rules)
        requirement = uuid4()
        business = PostgresBusinessRepository(f.repository.dsn).create(
            Blueprint(
                metadata=Metadata(
                    name="Measured source business", purpose="Synthetic publication coverage"
                ),
                requirements=(
                    Requirement(
                        id=requirement,
                        kind=ResourceKind.KNOWLEDGE,
                        description="Who handles the submitted request?",
                        confirmed=True,
                    ),
                ),
            ),
            f.actor.id,
            uuid4(),
        )
        pg.execute()
        with psycopg.connect(f.repository.dsn) as c:
            row = c.execute(
                "SELECT qualification_id FROM platform_content.live_processing_admission "
                "WHERE target_id=%s AND state_revision=%s",
                (f.state().intent_id, f.state().state_revision),
            ).fetchone()
        assert row is not None
        qualification = f.repository.qualification(row[0])
        for operation in ("create_dataset", "upload_source", "parse_documents"):
            f.dispatch(qualification, operation)
        original = f.transport.send

        def send(request, qualification):
            if "/chunks?" not in request.path:
                return original(request, qualification)
            text = f.service.content.repository.read_bytes(f.generation.sources[0].file_id).decode(
                "utf-8"
            )
            return response(
                {
                    "total": 1,
                    "chunks": [
                        {"chunk_id": "chunk", "content_with_weight": text, "available": True}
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

        monkeypatch.setattr(f.transport, "send", send)
        repository = PostgresPublicationRepository(f.repository.dsn)
        validator = LiveExactTextValidator(f.service, pg.service, repository)
        f.service.validation = validator
        f.service.complete(f.asset, f.generation.id, qualification.id, f.actor, uuid4(), uuid4())
        service = LivePublicationService(commands.service, repository, validator)
        scenario.secured.app.state.content_live_v2_service = service
        yield PublicationFixture(commands, pg, service, business.id, requirement)
    finally:
        with psycopg.connect(f.repository.dsn) as c:
            c.execute("DROP TRIGGER guard_g_release_atomic ON platform_content.live_publication")
            for table in TABLES:
                c.execute(sql.SQL("DROP TABLE platform_content.{}").format(sql.Identifier(table)))
            for name in FUNCTIONS:
                c.execute(
                    sql.SQL("DROP FUNCTION platform_content.{}()").format(sql.Identifier(name))
                )
        runner.down()


def test_real_fidelity_report_confirmation_and_readiness_projection(publication):
    f = publication
    report = f.report()
    source = f.commands.live.generation.sources[0]
    assert report.quotes[0].text.encode() == f.service.content.repository.read_bytes(source.file_id)
    assert report.quotes[0].start_byte == 0 and report.quotes[0].end_byte == len(
        report.quotes[0].text.encode()
    )
    assert f.service.content.repository.published_coverage(report.asset_id, 1) is None
    result = f.execute(f.publish(report))
    assert result.status == "completed", result
    assert result.result.publication.report_digest == report.digest
    assert f.service.content.repository.published_coverage(report.asset_id, 1) == (
        report.requirements[0].description,
    )
    resource = PostgresModelingResourceCatalog(f.service.repository.dsn).get_version(
        ResourceKind.KNOWLEDGE, report.asset_id, "1"
    )
    assert (
        resource is not None
        and resource.published
        and resource.coverage == (report.requirements[0].description,)
    )
    f.service = LivePublicationService(
        f.commands.service,
        PostgresPublicationRepository(f.service.repository.dsn),
        f.service.validation,
    )
    assert (
        f.service.receipt(report.asset_id, result.idempotency_key, f.commands.live.actor, uuid4())
        == result
    )
    assert f.provider.transport.calls == 1


@pytest.mark.parametrize("change", ["digest", "quote", "requirement", "revision"])
def test_forged_or_stale_confirmation_denies_without_publication(publication, change):
    f = publication
    report = f.report()
    body = f.publish(report)
    if change == "digest":
        body = body.model_copy(update={"report_digest": "f" * 64})
    elif change == "revision":
        body = body.model_copy(update={"expected_revision": 2})
    else:
        confirmation = body.confirmations[0].model_copy(
            update={"quote_ids": ("f" * 64,)} if change == "quote" else {"requirement_id": uuid4()}
        )
        body = body.model_copy(update={"confirmations": (confirmation,)})
    with pytest.raises(ContentError):
        f.service.accept(report.asset_id, body, f.commands.live.actor, uuid4())
    assert f.service.repository.current_publication(report.asset_id, 1) is None


def test_current_business_revision_rechecked_before_publish(publication):
    f = publication
    report = f.report()
    repository = PostgresBusinessRepository(f.service.repository.dsn)
    current = repository.get(f.business)
    repository.save(f.business, 1, current.blueprint, f.commands.live.actor.id, uuid4())
    with pytest.raises(ContentError, match="business_requirements_changed"):
        f.service.accept(report.asset_id, f.publish(report), f.commands.live.actor, uuid4())
    assert f.service.repository.current_publication(report.asset_id, 1) is None


@pytest.mark.parametrize(
    "resource,action",
    [("file", "read"), ("knowledge_asset", "publish"), ("business_definition", "read")],
)
def test_current_permission_revocation_denies_report_read_and_publish(
    publication, resource, action
):
    f = publication
    report = f.report()
    f.commands.deny(resource, action)
    with pytest.raises(AccessDeniedError):
        f.service.accept(report.asset_id, f.publish(report), f.commands.live.actor, uuid4())


def test_unknown_cross_protocol_lock_and_same_key_receipt(publication):
    f = publication
    body = f.prepare()
    live = f.commands.live
    first = f.service.accept(live.asset, body, live.actor, uuid4())
    assert f.service.accept(live.asset, body, live.actor, uuid4()) == first
    with pytest.raises(ContentError, match="pending_command"):
        f.commands.accept()
    with pytest.raises(ContentError, match="pending_command"):
        f.service.accept(live.asset, f.prepare(), live.actor, uuid4())
    assert (
        f.service.receipt(live.asset, body.idempotency_key, live.actor, uuid4()).status
        == "accepted"
    )
    f.service.execute(first.id)
    assert (
        f.service.receipt(live.asset, body.idempotency_key, live.actor, uuid4()).status
        == "completed"
    )


@pytest.mark.parametrize("operation", ["prepare_publication", "publish"])
def test_completed_query_key_cannot_be_reused_for_publication_http(
    publication, monkeypatch, operation
):
    from test_content_live_commands_postgres import engine_result

    f = publication
    live = f.commands.live
    body = f.prepare() if operation == "prepare_publication" else f.publish(f.report())
    sent = engine_result(f.commands, monkeypatch)
    query = f.commands.retrieve()
    accepted = f.commands.accept(query)
    f.commands.service.execute(accepted.id)
    completed = f.commands.receipt(accepted)
    assert completed.status == "completed" and len(sent) == 1
    body = body.model_copy(update={"idempotency_key": query.idempotency_key})
    status, result = access_request(
        live.base.base.scenario.secured.app,
        "POST",
        f"/v1/knowledge-assets/{live.asset}/live-v2/commands",
        body.model_dump(mode="json"),
        bearer("reader-token"),
    )
    assert status == 409 and result["code"] == "live_command_idempotency_conflict"
    assert f.service.repository.publication_command_by_key(
        live.asset, live.actor.id, query.idempotency_key
    ) is None
    assert f.commands.accept(query) == completed
    assert f.commands.receipt(accepted) == completed and len(sent) == 1


def test_completed_publication_key_cannot_be_reused_for_v1_query_http(publication):
    f = publication
    live = f.commands.live
    body = f.prepare()
    completed = f.execute(body)
    assert completed.status == "completed"
    app = live.base.base.scenario.secured.app
    app.state.content_live_service = f.commands.service
    query = f.commands.retrieve().model_copy(update={"idempotency_key": body.idempotency_key})
    status, result = access_request(
        app,
        "POST",
        f"/v1/knowledge-assets/{live.asset}/live-commands",
        query.model_dump(mode="json"),
        bearer("reader-token"),
    )
    assert status == 409 and result["code"] == "live_command_idempotency_conflict"
    assert (
        f.service.repository.command_by_key(live.asset, live.actor.id, body.idempotency_key) is None
    )
    assert f.service.accept(live.asset, body, live.actor, uuid4()) == completed
    assert f.service.receipt(live.asset, body.idempotency_key, live.actor, uuid4()) == completed


def test_report_prepare_http_closed_shape_and_current_options(publication):
    f = publication
    app = f.commands.live.base.base.scenario.secured.app
    path = f"/v1/knowledge-assets/{f.commands.live.asset}/live-v2"
    status, body = access_request(
        app, "GET", path + "/publication-requirements", headers=bearer("reader-token")
    )
    assert status == 200 and body["items"][0]["business_id"] == str(f.business)

    async def duplicate_query(scope, receive, send):
        # The shared access_request helper has no query support: keep ASGI path and
        # query_string separate, as a real HTTP server does.
        await app(dict(scope, query_string=b"limit=1&limit=2"), receive, send)

    assert (
        access_request(
            duplicate_query,
            "GET",
            path + "/publication-requirements",
            headers=bearer("reader-token"),
        )[0]
        == 422
    )
    request = {**f.prepare().model_dump(mode="json"), "coverage": ["forged"]}
    assert (
        access_request(app, "POST", path + "/commands", request, bearer("reader-token"))[0] == 422
    )


def test_nonempty_downgrade_refuses_atomically(publication):
    f = publication
    f.report()
    with pytest.raises(psycopg.Error, match="retained G"):
        with psycopg.connect(f.service.repository.dsn) as c:
            c.execute((PROPOSAL / "content_publication_g.down.sql").read_text())
    with psycopg.connect(f.service.repository.dsn) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_content.live_source_validation"
        ).fetchone() == (1,)
        assert c.execute(
            "SELECT count(*) FROM platform_content.live_validation_report"
        ).fetchone() == (1,)


def test_independent_publisher_reads_original_processor_facts_without_ingest(publication):
    from dataclasses import replace

    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.content.live_service import CurrentPublicationAuthority

    f = publication
    live = f.commands.live
    secured = live.base.base.scenario.secured
    user = secured.identities.create_platform_user()
    role = secured.roles.create_role(code="g3-publisher", name="Independent explicit publisher")
    secured.roles.assign_user(role.id, user.id)
    rules = tuple(
        replace(r, id=uuid4(), role_id=role.id)
        for r in live.base.base.scenario.rules
        if r.action == "read" or (r.resource_type == "knowledge_asset" and r.action == "publish")
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        rules,
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    actor = Subject(id=user.id, kind=SubjectKind.HUMAN)
    live.service.publication_authority = CurrentPublicationAuthority(live.service.content)
    with pytest.raises(AccessDeniedError):
        live.service._authorize(live.asset, live.generation.id, actor, uuid4())
    body = f.prepare()
    receipt = f.service.accept(live.asset, body, actor, uuid4())
    f.service.execute(receipt.id)
    report = f.service.receipt(live.asset, body.idempotency_key, actor, uuid4()).result.report
    publish = f.publish(report)
    receipt = f.service.accept(live.asset, publish, actor, uuid4())
    f.service.execute(receipt.id)
    released = f.service.receipt(live.asset, publish.idempotency_key, actor, uuid4())
    assert released.status == "completed"
    assert f.service.repository.current_publication(live.asset, 1).actor_id == actor.id
    completion = f.service.repository.completion(live.generation.id)
    assert completion.actor_id == live.actor.id
    assert f.provider.transport.calls == 1


def test_publication_and_acceptance_rollback_together(publication, monkeypatch):
    f = publication
    report = f.report()
    body = f.publish(report)
    receipt = f.service.accept(report.asset_id, body, f.commands.live.actor, uuid4())

    def fail(*args):
        raise RuntimeError("synthetic crash after publication insert")

    monkeypatch.setattr(f.service.repository, "save_acceptance", fail)
    f.service.execute(receipt.id)
    assert f.service.repository.current_publication(report.asset_id, 1) is None
    with psycopg.connect(f.service.repository.dsn) as c:
        assert (
            c.execute("SELECT count(*) FROM platform_content.live_coverage_acceptance").fetchone()[
                0
            ]
            == 0
        )
    assert f.service.repository.publication_outcome(receipt.id).status == "pending_verification"
    with pytest.raises(ContentError, match="pending_command"):
        f.service.accept(report.asset_id, f.publish(report), f.commands.live.actor, uuid4())


@pytest.mark.parametrize(
    "mutation",
    [
        "foreign_quote",
        "duplicate_quote",
        "text",
        "provider_missing",
        "provider_duplicate",
        "provider_foreign",
        "fidelity_missing",
        "fidelity_duplicate",
        "fidelity_foreign",
        "fidelity_unknown",
        "fidelity_exact_extra",
        "declaration_without_mapped_fidelity",
    ],
)
def test_direct_sql_rejects_forged_source_or_provider_evidence(publication, mutation):
    import copy

    f = publication
    with psycopg.connect(f.service.repository.dsn) as c:
        original = c.execute(
            "SELECT payload FROM platform_content.live_source_validation"
        ).fetchone()[0]
    value = copy.deepcopy(original)
    identity = uuid4()
    value["id"] = str(identity)
    if mutation == "foreign_quote":
        value["quotes"].append(value["quotes"][0] | {"source_id": str(uuid4()), "id": "f" * 64})
    elif mutation == "duplicate_quote":
        value["quotes"].append(value["quotes"][0])
    elif mutation == "text":
        value["quotes"][0]["text"] = "forged original"
    elif mutation == "provider_missing":
        value["provider_completions"] = []
    elif mutation == "provider_duplicate":
        value["provider_completions"].append(value["provider_completions"][0])
    elif mutation == "provider_foreign":
        value["provider_completions"][0]["id"] = str(uuid4())
    elif mutation == "fidelity_missing":
        del value["fidelity"]
    elif mutation == "fidelity_duplicate":
        value["fidelity"].append(value["fidelity"][0])
    elif mutation == "fidelity_foreign":
        value["fidelity"][0]["source_id"] = str(uuid4())
    elif mutation == "fidelity_unknown":
        value["fidelity"][0]["kind"] = "approximate"
    elif mutation == "fidelity_exact_extra":
        value["fidelity"][0]["policy"] = "rc2-md-heading-paragraph-map/1"
    else:
        value["mapped_sources"] = [{"source_id": value["fidelity"][0]["source_id"]}]
    with pytest.raises(psycopg.Error) as captured:
        with psycopg.connect(f.service.repository.dsn) as c:
            c.execute(
                "INSERT INTO platform_content.live_source_validation "
                "(id,generation_id,actor_id,attempt_id,fence,digest,payload,event_id) "
                "SELECT %s,generation_id,actor_id,attempt_id,fence,digest,%s,event_id "
                "FROM platform_content.live_source_validation LIMIT 1",
                (identity, Jsonb(value)),
            )
    assert not isinstance(captured.value, psycopg.errors.UniqueViolation)


def test_direct_sql_report_cannot_repeat_one_selected_requirement(publication):
    import copy

    f = publication
    repository = PostgresBusinessRepository(f.service.repository.dsn)
    current = repository.get(f.business)
    second = uuid4()
    repository.save(
        f.business,
        1,
        current.blueprint.model_copy(
            update={
                "requirements": (
                    *current.blueprint.requirements,
                    Requirement(
                        id=second,
                        kind=ResourceKind.KNOWLEDGE,
                        description="Second exact requirement",
                        confirmed=True,
                    ),
                )
            }
        ),
        f.commands.live.actor.id,
        uuid4(),
    )
    body = f.prepare().model_copy(
        update={"business_revision": 2, "requirement_ids": (f.requirement, second)}
    )
    receipt = f.execute(body)
    assert receipt.status == "completed"
    with psycopg.connect(f.service.repository.dsn) as c:
        original = c.execute(
            "SELECT payload FROM platform_content.live_validation_report"
        ).fetchone()[0]
    value = copy.deepcopy(original)
    identity = uuid4()
    value["report"]["id"] = str(identity)
    value["report"]["requirements"][1] = value["report"]["requirements"][0]
    with pytest.raises(psycopg.errors.RaiseException, match="invalid publication report"):
        with psycopg.connect(f.service.repository.dsn) as c:
            c.execute(
                "INSERT INTO platform_content.live_validation_report "
                "(id,command_id,asset_id,generation_id,source_revision,actor_id,business_id,business_revision,"
                "validation_id,completion_id,qualification_id,digest,payload,event_id) "
                "SELECT %s,command_id,asset_id,generation_id,source_revision,actor_id,"
                "business_id,business_revision,"
                "validation_id,completion_id,qualification_id,digest,%s,event_id "
                "FROM platform_content.live_validation_report LIMIT 1",
                (identity, Jsonb(value)),
            )


def test_application_rechecks_exact_provider_completion_reference_digest(publication):
    f = publication
    live = f.commands.live
    completion = f.service.repository.completion(live.generation.id)
    measured = f.service.repository.source_validation(
        live.generation.id, completion.material.attempt_id, completion.material.fence
    )
    altered = measured.model_copy(
        update={
            "provider_completions": (
                measured.provider_completions[0].model_copy(update={"sha256": "0" * 64}),
                *measured.provider_completions[1:],
            )
        }
    )
    qualification = f.service.repository.qualification(measured.qualification.id)
    with pytest.raises(ContentError, match="live_provider_completion_changed"):
        f.service.validation.current(live.generation, qualification, live.actor, uuid4(), altered)
    assert f.service.repository.current_publication(live.asset, 1) is None
