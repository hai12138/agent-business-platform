from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest
from test_knowledge_execution_processor import Fixture

from agent_platform_api.content.execution_domain import ExecutionError, ExecutionState
from agent_platform_api.content.execution_processor import (
    NormalKnowledgeProcessor,
    ProcessingReport,
)
from agent_platform_api.content.execution_publication import NormalKnowledgePublications
from agent_platform_api.content.execution_repository import PostgresKnowledgeExecution
from agent_platform_api.content.execution_retrieval import (
    KnowledgeRetrieval,
    NormalKnowledgeRetrieval,
    retrieval_hits,
    retrieval_request,
)
from agent_platform_api.content_provider.domain import canonical
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireResponse


def data(report, text):
    source = report.sources[0]
    return {
        "total": 1,
        "chunks": [
            {
                "id": source.chunk_ids[0],
                "document_id": source.document_id,
                "dataset_id": report.dataset_id,
                "content": text,
                "similarity": 0.8,
            }
        ],
    }


def test_retrieval_quotes_retained_original_not_engine_reformatted_text() -> None:
    f = Fixture()
    report = ProcessingReport.model_validate(f.run().result)
    text = f.authority.documents[0].text.replace("\n", "")
    wire = Rc2WireResponse(200, canonical({"code": 0, "data": data(report, text)}))
    hits = retrieval_hits(report, 5, wire)
    assert hits[0].citation.quote == f.authority.documents[0].text
    assert "\n" in hits[0].citation.quote
    assert (
        retrieval_hits(
            report,
            5,
            Rc2WireResponse(200, canonical({"code": 0, "data": {"total": 0, "chunks": []}})),
        )
        == ()
    )
    request = retrieval_request(report, "谁处理？", 5)
    assert request.path == "/api/v1/retrieval" and report.dataset_id.encode() in request.body


@pytest.mark.parametrize("score, expected", [(0.1818, 0), (0.2999, 0), (0.3, 1), (0.4762, 1)])
def test_normal_threshold_excludes_low_relevance_chunks(score, expected):
    import json

    f = Fixture()
    report = ProcessingReport.model_validate(f.run().result)
    body = data(report, f.authority.documents[0].text.replace("\n", ""))
    body["chunks"][0]["similarity"] = score
    hits = retrieval_hits(report, 5, Rc2WireResponse(200, canonical({"code": 0, "data": body})))
    assert len(hits) == expected
    assert json.loads(retrieval_request(report, "question", 5).body)["similarity_threshold"] == 0.3


@pytest.mark.parametrize("score", [None, True, "0.8", -0.1, 1.1])
def test_unverified_relevance_is_not_a_hit_or_a_successful_no_hit(score):
    f = Fixture()
    report = ProcessingReport.model_validate(f.run().result)
    body = data(report, f.authority.documents[0].text.replace("\n", ""))
    body["chunks"][0]["similarity"] = score
    with pytest.raises(KnowledgeEngineError, match="invalid_rc2_similarity"):
        retrieval_hits(report, 5, Rc2WireResponse(200, canonical({"code": 0, "data": body})))


@pytest.mark.parametrize("change", ["dataset", "document", "chunk", "text", "duplicate", "total"])
def test_query_response_cannot_introduce_unpublished_or_changed_citations(change: str) -> None:
    f = Fixture()
    report = ProcessingReport.model_validate(f.run().result)
    body = data(report, f.authority.documents[0].text.replace("\n", ""))
    chunk = body["chunks"][0]
    if change in ("dataset", "document"):
        chunk[change + "_id"] = "foreign"
    elif change == "chunk":
        chunk["id"] = "foreign"
    elif change == "text":
        chunk["content"] = "伪造回答"
    elif change == "duplicate":
        body["chunks"].append(chunk.copy())
        body["total"] = 2
    else:
        body["total"] = True
    with pytest.raises(KnowledgeEngineError):
        retrieval_hits(report, 5, Rc2WireResponse(200, canonical({"code": 0, "data": body})))


@pytest.mark.parametrize("empty", [False, True])
def test_query_result_and_no_hit_are_durable_without_repeat_request(empty: bool) -> None:
    f = Fixture()
    completed = f.run()
    report = ProcessingReport.model_validate(completed.result)
    original = f.repo.request
    publication = SimpleNamespace(id=uuid4(), command_id=original.id)
    f.repo.budget_value = f.repo.budget_value.model_copy(update={"kind": "retrieve"})
    f.repo.request = original.model_copy(
        update={
            "id": uuid4(),
            "kind": "retrieve",
            "query": "谁处理？",
            "publication_id": publication.id,
            "idempotency_key": uuid4(),
        }
    )
    f.repo.current = ExecutionState(
        command_id=f.repo.request.id, revision=1, status="queued", created_at=f.repo.now()
    )
    state = f.repo.state
    f.repo.state = lambda identity: completed if identity == original.id else state(identity)
    publications = SimpleNamespace(
        repository=f.repo, require=lambda command: None, by_id=lambda identity: publication
    )
    responses = []

    class Transport:
        def send(self, request, *, current):
            current()
            responses.append(request)
            body = (
                {"total": 0, "chunks": []}
                if empty
                else data(report, f.authority.documents[0].text.replace("\n", ""))
            )
            return Rc2WireResponse(200, canonical({"code": 0, "data": body}))

    processor = NormalKnowledgeProcessor(
        cast(PostgresKnowledgeExecution, f.repo),
        f.authority,
        Transport(),
        tenant_model="normal-installed",
    )
    service = NormalKnowledgeRetrieval(processor, cast(NormalKnowledgePublications, publications))
    result = service.advance(f.repo.request.id)
    assert result.status == "completed"
    assert bool(KnowledgeRetrieval.model_validate(result.result).hits) is not empty
    assert service.advance(f.repo.request.id) == result
    assert len(responses) == 1


