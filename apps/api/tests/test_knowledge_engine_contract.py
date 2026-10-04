"""Offline public-wire/authority tests only. No real engine, embedding or provider calls."""

import json
import socket
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.knowledge_engine.boundary import KnowledgeRetrievalBoundary
from agent_platform_api.knowledge_engine.domain import (
    EngineRequest,
    KnowledgeEngineError,
    KnowledgeGeneration,
    KnowledgeSource,
    RetrievalInput,
    RetrievalObservation,
)
from agent_platform_api.knowledge_engine.ragflow import (
    RESPONSE_MAX_BYTES,
    Ragflow0272Codec,
    RagflowDataset,
    RagflowDocument,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(*args: object, **kwargs: object) -> None:
        raise AssertionError("offline contract tests must not open network connections")

    monkeypatch.setattr(socket, "create_connection", reject)
    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket.socket, "connect_ex", reject)


@dataclass
class CatalogDouble:
    value: KnowledgeGeneration
    calls: int = 0

    def generation(self, identity: UUID) -> KnowledgeGeneration:
        self.calls += 1
        return self.value


@dataclass
class AuthorityDouble:
    allowed: tuple[UUID, ...]
    after: tuple[UUID, ...] | None = None
    calls: int = 0

    def sources(self, subject: Subject, generation: KnowledgeGeneration) -> tuple[UUID, ...]:
        self.calls += 1
        return self.after if self.after is not None and self.calls > 1 else self.allowed


@dataclass
class ContractDouble:
    codec: Ragflow0272Codec
    response: bytes
    catalog: CatalogDouble
    drift: KnowledgeGeneration | None = None
    calls: list[EngineRequest] = field(default_factory=list)

    def retrieve(self, request: EngineRequest) -> RetrievalObservation:
        self.calls.append(request)
        self.codec.encode(request)
        result = self.codec.decode(request, 200, self.response)
        if self.drift is not None:
            self.catalog.value = self.drift
        return result


@dataclass
class Case:
    generation: KnowledgeGeneration
    request: EngineRequest
    codec: Ragflow0272Codec
    raw: dict[str, Any]
    catalog: CatalogDouble
    authority: AuthorityDouble
    engine: ContractDouble
    boundary: KnowledgeRetrievalBoundary
    subject: Subject
    body: RetrievalInput


@pytest.fixture
def case() -> Case:
    sources = tuple(KnowledgeSource(id=uuid4(), file_id=uuid4(), sha256=c * 64) for c in "ab")
    generation = KnowledgeGeneration(id=uuid4(), asset_id=uuid4(), asset_version=1, sources=sources)
    request = EngineRequest(
        generation=generation, source_ids=(sources[0].id,), query="  假设的测试问题  ", limit=2
    )
    codec = Ragflow0272Codec(
        RagflowDataset(
            generation_id=generation.id,
            dataset_id="dataset_a",
            documents=tuple(
                RagflowDocument(source_id=s.id, document_id=f"document_{i}")
                for i, s in enumerate(sources)
            ),
        )
    )
    raw: dict[str, Any] = {
        "code": 0,
        "data": {
            "total": 400,
            "doc_aggs": [{"doc_name": "not a platform projection"}],
            "chunks": [
                {
                    "id": "chunk_1",
                    "dataset_id": "dataset_a",
                    "document_id": "document_0",
                    "content": "  抽取文本\n\t<table>literal</table>  ",
                    "positions": [""],
                    "highlight": "<script>ignored</script>",
                    "similarity": 0.7,
                }
            ],
        },
    }
    catalog = CatalogDouble(generation)
    authority = AuthorityDouble(request.source_ids)
    engine = ContractDouble(codec, json.dumps(raw).encode(), catalog)
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    body = RetrievalInput(generation_id=generation.id, query=request.query, limit=2)
    return Case(
        generation,
        request,
        codec,
        raw,
        catalog,
        authority,
        engine,
        KnowledgeRetrievalBoundary(catalog, authority, engine),
        subject,
        body,
    )


def test_scoped_request_disables_optional_model_features_and_keeps_exact_query(case: Case) -> None:
    encoded = case.codec.encode(case.request)
    payload = json.loads(encoded.body)
    assert encoded.method == "POST" and encoded.path == "/api/v1/retrieval"
    assert payload["document_ids"] == ["document_0"]
    assert payload["dataset_ids"] == ["dataset_a"]
    assert payload["question"] == case.request.query and payload["page_size"] == 2
    for key in ("keyword", "highlight", "use_kg", "toc_enhance", "include_knowledge_compilation"):
        assert payload[key] is False
    assert payload["cross_languages"] == [] and payload["rerank_id"] == ""
    assert "user_id" not in payload and "metadata_condition" not in payload
    assert "测试问题" not in repr(encoded) and "测试问题" not in repr(case.request)


