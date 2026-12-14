"""Offline composition/checkpoint checks with synthetic stores; not rc2 admission evidence."""

import socket
import ssl
from contextlib import nullcontext
from contextvars import Context
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS
from typing import Literal, cast
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from test_content_live_rc2 import reference, synthetic_material

from agent_platform_api.content.configuration import (
    ConfiguredGeneration,
    LocalKnowledgeConfiguration,
)
from agent_platform_api.content.domain import ContentError, SourceRecord, digest
from agent_platform_api.content.live_commands import LiveCommandService
from agent_platform_api.content.live_composition import _Execution, compose_live_rc2
from agent_platform_api.content.live_contracts import LiveCommandRecord, RetrieveLive
from agent_platform_api.content.live_domain import (
    EngineMapping,
    LiveOperation,
    LiveQualification,
    OperationResult,
)
from agent_platform_api.content.live_publication_domain import (
    ProcessLive,
    PublicationCommand,
    VerifyProcess,
)
from agent_platform_api.content.live_v2_service import LiveV2Service
from agent_platform_api.content.processing import ProcessingState
from agent_platform_api.content_provider.g_domain import (
    OwnerBudgetConfirmation,
    OwnerConsent,
    QualifiedBinding,
)
from agent_platform_api.content_provider.g_issuer import GExecutionGuard, GQualifiedEvidence
from agent_platform_api.content_provider.transport import GatewayEmbeddingTransport
from agent_platform_api.knowledge_engine import rc2_transport
from agent_platform_api.knowledge_engine.domain import (
    EngineRequest,
    KnowledgeEngineError,
    KnowledgeGeneration,
    KnowledgeSource,
)
from agent_platform_api.knowledge_engine.rc2_readback import Rc2ReadbackCodec
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2HttpsTransport, LocalRc2Target


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(*args: object, **kwargs: object) -> None:
        pytest.fail("offline composition attempted network")

    monkeypatch.setattr(socket, "socket", reject)