def test_unknown_query_has_no_fabricated_readback_or_second_engine_send() -> None:
    f = Fixture()
    completed = f.run()
    original = f.repo.request
    publication = SimpleNamespace(id=uuid4(), command_id=original.id)
    f.repo.budget_value = f.repo.budget_value.model_copy(update={"kind": "retrieve"})
    f.repo.request = original.model_copy(
        update={
            "id": uuid4(),
            "kind": "retrieve",
            "query": "谁处理？",
            "publication_id": publication.id,
            "idempotency_key": uuid4(),
        }
    )
    f.repo.current = ExecutionState(
        command_id=f.repo.request.id, revision=1, status="queued", created_at=f.repo.now()
    )
    state = f.repo.state
    f.repo.state = lambda identity: completed if identity == original.id else state(identity)
    publications = SimpleNamespace(
        repository=f.repo, require=lambda command: None, by_id=lambda identity: publication
    )
    calls = []

    class Transport:
        def send(self, request, *, current):
            current()
            calls.append(request)
            raise TimeoutError("synthetic query response lost")

    processor = NormalKnowledgeProcessor(
        cast(PostgresKnowledgeExecution, f.repo),
        f.authority,
        Transport(),
        tenant_model="normal-installed",
    )
    service = NormalKnowledgeRetrieval(processor, cast(NormalKnowledgePublications, publications))
    for _ in range(2):
        with pytest.raises(ExecutionError, match="unknown"):
            service.advance(f.repo.request.id)
    assert len(calls) == 1 and f.repo.current.status == "unknown"


def retrieval_service(f, report, completed, deleted, empty=False):
    """The normal retrieval service over the in-memory fixture; returns (service, requests sent)."""
    original = f.repo.request
    publication = SimpleNamespace(id=uuid4(), command_id=original.id)
    f.repo.budget_value = f.repo.budget_value.model_copy(update={"kind": "retrieve"})
    f.repo.request = original.model_copy(
        update={
            "id": uuid4(),
            "kind": "retrieve",
            "query": "谁处理？",
            "publication_id": publication.id,
            "idempotency_key": uuid4(),
        }
    )
    f.repo.current = ExecutionState(
        command_id=f.repo.request.id, revision=1, status="queued", created_at=f.repo.now()
    )
    state = f.repo.state
    f.repo.state = lambda identity: completed if identity == original.id else state(identity)
    publications = SimpleNamespace(
        repository=f.repo, require=lambda command: None, by_id=lambda identity: publication
    )
    sent = []

    class Transport:
        def send(self, request, *, current):
            current()
            sent.append(request)
            body = (
                {"total": 0, "chunks": []}
                if empty
                else data(report, f.authority.documents[0].text.replace("\n", ""))
            )
            return Rc2WireResponse(200, canonical({"code": 0, "data": body}))

    processor = NormalKnowledgeProcessor(
        cast(PostgresKnowledgeExecution, f.repo),
        f.authority,
        Transport(),
        tenant_model="normal-installed",
    )
    service = NormalKnowledgeRetrieval(
        processor, cast(NormalKnowledgePublications, publications), deleted=lambda asset: deleted
    )
    return service, sent


def test_a_deleted_document_is_filtered_even_when_the_engine_still_returns_its_chunks() -> None:
    f = Fixture()
    completed = f.run()
    report = ProcessingReport.model_validate(completed.result)
    source = report.sources[0]
    text = f.authority.documents[0].text.replace("\n", "")
    wire = Rc2WireResponse(200, canonical({"code": 0, "data": data(report, text)}))
    assert len(retrieval_hits(report, 5, wire)) == 1
    assert retrieval_hits(report, 5, wire, frozenset({source.document_id})) == ()


def test_all_documents_deleted_returns_no_knowledge_and_makes_no_engine_call() -> None:
    f = Fixture()
    completed = f.run()
    report = ProcessingReport.model_validate(completed.result)
    gone = frozenset(s.file_id for s in report.sources)
    service, sent = retrieval_service(f, report, completed, gone)
    result = service.advance(f.repo.request.id)
    assert result.status == "completed"
    assert KnowledgeRetrieval.model_validate(result.result).hits == ()
    assert sent == []


def test_a_live_document_is_still_retrieved_and_only_live_documents_are_asked_for() -> None:
    f = Fixture()
    completed = f.run()
    report = ProcessingReport.model_validate(completed.result)
    service, sent = retrieval_service(f, report, completed, frozenset({uuid4()}))
    result = service.advance(f.repo.request.id)
    assert len(KnowledgeRetrieval.model_validate(result.result).hits) == 1
    assert report.sources[0].document_id.encode() in sent[0].body