def test_observation_preserves_content_without_engine_ids_counts_or_fabricated_citation(
    case: Case,
) -> None:
    result = case.boundary.retrieve(case.subject, case.body)
    assert result.passages[0].text == case.raw["data"]["chunks"][0]["content"]
    assert result.passages[0].source_id == case.generation.sources[0].id
    assert result.passages[0].file_id == case.generation.sources[0].file_id
    assert result.passages[0].provenance == "engine_extracted_unverified"
    assert result.published is False and result.runtime_eligible is False
    assert case.catalog.calls == 2 and case.authority.calls == 2
    assert len(case.engine.calls) == 1
    projected = result.model_dump_json()
    for forbidden in (
        "dataset_a",
        "document_0",
        "chunk_1",
        "positions",
        "total",
        "similarity",
        "script",
    ):
        assert forbidden not in projected
    assert "抽取文本" not in repr(result)


def test_empty_authorized_set_never_calls_engine(case: Case) -> None:
    case.authority.allowed = ()
    result = case.boundary.retrieve(case.subject, case.body)
    assert result.passages == () and case.engine.calls == []


@pytest.mark.parametrize("mode", ["foreign", "duplicate", "wrong_type", "too_many"])
def test_bad_authority_never_degrades_to_unfiltered_retrieval(case: Case, mode: str) -> None:
    source = case.generation.sources[0].id
    bad: Any = {
        "foreign": (uuid4(),),
        "duplicate": (source, source),
        "wrong_type": (str(source),),
        "too_many": tuple(uuid4() for _ in range(21)),
    }[mode]
    case.authority.allowed = bad
    with pytest.raises(KnowledgeEngineError, match="invalid_knowledge_authority"):
        case.boundary.retrieve(case.subject, case.body)
    assert case.engine.calls == []


def test_service_identity_never_enters_human_boundary(case: Case) -> None:
    with pytest.raises(KnowledgeEngineError, match="knowledge_human_required"):
        case.boundary.retrieve(Subject(uuid4(), SubjectKind.SERVICE), case.body)
    assert case.catalog.calls == 0 and case.engine.calls == []


@pytest.mark.parametrize("empty_result", [False, True])
def test_revocation_during_retrieval_discards_even_empty_result(
    case: Case, empty_result: bool
) -> None:
    case.authority.after = ()
    if empty_result:
        case.engine.response = b'{"code":0,"data":{"chunks":[]}}'
    with pytest.raises(KnowledgeEngineError, match="knowledge_authority_changed"):
        case.boundary.retrieve(case.subject, case.body)
    assert len(case.engine.calls) == 1


def test_generation_change_during_retrieval_rejects_historical_result(case: Case) -> None:
    case.engine.drift = case.generation.model_copy(update={"asset_version": 2})
    with pytest.raises(KnowledgeEngineError, match="knowledge_authority_changed"):
        case.boundary.retrieve(case.subject, case.body)
    assert len(case.engine.calls) == 1


def test_wrong_catalog_identity_fails_before_engine(case: Case) -> None:
    case.catalog.value = case.generation.model_copy(update={"id": uuid4()})
    with pytest.raises(KnowledgeEngineError, match="knowledge_generation_mismatch"):
        case.boundary.retrieve(case.subject, case.body)
    assert case.engine.calls == []


def test_default_engine_remains_unavailable_despite_environment(
    case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAGFLOW_URL", "http://must-not-be-used.invalid")
    monkeypatch.setenv("PLATFORM_KNOWLEDGE_ENGINE", "enabled")
    boundary = KnowledgeRetrievalBoundary(case.catalog, case.authority)
    with pytest.raises(KnowledgeEngineError, match="knowledge_engine_not_admitted"):
        boundary.retrieve(case.subject, case.body)
    assert case.engine.calls == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("dataset_id", "foreign"),
        ("document_id", "document_1"),
        ("document_id", "foreign"),
        ("id", "../chunk"),
        ("id", ""),
        ("content", ""),
        ("content", "   "),
        ("content", "x" * 16001),
        ("content", 3),
        ("unknown_field", "unexpected"),
        ("content", "nul\u0000text"),
        ("content", "surrogate\ud800"),
    ],
    ids=[
        "dataset",
        "denied-doc",
        "foreign-doc",
        "path-id",
        "empty-id",
        "empty-content",
        "blank-content",
        "long-content",
        "wrong-type",
        "unknown-field",
        "nul",
        "surrogate",
    ],
)
def test_foreign_or_invalid_hit_rejects_entire_result(case: Case, field: str, value: Any) -> None:
    case.raw["data"]["chunks"][0][field] = value
    case.engine.response = json.dumps(case.raw).encode()
    with pytest.raises(KnowledgeEngineError, match="invalid_knowledge_engine_response"):
        case.boundary.retrieve(case.subject, case.body)
    assert len(case.engine.calls) == 1