@pytest.fixture
def fixture(monkeypatch: pytest.MonkeyPatch) -> NS:
    material = synthetic_material()
    now = datetime.now(UTC)
    actor, trace, key = uuid4(), uuid4(), uuid4()
    qualification = LiveQualification(
        id=uuid4(), material=material, actor_id=actor, trace_id=trace, created_at=now
    )
    source = SourceRecord(
        id=uuid4(), file_id=uuid4(), sha256="a" * 64, label="Synthetic", position=0
    )
    config = LocalKnowledgeConfiguration(
        id=uuid4(),
        revision=1,
        environment="TEST",
        engine=material.profile.reference(),
        processing=material.processing,
        embedding=material.embedding.model,
        egress=material.egress,
    )
    record = ConfiguredGeneration(
        id=material.generation_id,
        asset_id=material.asset_id,
        source_revision=1,
        sources=(source,),
        source_digest=material.source_digest,
        configuration=config,
        configuration_digest=material.configuration_digest,
        actor_id=actor,
        trace_id=trace,
        idempotency_key=uuid4(),
        request_digest="b" * 64,
        event_id=uuid4(),
        created_at=now,
    )
    budget = OwnerBudgetConfirmation(
        max_requests=5,
        max_input_bytes=1024,
        max_tokens=2048,
        max_cost_minor=10,
        request_max_tokens=1024,
        expires_at=now + timedelta(minutes=4),
        offer_digest="c" * 64,
    )
    body = ProcessLive(
        operation="process",
        generation_id=record.id,
        expected_revision=1,
        idempotency_key=key,
        budget=budget,
    )
    value = PublicationCommand(
        id=uuid4(),
        asset_id=record.asset_id,
        actor_id=actor,
        trace_id=trace,
        body=body,
        qualification_id=qualification.id,
        request_digest=LiveV2Service.process_digest(record.asset_id, body),
        created_at=now,
    )
    state = ProcessingState(
        intent_id=uuid4(),
        generation_id=record.id,
        asset_id=record.asset_id,
        source_revision=1,
        state_revision=3,
        state="dispatching",
        attempt=1,
        attempt_id=uuid4(),
        fence=uuid4(),
        lease_until=now + timedelta(minutes=4),
    )
    f = NS(
        now=now,
        record=record,
        qualification=qualification,
        value=value,
        state=state,
        claimed=True,
        outcome=None,
        operations={},
        results={},
        allowed=(source.id,),
    )
    repo = NS(
        dsn="synthetic-same-dsn",
        transaction=nullcontext,
        clock=lambda: f.now,
        command_record=lambda identity: f.value,
        publication_command=lambda identity: f.value,
        claimed=lambda identity: f.claimed,
        publication_claimed=lambda identity: f.claimed,
        outcome=lambda identity: f.outcome,
        publication_outcome=lambda identity: f.outcome,
        target=lambda identity: f.state.intent_id,
        state=lambda identity: f.state,
        processing_qualification=lambda *args, **kwargs: f.qualification,
        qualification_for_document_evidence=lambda identity: f.qualification,
        operation=lambda target, attempt, kind, source: f.operations.get((kind, source)),
        operation_result=lambda identity: f.results.get(identity),
        mappings=lambda identity: f.mappings,
        completion=lambda identity: NS(
            material=NS(
                generation_id=f.record.id,
                source_digest=f.record.source_digest,
                configuration_digest=f.record.configuration_digest,
                mapping_digest=digest([m.model_dump(mode="json") for m in f.mappings]),
            )
        ),
    )
    content = NS(repository=repo)
    configurations = NS(repository=repo, content=content)
    f.offer = NS(
        actor_id=actor,
        asset_id=record.asset_id,
        generation_id=record.id,
        source_digest=record.source_digest,
        configuration_digest=record.configuration_digest,
        purpose="document_embedding",
        command_key=key,
        request_digest=value.request_digest,
        query=None,
        binding=reference(),
    )
    f.consent = NS(offer=f.offer, confirmed=budget)
    f.binding = NS(engine_egress=material.egress, engine_endpoint="https://localhost:19447")

    def exact(kind: type[OwnerConsent] | type[QualifiedBinding], ref: object) -> NS:
        if kind is OwnerConsent:
            assert ref == f.qualification.material.issuer
            return cast(NS, f.consent)
        assert kind is QualifiedBinding and ref == f.offer.binding
        return cast(NS, f.binding)

    ledger = NS(dsn=repo.dsn, exact=exact)
    f.token = Mock(return_value=SecretStr("synthetic-engine-token"))
    target = LocalRc2Target(
        "https://localhost:19447",
        material.profile.reference(),
        material.engine_qualification,
        material.egress,
    )
    f.factory = dict(
        configurations=configurations,
        models=NS(repository=repo),
        credentials=NS(repository=repo),
        egress=NS(_dsn=repo.dsn),
        repository=repo,
        ledger=ledger,
        profiles=(material.profile,),
        target=target,
        resolve_engine_token=f.token,
        tls_context=ssl.create_default_context(),
    )
    f.composition = compose_live_rc2(**f.factory)
    f.live = f.composition.live
    f.check = f.live.transport.current
    f.context = f.check.execution
    f.repo = repo
    f.qualify = Mock(side_effect=lambda *args: f.qualification)
    f.provider = Mock(return_value=material.embedding.engine_model)
    monkeypatch.setattr(f.live, "_qualify", f.qualify)
    monkeypatch.setattr(f.live, "_authorize", lambda *args: f.record)
    monkeypatch.setattr(f.live.provider, "require", f.provider)
    monkeypatch.setattr(
        f.composition.commands, "_retrieval_scope", lambda *args: (f.record, f.allowed)
    )
    f.context.set(_Execution("publication", value.id))
    f.wire = f.live.codec.create_dataset(record.id, material.embedding.engine_model)
    assert state.attempt_id is not None and state.fence is not None
    f.operation = LiveOperation(
        id=uuid4(),
        target_id=state.intent_id,
        state_revision=state.state_revision,
        generation_id=record.id,
        attempt_id=state.attempt_id,
        fence=state.fence,
        qualification=qualification.reference(),
        kind="create_dataset",
        source_id=None,
        request_digest=f.wire.digest(),
        actor_id=actor,
        trace_id=trace,
        created_at=now,
    )
    f.operations[("create_dataset", None)] = f.operation
    f.mappings = (
        EngineMapping(
            generation_id=record.id,
            source_id=source.id,
            file_id=source.file_id,
            sha256=source.sha256,
            operation_id=uuid4(),
            dataset_id="dataset-one",
            document_id="document-one",
        ),
    )
    return f


