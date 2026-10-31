"""Owned PostgreSQL/current HTTP; external live proofs and engine transport are synthetic."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_admission_postgres import admission as admission
from test_content_configuration_postgres import configured as configured
from test_content_http import scenario as scenario
from test_content_live_rc2 import response
from test_content_live_rc2_postgres import LiveFixture
from test_content_live_rc2_postgres import live as live

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.live_commands import LiveCommandService
from agent_platform_api.content.live_contracts import (
    LiveCommandReceipt,
    PublicationResult,
    PublishLive,
    RetrievalResult,
    RetrieveLive,
)
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireRequest
from agent_platform_api.persistence.content_live_command_repository import (
    PostgresLiveCommandRepository,
)

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@dataclass
class Commands:
    live: LiveFixture
    service: LiveCommandService

    def retrieve(self) -> RetrieveLive:
        return RetrieveLive(
            operation="retrieve",
            generation_id=self.live.generation.id,
            query="synthetic exact query",
            limit=3,
            idempotency_key=uuid4(),
        )

    def publish(self) -> PublishLive:
        return PublishLive(
            operation="publish",
            generation_id=self.live.generation.id,
            expected_revision=1,
            confirmed=True,
            idempotency_key=uuid4(),
        )

    def accept(self, body=None) -> LiveCommandReceipt:
        return self.service.accept(
            self.live.asset, body or self.retrieve(), self.live.actor, uuid4()
        )

    def receipt(self, receipt: LiveCommandReceipt) -> LiveCommandReceipt:
        return self.service.receipt(
            self.live.asset, receipt.idempotency_key, self.live.actor, uuid4()
        )

    def deny(self, resource: str, action: str) -> None:
        scenario = self.live.base.base.scenario
        scenario.grant(
            tuple(r for r in scenario.rules if (r.resource_type, r.action) != (resource, action))
        )


@pytest.fixture
def commands(live: LiveFixture) -> Commands:
    scenario = live.base.base.scenario
    scenario.rules = (
        *scenario.rules,
        *(
            PermissionPolicy(
                uuid4(),
                scenario.role,
                PermissionDomain.PLATFORM,
                action,
                "knowledge_asset",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("retrieve", "publish")
        ),
    )
    scenario.grant(scenario.rules)
    return Commands(
        live, LiveCommandService(live.service, PostgresLiveCommandRepository(live.repository.dsn))
    )


def engine_result(
    commands: Commands, monkeypatch: pytest.MonkeyPatch, *, hits: bool = True, after=None
) -> list[Rc2WireRequest]:
    sent = []

    def send(request, qualification):
        from agent_platform_api.persistence.connection import require_standalone_dispatch

        require_standalone_dispatch()
        sent.append(request)
        if after:
            after()
        return response(
            {
                "chunks": [
                    {
                        "id": "chunk",
                        "dataset_id": "dataset",
                        "document_id": "document",
                        "content": "original source text\n中文",
                    }
                ]
                if hits
                else []
            }
        )

    monkeypatch.setattr(commands.live.service.transport, "send", send)
    return sent


def test_exact_retrieval_committed_once_and_restart_readback(commands, monkeypatch):
    f = commands
    f.live.complete()
    sent = engine_result(f, monkeypatch)
    accepted = f.accept()
    assert accepted.status == "accepted" and not sent
    f.service.execute(accepted.id)
    f.service.execute(accepted.id)
    result = f.receipt(accepted)
    assert result.status == "completed" and isinstance(result.result, RetrievalResult)
    assert result.result.retrieval.passages[0].text == "original source text\n中文"
    assert len(sent) == 1
    body = json.loads(sent[0].body)
    assert body["document_ids"] == ["document"] and body["dataset_ids"] == ["dataset"]
    assert not body["include_knowledge_compilation"]
    public = result.model_dump_json()
    assert "synthetic exact query" not in public and "dataset" not in public
    rebuilt = LiveCommandService(
        f.live.service, PostgresLiveCommandRepository(f.live.repository.dsn)
    )
    assert rebuilt.receipt(f.live.asset, accepted.idempotency_key, f.live.actor, uuid4()) == result


@pytest.mark.parametrize("action", ["retrieve", "publish"])
def test_read_ingest_do_not_grant_d1(commands, action):
    f = commands
    f.deny("knowledge_asset", action)
    with pytest.raises(AccessDeniedError):
        f.accept(f.retrieve() if action == "retrieve" else f.publish())
    assert not f.live.transport.requests


@pytest.mark.parametrize("operation", ["retrieve", "publish"])
def test_new_action_does_not_replace_asset_read(commands, operation):
    f = commands
    f.deny("knowledge_asset", "read")
    with pytest.raises(AccessDeniedError):
        f.accept(f.retrieve() if operation == "retrieve" else f.publish())
    assert not f.live.transport.requests


def test_source_intersection_empty_is_local_without_qualification(commands):
    f = commands
    f.deny("file", "read")
    accepted = f.accept()
    f.service.execute(accepted.id)
    result = f.receipt(accepted)
    assert result.status == "completed" and isinstance(result.result, RetrievalResult)
    assert result.result.retrieval.passages == ()
    assert not f.live.transport.requests
    assert f.service.repository.command_record(accepted.id).qualification_id is None


@pytest.mark.parametrize("hits", [True, False])
def test_source_revoked_during_io_withholds_even_empty_response(commands, monkeypatch, hits):
    f = commands
    f.live.complete()
    sent = engine_result(f, monkeypatch, hits=hits, after=lambda: f.deny("file", "read"))
    accepted = f.accept()
    f.service.execute(accepted.id)
    result = f.receipt(accepted)
    assert result.status == "blocked" and result.result is None
    assert result.diagnostic_code == "live_evidence_changed" and len(sent) == 1


def test_model_evidence_revoked_after_result_hides_cached_result(commands, monkeypatch):
    f = commands
    f.live.complete()
    sent = engine_result(f, monkeypatch)
    accepted = f.accept()
    f.service.execute(accepted.id)
    assert f.receipt(accepted).status == "completed"
    monkeypatch.setattr(
        f.live.evidence,
        "read",
        lambda *args: (_ for _ in ()).throw(ContentError("trusted_live_qualification_unavailable")),
    )
    with pytest.raises(ContentError):
        f.receipt(accepted)
    assert len(sent) == 1


def test_actor_key_is_private_changed_payload_conflicts(commands):
    f = commands
    f.deny("file", "read")
    body = f.retrieve()
    accepted = f.accept(body)
    assert f.accept(body) == accepted
    with pytest.raises(ContentError, match="idempotency"):
        f.accept(body.model_copy(update={"query": "changed"}))
    foreign = Subject(id=f.live.base.base.scenario.secured.admin_id, kind=SubjectKind.HUMAN)
    with pytest.raises((AccessDeniedError, ContentError)):
        f.service.receipt(f.live.asset, body.idempotency_key, foreign, uuid4())
    with pytest.raises(ContentError, match="not_found"):
        f.service.receipt(f.live.asset, uuid4(), f.live.actor, uuid4())
    assert not f.live.transport.requests


def test_concurrent_workers_only_one_engine_send(commands, monkeypatch):
    f = commands
    f.live.complete()
    sent = engine_result(f, monkeypatch)
    accepted = f.accept()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(f.service.execute, [accepted.id, accepted.id]))
    assert len(sent) == 1 and f.receipt(accepted).status == "completed"


def test_lost_response_remains_unknown_never_resends(commands, monkeypatch):
    f = commands
    f.live.complete()
    sent = []

    def lost(*args):
        sent.append(1)
        raise TimeoutError("private provider error not public")

    monkeypatch.setattr(f.live.transport, "send", lost)
    accepted = f.accept()
    f.service.execute(accepted.id)
    f.service.execute(accepted.id)
    result = f.receipt(accepted)
    assert len(sent) == 1 and result.status == "pending_verification"
    assert result.diagnostic_code == "live_dispatch_unknown" and result.result is None
    assert "private" not in result.model_dump_json()


def test_committed_claim_without_result_is_unknown_and_never_resends(commands):
    f = commands
    f.deny("file", "read")
    accepted = f.accept()
    value = f.service.repository.command_record(accepted.id)
    assert f.service.repository.claim(value)
    f.service.execute(accepted.id)
    assert f.receipt(accepted).status == "pending_verification"
    assert not f.live.transport.requests


def test_rolled_back_command_launch_cannot_dispatch(commands):
    f = commands
    f.deny("file", "read")
    scheduled = []
    with pytest.raises(RuntimeError, match="rollback"):
        with f.live.service.content.repository.transaction():
            accepted = f.accept()
            f.service.launch(accepted.id, start=scheduled.append)
            raise RuntimeError("rollback")
    scheduled[0]()
    with pytest.raises(ContentError, match="not_found"):
        f.service.repository.command_record(accepted.id)
    assert not f.live.transport.requests


def test_publication_is_atomic_with_result_and_refresh_fact(commands):
    f = commands
    f.live.complete()
    accepted = f.accept(f.publish())
    f.service.execute(accepted.id)
    result = f.receipt(accepted)
    assert result.status == "completed" and isinstance(result.result, PublicationResult)
    cap = f.service.capabilities(f.live.asset, f.live.actor, uuid4())
    assert cap.current_publication == result.result.publication
    assert not cap.publish_allowed and cap.retrieve_allowed
    assert f.accept(f.service.repository.command_record(accepted.id).body) == result


def test_publication_revoked_during_validation_has_no_release(commands):
    f = commands
    f.live.complete()
    f.live.validation.before_publication = lambda: f.deny("knowledge_asset", "publish")
    accepted = f.accept(f.publish())
    f.service.execute(accepted.id)
    with pytest.raises(AccessDeniedError):
        f.receipt(accepted)
    result = f.service.repository.outcome(accepted.id)
    assert result.status == "blocked" and result.diagnostic_code == "live_authority_changed"
    assert f.service.repository.current_publication(f.live.asset, 1) is None


def test_publication_result_write_failure_rolls_back_release(commands, monkeypatch):
    f = commands
    f.live.complete()
    accepted = f.accept(f.publish())
    original = f.service.repository.save_outcome

    def reject_completed(value, receipt):
        if receipt.status == "completed":
            raise RuntimeError("synthetic result write failure")
        original(value, receipt)

    monkeypatch.setattr(f.service.repository, "save_outcome", reject_completed)
    f.service.execute(accepted.id)
    assert f.service.repository.current_publication(f.live.asset, 1) is None
    assert f.receipt(accepted).status == "pending_verification"


def test_legacy_revision_collision_arriving_during_validation_is_preserved(commands):
    f = commands
    f.live.complete()
    with psycopg.connect(f.live.repository.dsn) as c:
        c.execute("CREATE TABLE platform_content.publication(asset_id uuid,revision integer)")
    try:

        def legacy_publish():
            with psycopg.connect(f.live.repository.dsn) as c:
                c.execute("INSERT INTO platform_content.publication VALUES (%s,1)", (f.live.asset,))

        f.live.validation.before_publication = legacy_publish
        accepted = f.accept(f.publish())
        f.service.execute(accepted.id)
        assert f.receipt(accepted).status == "blocked"
        assert f.service.repository.current_publication(f.live.asset, 1) is None
        with psycopg.connect(f.live.repository.dsn) as c:
            assert c.execute("SELECT count(*) FROM platform_content.publication").fetchone() == (1,)
        assert (
            "live_legacy_revision_conflict"
            in f.service.capabilities(f.live.asset, f.live.actor, uuid4()).blockers
        )
    finally:
        with psycopg.connect(f.live.repository.dsn) as c:
            c.execute("DROP TABLE platform_content.publication")


def test_real_http_accept_readback_and_default_unavailable(commands, monkeypatch):
    f = commands
    app = f.live.base.base.scenario.secured.app
    root = f"/v1/knowledge-assets/{f.live.asset}"

    def request(method, suffix, body=None, token="reader-token"):
        return access_request(app, method, root + suffix, body, bearer(token))

    code, cap = request("GET", "/live-capabilities")
    assert code == 200 and cap["blockers"] == ["live_unconfigured"]
    assert request("POST", "/live-commands", f.retrieve().model_dump(mode="json"))[0] == 503
    app.state.content_live_service = f.service
    f.deny("file", "read")
    scheduled = []
    monkeypatch.setattr(f.service, "launch", scheduled.append)
    body = f.retrieve()
    code, accepted = request("POST", "/live-commands", body.model_dump(mode="json"))
    assert code == 202 and accepted["status"] == "accepted" and scheduled == [UUID(accepted["id"])]
    f.service.execute(scheduled[0])
    code, result = request("GET", f"/live-command-receipts/{body.idempotency_key}")
    assert code == 200 and result["status"] == "completed"
    assert result["result"]["retrieval"]["passages"] == []
    assert request("GET", f"/live-command-receipts/{uuid4()}")[0] == 404
    assert request("GET", "/live-capabilities", token="invalid")[0] == 401


@pytest.mark.parametrize(
    "extra",
    [{"qualification_id": str(uuid4())}, {"limit": True}, {"query": " "}, {"operation": "rerank"}],
)
def test_http_closed_body_rejects_without_command(commands, extra):
    f = commands
    app = f.live.base.base.scenario.secured.app
    app.state.content_live_service = f.service
    body = f.retrieve().model_dump(mode="json") | extra
    code, result = access_request(
        app,
        "POST",
        f"/v1/knowledge-assets/{f.live.asset}/live-commands",
        body,
        bearer("reader-token"),
    )
    assert code == 422 and result == {"code": "invalid_content_input"}
    with psycopg.connect(f.live.repository.dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_content.live_command").fetchone() == (0,)
    assert not f.live.transport.requests


@pytest.mark.parametrize(
    "change",
    [
        {"id": str(uuid4())},
        {"generation_id": str(uuid4())},
        {"operation": "publish"},
        {"schema_version": "invented"},
        {"status": "accepted"},
        {"engine_id": "private"},
        {
            "result": {
                "retrieval": {
                    "generation_id": str(uuid4()),
                    "passages": [],
                    "published": False,
                    "runtime_eligible": False,
                }
            }
        },
        {"diagnostic_code": "raw provider secret"},
    ],
)
def test_direct_sql_result_cannot_forge_closed_receipt(commands, change):
    from psycopg.types.json import Jsonb

    f = commands
    f.deny("file", "read")
    accepted = f.accept()
    value = f.service.repository.command_record(accepted.id)
    assert f.service.repository.claim(value)
    payload = (
        accepted.model_dump(mode="json")
        | {
            "status": "completed",
            "result": {
                "retrieval": {
                    "generation_id": str(f.live.generation.id),
                    "passages": [],
                    "published": False,
                    "runtime_eligible": False,
                }
            },
        }
        | change
    )
    with pytest.raises(psycopg.Error):
        with f.live.service.content.repository.transaction():
            event = f.service.repository.content.event(
                "knowledge_live.command_result", f.live.asset, f.live.actor.id, uuid4()
            )
            from agent_platform_api.persistence.connection import platform_connection

            with platform_connection(f.live.repository.dsn) as c:
                c.execute(
                    "INSERT INTO platform_content.live_command_result(command_id,payload,event_id) "
                    "VALUES(%s,%s,%s)",
                    (accepted.id, Jsonb(payload), event),
                )
    assert f.service.repository.outcome(accepted.id) is None
    assert f.receipt(accepted).status == "pending_verification"
    assert not f.live.transport.requests


def test_service_identity_cannot_use_d1(commands):
    f = commands
    subject = Subject(id=f.live.actor.id, kind=SubjectKind.SERVICE)
    with pytest.raises(AccessDeniedError):
        f.service.accept(f.live.asset, f.retrieve(), subject, uuid4())
    assert not f.live.transport.requests


def test_formal_release_is_visible_to_original_agent_reader_and_catalog_without_ddl(commands):
    from agent_platform_api.business.domain import ResourceKind, ResourceReference
    from agent_platform_api.content.published_knowledge import PlatformPublishedKnowledge
    from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog

    f = commands
    f.live.complete()
    accepted = f.accept(f.publish())
    f.service.execute(accepted.id)
    assert f.receipt(accepted).status == "completed"
    catalog = PostgresModelingResourceCatalog(f.live.repository.dsn)
    reference = ResourceReference(resource_id=f.live.asset, version="1")
    value = catalog.get_version(ResourceKind.KNOWLEDGE, f.live.asset, "1")
    assert value is not None and value.published and value.usable and value.coverage == ()
    assert catalog.get(ResourceKind.KNOWLEDGE, f.live.asset) == value
    assert value in catalog.search(ResourceKind.KNOWLEDGE, value.name)
    reader = PlatformPublishedKnowledge(f.live.service.content)
    source = reader.read(reference, subject=f.live.actor, trace_id=uuid4())
    assert source.reference == reference and source.coverage == ()
    assert source.sources[0].text.encode() == f.live.service.content.repository.read_bytes(
        f.live.generation.sources[0].file_id
    )
    with psycopg.connect(f.live.repository.dsn) as c:
        assert c.execute("SELECT to_regclass('platform_content.publication')").fetchone() == (None,)
    f.deny("file", "read")
    with pytest.raises(AccessDeniedError):
        reader.read(reference, subject=f.live.actor, trace_id=uuid4())


def test_conflicting_publication_origins_are_not_silently_reinterpreted(commands):
    from agent_platform_api.business.domain import ResourceKind
    from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog

    f = commands
    f.live.complete()
    accepted = f.accept(f.publish())
    f.service.execute(accepted.id)
    with psycopg.connect(f.live.repository.dsn) as c:
        c.execute(
            "CREATE TABLE platform_content.publication"
            "(asset_id uuid,revision integer,coverage jsonb)"
        )
        c.execute(
            "INSERT INTO platform_content.publication VALUES(%s,1,'[\"legacy coverage\"]')",
            (f.live.asset,),
        )
    try:
        catalog = PostgresModelingResourceCatalog(f.live.repository.dsn)
        assert catalog.get_version(ResourceKind.KNOWLEDGE, f.live.asset, "1") is None
        assert catalog.get(ResourceKind.KNOWLEDGE, f.live.asset) is None
        assert f.live.service.content.repository.published_coverage(f.live.asset, 1) is None
        assert f.service.repository.current_publication(f.live.asset, 1) is not None
    finally:
        with psycopg.connect(f.live.repository.dsn) as c:
            c.execute("DROP TABLE platform_content.publication")


def test_missing_provider_query_isolation_disables_capability_and_rejects_before_command(commands):
    from agent_platform_api.content.live_provider import UnavailableLiveProvider

    f = commands
    f.live.complete()
    f.live.service.provider = UnavailableLiveProvider()
    cap = f.service.capabilities(f.live.asset, f.live.actor, uuid4())
    assert cap.retrieve_allowed is False
    assert "live_qualification_unavailable" in cap.blockers
    body = f.retrieve()
    with pytest.raises(ContentError, match="content_provider_execution_unavailable"):
        f.accept(body)
    assert (
        f.service.repository.command_by_key(f.live.asset, f.live.actor.id, body.idempotency_key)
        is None
    )


def test_provider_guard_lost_after_retrieval_blocks_output_including_empty_hits(commands):
    from agent_platform_api.content.live_provider import UnavailableLiveProvider

    f = commands
    f.live.complete()
    f.live.transport.send = lambda wire, qualification: response({"chunks": []})
    receipt = f.accept()
    original = f.live.service.codec.decode_retrieval

    def revoke(request, mappings, reply):
        result = original(request, mappings, reply)
        f.live.service.provider = UnavailableLiveProvider()
        return result

    f.live.service.codec.decode_retrieval = revoke
    f.service.execute(receipt.id)
    result = f.service.repository.outcome(receipt.id)
    assert result.status == "blocked" and result.result is None
    assert result.diagnostic_code == "live_evidence_changed"