@pytest.mark.parametrize(
    "body",
    [
        b'{"code":0,"code":102,"data":{"chunks":[]}}',
        b'{"code":false,"data":{"chunks":[]}}',
        b'{"code":102,"message":"private engine diagnostic"}',
        b'{"code":0,"data":{"chunks":[],"x":null}}',
        b'{"code":0,"data":{"chunks":[],"total":NaN}}',
        b'{"code":0,"data":{"chunks":[],"total":1e400}}',
        b'{"code":0,"data":{"chunks":{}}}',
        b"[]",
        b"\xff",
        b"{",
    ],
    ids=[
        "duplicate-key",
        "boolean-code",
        "engine-error",
        "extra-data",
        "nan",
        "overflow",
        "chunks-object",
        "top-array",
        "invalid-utf8",
        "invalid-json",
    ],
)
def test_malformed_wire_is_safe_error_without_content_echo(case: Case, body: bytes) -> None:
    with pytest.raises(KnowledgeEngineError) as error:
        case.codec.decode(case.request, 200, body)
    assert str(error.value) == "invalid_knowledge_engine_response"
    assert "diagnostic" not in str(error.value)


@pytest.mark.parametrize(
    "status,body,code",
    [
        (503, b"private upstream body", "knowledge_engine_http_failure"),
        (True, b"{}", "knowledge_engine_http_failure"),
        (200, b"", "knowledge_engine_response_size"),
        (200, b"x" * (RESPONSE_MAX_BYTES + 1), "knowledge_engine_response_size"),
    ],
    ids=["http-error", "boolean-status", "empty-body", "oversized-body"],
)
def test_http_and_buffer_limits(case: Case, status: int, body: bytes, code: str) -> None:
    with pytest.raises(KnowledgeEngineError, match=code):
        case.codec.decode(case.request, status, body)


@pytest.mark.parametrize("count", [2, 3])
def test_duplicate_or_excess_chunks_fail_without_truncation(case: Case, count: int) -> None:
    case.raw["data"]["chunks"] *= count
    with pytest.raises(KnowledgeEngineError, match="invalid_knowledge_engine_response"):
        case.codec.decode(case.request, 200, json.dumps(case.raw).encode())


def test_private_mapping_must_cover_exact_generation(case: Case) -> None:
    mapping = case.codec.mapping.model_copy(update={"documents": case.codec.mapping.documents[:1]})
    codec = Ragflow0272Codec(mapping)
    with pytest.raises(KnowledgeEngineError, match="knowledge_engine_mapping_mismatch"):
        codec.encode(case.request)


def test_empty_or_duplicate_document_filters_cannot_be_encoded(case: Case) -> None:
    for value in ((), (case.request.source_ids[0],) * 2, (uuid4(),)):
        with pytest.raises(ValidationError):
            EngineRequest.model_validate({**case.request.model_dump(), "source_ids": value})


def test_passage_reference_is_stable_and_generation_bound(case: Case) -> None:
    body = json.dumps(case.raw).encode()
    first = case.codec.decode(case.request, 200, body).passages[0].reference
    assert case.codec.decode(case.request, 200, body).passages[0].reference == first
    other_generation = case.generation.model_copy(update={"id": uuid4()})
    other = case.request.model_copy(update={"generation": other_generation})
    codec = Ragflow0272Codec(
        case.codec.mapping.model_copy(update={"generation_id": other_generation.id})
    )
    assert codec.decode(other, 200, body).passages[0].reference != first


def test_engine_exception_does_not_leak_query_or_retry(case: Case) -> None:
    class FailedEngine:
        calls = 0

        def retrieve(self, request: EngineRequest) -> RetrievalObservation:
            self.calls += 1
            raise RuntimeError("private query=" + request.query)

    engine = FailedEngine()
    boundary = KnowledgeRetrievalBoundary(case.catalog, case.authority, engine)
    with pytest.raises(KnowledgeEngineError, match="^knowledge_port_unavailable$"):
        boundary.retrieve(case.subject, case.body)
    assert engine.calls == 1


@pytest.mark.parametrize("field", ["file_id", "sha256", "source_id", "reference"])
def test_platform_boundary_rechecks_engine_port_results(case: Case, field: str) -> None:
    result = case.codec.decode(case.request, 200, case.engine.response)
    first = result.passages[0]
    updates: dict[str, Any] = {field: uuid4() if field.endswith("_id") else "f" * 64}
    bad = first.model_copy(update=updates)

    class ForgedEngine:
        def retrieve(self, request: EngineRequest) -> RetrievalObservation:
            # Duplicate reference, even from an otherwise schema-valid Port, must fail.
            passages = (bad, bad) if field == "reference" else (bad,)
            return RetrievalObservation(generation_id=result.generation_id, passages=passages)

    boundary = KnowledgeRetrievalBoundary(case.catalog, case.authority, ForgedEngine())
    with pytest.raises(KnowledgeEngineError, match="knowledge_result_mismatch"):
        boundary.retrieve(case.subject, case.body)