def verify(f: NS) -> None:
    body = VerifyProcess(
        operation="verify_process",
        generation_id=f.record.id,
        expected_revision=1,
        idempotency_key=uuid4(),
    )
    f.value = f.value.model_copy(
        update={
            "body": body,
            "request_digest": digest(
                {"asset": f.record.asset_id, "body": body.model_dump(mode="json")}
            ),
        }
    )
    f.state = f.state.model_copy(
        update={"state": "pending_verification", "state_revision": 4, "lease_until": None}
    )
    parse = f.operation.model_copy(update={"id": uuid4(), "kind": "parse_documents"})
    f.operations[("parse_documents", None)] = parse
    f.results[parse.id] = OperationResult(
        operation_id=parse.id, disposition="acknowledged", response_digest="d" * 64
    )
    f.wire = Rc2ReadbackCodec().request(f.mappings[0])


def query(f: NS) -> None:
    body = RetrieveLive(
        operation="retrieve",
        generation_id=f.record.id,
        query="Who handles this synthetic request?",
        limit=3,
        idempotency_key=uuid4(),
    )
    f.value = LiveCommandRecord(
        id=uuid4(),
        asset_id=f.record.asset_id,
        actor_id=f.value.actor_id,
        trace_id=f.value.trace_id,
        body=body,
        request_digest=digest({"asset": f.record.asset_id, "body": body.model_dump(mode="json")}),
        qualification_id=f.qualification.id,
        created_at=f.now,
    )
    f.context.set(_Execution("command", f.value.id))
    f.offer.purpose, f.offer.command_key, f.offer.request_digest, f.offer.query = (
        "query_embedding",
        body.idempotency_key,
        f.value.request_digest,
        body.query,
    )
    request = EngineRequest(
        generation=KnowledgeGeneration(
            id=f.record.id,
            asset_id=f.record.asset_id,
            asset_version=1,
            sources=tuple(
                KnowledgeSource(id=s.id, file_id=s.file_id, sha256=s.sha256)
                for s in f.record.sources
            ),
        ),
        source_ids=f.allowed,
        query=body.query,
        limit=body.limit,
    )
    f.wire = f.live.codec.retrieve(request, f.mappings)


def test_factory_is_inert_and_shares_real_authority_graph(fixture: NS) -> None:
    f, c = fixture, fixture.composition
    assert isinstance(c.live.evidence, GQualifiedEvidence)
    assert isinstance(c.live.provider, GExecutionGuard)
    assert isinstance(c.broker.transport, GatewayEmbeddingTransport)
    assert c.live.evidence.issuer is c.issuer is c.publication.issuer
    assert c.live.provider.broker is c.broker is c.publication.validation.broker
    assert c.commands is c.publication.commands
    assert c.live.validation is c.publication.validation
    assert c.broker.authority is c.issuer
    assert "/v1/embeddings" in {r.path for r in c.broker_app.routes}
    f.token.assert_not_called()
    f.qualify.assert_not_called()
    f.provider.assert_not_called()
    second = compose_live_rc2(**f.factory)
    assert isinstance(second.live.transport, LocalRc2HttpsTransport)
    assert second.live.transport.current is not f.check
    with pytest.raises(KnowledgeEngineError, match="rc2_committed_intent_changed"):
        second.live.transport.current(f.wire, f.qualification)


@pytest.mark.parametrize(
    "change", ["foreign-db", "missing-profile", "duplicate-profile", "insecure-tls"]
)
def test_factory_rejects_incomplete_composition(fixture: NS, change: str) -> None:
    args = dict(fixture.factory)
    if change == "foreign-db":
        args["ledger"] = NS(dsn="other")
    elif change == "missing-profile":
        args["profiles"] = ()
    elif change == "duplicate-profile":
        args["profiles"] *= 2
    else:
        context = ssl.create_default_context()
        context.check_hostname = False
        args["tls_context"] = context
    with pytest.raises((ValueError, KnowledgeEngineError)):
        compose_live_rc2(**args)
    fixture.token.assert_not_called()


@pytest.mark.parametrize("path", ["write", "query", "readback"])
def test_each_path_rechecks_current_authority_and_reconstructs_exact_wire(
    fixture: NS, path: str
) -> None:
    f = fixture
    if path == "query":
        query(f)
    elif path == "readback":
        verify(f)
    for _ in range(4):
        f.check(f.wire, f.qualification)
    assert f.qualify.call_count == f.provider.call_count == 4
    if path == "readback":
        assert f.provider.call_args.kwargs == {"completed": True}
    assert f.provider.call_args.args[0].purpose == (
        "query_embedding" if path == "query" else "document_embedding"
    )
    f.token.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        "no-context",
        "unclaimed",
        "outcome",
        "foreign-command",
        "foreign-qualification",
        "expired",
        "cancelled",
        "stale-fence",
        "wrong-wire",
        "wrong-trace",
        "operation-result",
        "wrong-endpoint",
        "wrong-egress",
        "wrong-consent",
        "current-denied",
        "provider-denied",
    ],
)
def test_write_checkpoint_denies_changed_committed_or_current_facts(
    fixture: NS, change: str
) -> None:
    f = fixture
    if change == "no-context":
        f.context.set(None)
    elif change == "unclaimed":
        f.claimed = False
    elif change == "outcome":
        f.outcome = object()
    elif change == "foreign-command":
        f.value = f.value.model_copy(update={"id": uuid4()})
    elif change == "foreign-qualification":
        f.value = f.value.model_copy(update={"qualification_id": uuid4()})
    elif change == "expired":
        f.now = f.state.lease_until
    elif change == "cancelled":
        f.state = f.state.model_copy(update={"cancel_requested": True})
    elif change == "stale-fence":
        f.state = f.state.model_copy(update={"fence": uuid4()})
    elif change == "wrong-wire":
        f.wire = replace(f.wire, body=f.wire.body + b" ")
    elif change == "wrong-trace":
        f.operations[("create_dataset", None)] = f.operation.model_copy(
            update={"trace_id": uuid4()}
        )
    elif change == "operation-result":
        f.results[f.operation.id] = object()
    elif change == "wrong-endpoint":
        f.binding.engine_endpoint = "https://localhost:19448"
    elif change == "wrong-egress":
        f.binding.engine_egress = reference()
    elif change == "wrong-consent":
        f.offer.command_key = uuid4()
    elif change == "current-denied":
        f.qualify.side_effect = ContentError("current_permission_revoked")
    else:
        f.provider.side_effect = ContentError("current_workload_lease_revoked")
    with pytest.raises((KnowledgeEngineError, ContentError)):
        f.check(f.wire, f.qualification)
    f.token.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        "foreign-query",
        "empty-sources",
        "wrong-limit",
        "wrong-document",
        "foreign-completion",
        "unclaimed",
        "outcome",
    ],
)
def test_query_checkpoint_binds_exact_command_and_current_source_intersection(
    fixture: NS, change: str
) -> None:
    f = fixture
    query(f)
    if change == "foreign-query":
        f.offer.query = "Other query"
    elif change == "empty-sources":
        f.allowed = ()
    elif change == "wrong-limit":
        f.wire = replace(f.wire, body=f.wire.body.replace(b'"page_size":3', b'"page_size":4'))
    elif change == "wrong-document":
        f.mappings = (f.mappings[0].model_copy(update={"document_id": "other-document"}),)
    elif change == "foreign-completion":
        f.repo.completion = lambda identity: NS(material=NS(generation_id=uuid4()))
    elif change == "unclaimed":
        f.claimed = False
    else:
        f.outcome = object()
    with pytest.raises(KnowledgeEngineError):
        f.check(f.wire, f.qualification)


@pytest.mark.parametrize(
    "change",
    [
        "foreign-doc",
        "parse-unknown",
        "parse-fence",
        "parse-qualification",
        "cancelled",
        "no-exact-command",
        "result-present",
    ],
)
def test_readback_requires_exact_verify_command_and_acknowledged_parse(
    fixture: NS, change: str
) -> None:
    f = fixture
    verify(f)
    parse = f.operations[("parse_documents", None)]
    if change == "foreign-doc":
        f.wire = replace(f.wire, path=f.wire.path.replace("document-one", "foreign-document"))
    elif change == "parse-unknown":
        f.results[parse.id] = f.results[parse.id].model_copy(update={"disposition": "unknown"})
    elif change == "parse-fence":
        f.operations[("parse_documents", None)] = parse.model_copy(update={"fence": uuid4()})
    elif change == "parse-qualification":
        f.operations[("parse_documents", None)] = parse.model_copy(
            update={"qualification": reference()}
        )
    elif change == "cancelled":
        f.state = f.state.model_copy(update={"cancel_requested": True})
    elif change == "no-exact-command":
        f.context.set(_Execution("publication", uuid4()))
    else:
        f.outcome = object()
    with pytest.raises(KnowledgeEngineError):
        f.check(f.wire, f.qualification)


def test_engine_connection_revocation_precedes_token_and_http(
    fixture: NS, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = fixture
    events = []

    class Connection:
        def __init__(self, *args: object) -> None:
            events.append("constructed")

        def connect(self) -> None:
            events.append("tls")
            f.claimed = False

        def request(self, *args: object, **kwargs: object) -> None:
            pytest.fail("revoked command sent HTTP")

        def close(self) -> None:
            events.append("closed")

    monkeypatch.setattr(rc2_transport, "_LocalConnection", Connection)
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *args, **kwargs: [(2, 1, 6, "", ("::1", 19447))]
    )
    with pytest.raises(KnowledgeEngineError, match="rc2_transport_unverified"):
        f.live.transport.send(f.wire, f.qualification)
    assert events == ["constructed", "tls", "closed"]
    f.token.assert_not_called()


@pytest.mark.parametrize("kind", ["command", "publication"])
def test_executor_locator_is_thread_local_and_reset_even_on_exception(
    fixture: NS, monkeypatch: pytest.MonkeyPatch, kind: Literal["command", "publication"]
) -> None:
    f = fixture
    target = f.composition.commands if kind == "command" else f.composition.publication
    base = LiveCommandService if kind == "command" else LiveV2Service
    identity = uuid4()
    previous = f.context.get()

    def execute(self: LiveCommandService | LiveV2Service, value: UUID) -> None:
        assert f.context.get() == _Execution(kind, identity)
        assert Context().run(f.context.get) is None
        raise RuntimeError("synthetic-stop")

    monkeypatch.setattr(base, "execute", execute)
    with pytest.raises(RuntimeError, match="synthetic-stop"):
        target.execute(identity)
    assert f.context.get() == previous


def write_after_creation(f: NS, kind: str, monkeypatch: pytest.MonkeyPatch) -> bytes:
    """Build actual codec intents after the immutable synthetic dataset acknowledgement."""
    from hashlib import sha256

    content = b"Synthetic workorder source.\n"
    source = f.record.sources[0].model_copy(update={"sha256": sha256(content).hexdigest()})
    f.record = f.record.model_copy(update={"sources": (source,)})
    f.mappings = (f.mappings[0].model_copy(update={"sha256": source.sha256}),)
    monkeypatch.setattr(
        f.live.content,
        "download",
        lambda *args: (
            NS(sha256=source.sha256, environment="TEST", media_type="text/plain"),
            content,
        ),
        raising=False,
    )
    f.results[f.operation.id] = OperationResult(
        operation_id=f.operation.id,
        disposition="acknowledged",
        response_digest="d" * 64,
        dataset_id="dataset-one",
    )
    if kind == "upload_source":
        f.wire = f.live.codec.upload("dataset-one", content, source.sha256, "text/plain")
        source_id = source.id
    else:
        f.wire = f.live.codec.parse("dataset-one", ("document-one",))
        source_id = None
    f.operation = f.operation.model_copy(
        update={
            "id": uuid4(),
            "kind": kind,
            "source_id": source_id,
            "request_digest": f.wire.digest(),
        }
    )
    f.operations[(kind, source_id)] = f.operation
    return content


@pytest.mark.parametrize("kind", ["upload_source", "parse_documents"])
def test_write_reconstruction_uses_actual_original_bytes_and_mapping(
    fixture: NS, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    f = fixture
    content = write_after_creation(f, kind, monkeypatch)
    f.check(f.wire, f.qualification)
    if kind == "upload_source":
        monkeypatch.setattr(
            f.live.content,
            "download",
            lambda *args: (
                NS(sha256=f.record.sources[0].sha256, environment="TEST", media_type="text/plain"),
                content + b"changed",
            ),
        )
    else:
        f.mappings = (f.mappings[0].model_copy(update={"document_id": "different"}),)
    with pytest.raises(KnowledgeEngineError):
        f.check(f.wire, f.qualification)


def test_operation_digest_alone_cannot_authorize_wrong_wire(fixture: NS) -> None:
    f = fixture
    f.wire = replace(f.wire, body=f.wire.body + b" ")
    f.operations[("create_dataset", None)] = f.operation.model_copy(
        update={"request_digest": f.wire.digest()}
    )
    with pytest.raises(KnowledgeEngineError):
        f.check(f.wire, f.qualification)


def test_claim_without_matching_command_body_digest_is_rejected(fixture: NS) -> None:
    f = fixture
    query(f)
    f.value = f.value.model_copy(
        update={"body": f.value.body.model_copy(update={"query": "Changed command"})}
    )
    with pytest.raises(KnowledgeEngineError):
        f.check(f.wire, f.qualification)
    f.provider.assert_not_called()


def test_direct_transport_without_executor_locator_never_resolves_token_or_dns(
    fixture: NS, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = fixture
    f.context.set(None)
    monkeypatch.setattr(socket, "getaddrinfo", Mock(side_effect=AssertionError("DNS before claim")))
    with pytest.raises(KnowledgeEngineError, match="rc2_committed_intent_changed"):
        f.live.transport.send(f.wire, f.qualification)
    f.token.assert_not_called()


def test_v2_fallback_binds_query_command_and_restores_both_contexts(
    fixture: NS, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = fixture
    identity = uuid4()
    previous = f.context.get()

    def publication_execute(self: LiveV2Service, value: UUID) -> None:
        assert f.context.get() == _Execution("publication", identity)
        self.commands.execute(value)
        assert f.context.get() == _Execution("publication", identity)

    def command_execute(self: LiveCommandService, value: UUID) -> None:
        assert value == identity and f.context.get() == _Execution("command", identity)

    monkeypatch.setattr(LiveV2Service, "execute", publication_execute)
    monkeypatch.setattr(LiveCommandService, "execute", command_execute)
    f.composition.publication.execute(identity)
    assert f.context.get() == previous
