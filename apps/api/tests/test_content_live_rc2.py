"""Socket-free rc2 value/wire qualification; positive receipts are synthetic, not admission."""

import json
import socket
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content.live_domain import (
    CompletionMaterial,
    EngineMapping,
    LiveModelBinding,
    LiveOperation,
    LiveQualification,
    LiveQualificationMaterial,
    OperationResult,
    Rc2Descriptor,
)
from agent_platform_api.knowledge_engine.domain import (
    EngineRequest,
    KnowledgeEngineError,
    KnowledgeGeneration,
    KnowledgeSource,
)
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireCodec, Rc2WireResponse


def reference() -> ExactConfigurationReference:
    return ExactConfigurationReference(id=uuid4(), revision=1, sha256="a" * 64)


def synthetic_material() -> LiveQualificationMaterial:
    now = datetime.now(UTC)
    return LiveQualificationMaterial(
        issuer=reference(),
        generation_id=uuid4(),
        asset_id=uuid4(),
        source_revision=1,
        source_digest="1" * 64,
        configuration_digest="2" * 64,
        profile=Rc2Descriptor(
            id=uuid4(),
            revision=1,
            image_digest="sha256:" + "3" * 64,
            platform="linux/arm64",
            dependency_digest="4" * 64,
        ),
        engine_qualification=reference(),
        processing=reference(),
        embedding=LiveModelBinding(
            model=reference(),
            provider="synthetic",
            model_id="fixture-embedding",
            endpoint_digest="5" * 64,
            credential=reference(),
            credential_generation=uuid4(),
            qualification=reference(),
            budget=reference(),
            egress=reference(),
            engine_model="fixture-embedding@synthetic",
            dimensions=8,
        ),
        egress=reference(),
        issued_at=now,
        expires_at=now + timedelta(hours=1),
    )


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(*args: object, **kwargs: object) -> None:
        pytest.fail("offline rc2 contract attempted network")

    monkeypatch.setattr(socket, "socket", reject)


def operation(kind: str = "create_dataset") -> LiveOperation:
    return LiveOperation.model_validate(
        dict(
            id=uuid4(),
            target_id=uuid4(),
            state_revision=3,
            generation_id=uuid4(),
            attempt_id=uuid4(),
            fence=uuid4(),
            qualification=reference(),
            kind=kind,
            source_id=uuid4() if kind == "upload_source" else None,
            request_digest="a" * 64,
            actor_id=uuid4(),
            trace_id=uuid4(),
            created_at=datetime.now(UTC),
        )
    )


def request_and_mapping() -> tuple[EngineRequest, tuple[EngineMapping, ...]]:
    sources = tuple(
        KnowledgeSource(id=uuid4(), file_id=uuid4(), sha256=str(i) * 64) for i in (1, 2)
    )
    generation = KnowledgeGeneration(id=uuid4(), asset_id=uuid4(), asset_version=1, sources=sources)
    request = EngineRequest(
        generation=generation, source_ids=(sources[0].id,), query="  查询原文  ", limit=2
    )
    mappings = tuple(
        EngineMapping(
            generation_id=generation.id,
            source_id=s.id,
            file_id=s.file_id,
            sha256=s.sha256,
            operation_id=uuid4(),
            dataset_id="dataset",
            document_id=f"document-{i}",
        )
        for i, s in enumerate(sources)
    )
    return request, mappings


def response(data: object) -> Rc2WireResponse:
    return Rc2WireResponse(200, json.dumps({"code": 0, "data": data}).encode())


def test_independent_rc2_profile_never_accepts_legacy_descriptor_or_fixture() -> None:
    material = synthetic_material()
    assert material.profile.adapter_profile == "ragflow100rc2.qualified.v1"
    payload = material.profile.model_dump()
    payload["adapter_profile"] = "ragflow0272.pending_admission.v1"
    with pytest.raises(ValidationError):
        Rc2Descriptor.model_validate(payload)
    payload = dict(
        id=uuid4(),
        provenance="contract_fixture",
        material=material,
        actor_id=uuid4(),
        trace_id=uuid4(),
        created_at=datetime.now(UTC),
    )
    with pytest.raises(ValidationError):
        LiveQualification.model_validate(payload)


@pytest.mark.parametrize(
    "change", ["long_lifetime", "negative_lifetime", "duplicate_proof", "no_dimension"]
)
def test_live_material_rejects_ambiguous_or_unbounded_evidence(change: str) -> None:
    material = synthetic_material().model_dump()
    if change == "long_lifetime":
        material["expires_at"] = material["issued_at"] + timedelta(hours=24, seconds=1)
    elif change == "negative_lifetime":
        material["expires_at"] = material["issued_at"]
    elif change == "duplicate_proof":
        material["embedding"]["budget"] = material["engine_qualification"]
    else:
        material["embedding"]["dimensions"] = None
    with pytest.raises(ValidationError):
        LiveQualificationMaterial.model_validate(material)


def test_live_material_and_operation_are_frozen_and_closed() -> None:
    material = synthetic_material()
    with pytest.raises(ValidationError):
        material.source_revision = 2  # type: ignore[misc]
    with pytest.raises(ValidationError):
        LiveQualificationMaterial.model_validate({**material.model_dump(), "ready": True})
    op = operation()
    with pytest.raises(ValidationError):
        LiveOperation.model_validate({**op.model_dump(), "source_id": uuid4()})
    with pytest.raises(ValidationError):
        OperationResult(
            operation_id=op.id,
            disposition="unknown",
            response_digest="a" * 64,
            dataset_id="unverified",
        )


def test_create_uses_exact_selected_model_and_general_parser() -> None:
    wire = Rc2WireCodec().create_dataset(uuid4(), "selected-embedding@selected-provider")
    body = json.loads(wire.body)
    assert body["parser_id"] == "general" and body["parse_type"] == 1
    assert body["embedding_model"] == "selected-embedding@selected-provider"
    assert "Tongyi" not in wire.body.decode()
    assert "selected-embedding" not in repr(wire)


@pytest.mark.parametrize(
    "content,expected,media",
    [
        (b"", sha256(b"").hexdigest(), "text/plain"),
        (b"abc", "0" * 64, "text/plain"),
        (b"abc", sha256(b"abc").hexdigest(), "application/pdf"),
        (b"x" * 2_097_153, sha256(b"x" * 2_097_153).hexdigest(), "text/plain"),
    ],
)
def test_upload_requires_exact_original_bytes_and_bounded_format(
    content: bytes, expected: str, media: str
) -> None:
    with pytest.raises(KnowledgeEngineError):
        Rc2WireCodec().upload("dataset", content, expected, media)  # type: ignore[arg-type]


def test_upload_preserves_bytes_without_fixed_business_source_name() -> None:
    original = "  原文\n完整保留  ".encode()
    wire = Rc2WireCodec().upload("dataset", original, sha256(original).hexdigest(), "text/plain")
    assert original in wire.body and b'filename="source.txt"' in wire.body
    assert "原文" not in repr(wire)


@pytest.mark.parametrize(
    "documents", [(), ("",), ("../escape",), ("doc", "doc"), tuple(str(i) for i in range(21))]
)
def test_parse_never_broadens_invalid_document_filter(documents: tuple[str, ...]) -> None:
    with pytest.raises(KnowledgeEngineError):
        Rc2WireCodec().parse("dataset", documents)


@pytest.mark.parametrize(
    "raw",
    [
        b'{"code":0,"code":0,"data":{}}',
        b'{"code":true,"data":{}}',
        b'{"code":0,"data":NaN}',
        b'{"code":0,"data":1e999}',
        b"\xff",
        b"x" * 1_048_577,
    ],
)
def test_operation_rejects_malformed_envelope_as_unverified(raw: bytes) -> None:
    with pytest.raises(KnowledgeEngineError):
        Rc2WireCodec().decode_operation(operation(), Rc2WireResponse(200, raw))


def test_upload_ack_requires_one_exact_dataset_document() -> None:
    codec, op = Rc2WireCodec(), operation("upload_source")
    for data in (
        [],
        [{"id": "one"}, {"id": "two"}],
        [{"id": "one", "dataset_id": "foreign"}],
        [{"id": "one"}],
    ):
        with pytest.raises(KnowledgeEngineError):
            codec.decode_operation(op, response(data), "dataset")
    result = codec.decode_operation(
        op, response([{"id": "one", "dataset_id": "dataset"}]), "dataset"
    )
    assert result.disposition == "acknowledged" and result.document_id == "one"


def test_parse_ack_is_not_a_completion_proof() -> None:
    result = Rc2WireCodec().decode_operation(
        operation("parse_documents"), response(None), "dataset"
    )
    assert result.dataset_id is None and result.document_id is None
    with pytest.raises(ValidationError):
        CompletionMaterial.model_validate({"done": True, "chunk_count": 1})


def test_retrieval_is_exact_bounded_and_has_no_enrichment() -> None:
    req, mappings = request_and_mapping()
    body = json.loads(Rc2WireCodec().retrieve(req, mappings).body)
    assert body["question"] == req.query
    assert body["document_ids"] == ["document-0"] and body["dataset_ids"] == ["dataset"]
    assert body["page_size"] == 2 and body["knn_top_k"] == 64 and body["knn_num_candidates"] == 128
    for key in ("keyword", "highlight", "use_kg", "toc_enhance", "include_knowledge_compilation"):
        assert body[key] is False
    assert body["rerank_id"] == "" and body["cross_languages"] == []


@pytest.mark.parametrize(
    "fault", ["missing", "foreign_generation", "foreign_file", "duplicate_document", "two_datasets"]
)
def test_retrieval_mapping_must_cover_exact_generation(fault: str) -> None:
    req, mappings = request_and_mapping()
    rows = [m.model_dump() for m in mappings]
    if fault == "missing":
        rows.pop()
    elif fault == "foreign_generation":
        rows[0]["generation_id"] = uuid4()
    elif fault == "foreign_file":
        rows[0]["file_id"] = uuid4()
    elif fault == "duplicate_document":
        rows[1]["document_id"] = rows[0]["document_id"]
    else:
        rows[1]["dataset_id"] = "other"
    with pytest.raises(KnowledgeEngineError):
        Rc2WireCodec().retrieve(req, tuple(EngineMapping.model_validate(r) for r in rows))


@pytest.mark.parametrize(
    "fault",
    [
        "foreign_document",
        "foreign_dataset",
        "duplicate",
        "oversize",
        "control",
        "bool_score",
        "unknown_field",
    ],
)
def test_retrieval_rejects_whole_response_and_never_truncates(fault: str) -> None:
    req, mappings = request_and_mapping()
    chunk: dict[str, str | bool] = dict(
        id="chunk", dataset_id="dataset", document_id="document-0", content="  exact\ntext  "
    )
    chunks = [chunk]
    if fault == "foreign_document":
        chunk["document_id"] = "document-1"
    elif fault == "foreign_dataset":
        chunk["dataset_id"] = "other"
    elif fault == "duplicate":
        chunks.append(chunk.copy())
    elif fault == "oversize":
        chunk["content"] = "x" * 16001
    elif fault == "control":
        chunk["content"] = "a\x00b"
    elif fault == "bool_score":
        chunk["similarity"] = True
    else:
        chunk["authority"] = "granted"
    with pytest.raises(KnowledgeEngineError):
        Rc2WireCodec().decode_retrieval(req, mappings, response({"chunks": chunks}))


def test_retrieval_output_preserves_text_source_digest_and_unverified_status() -> None:
    req, mappings = request_and_mapping()
    text = "  原文\n完整保留  "
    out = Rc2WireCodec().decode_retrieval(
        req,
        mappings,
        response(
            {
                "chunks": [
                    dict(id="chunk", dataset_id="dataset", document_id="document-0", content=text)
                ]
            }
        ),
    )
    assert (
        out.passages[0].text == text and out.passages[0].sha256 == req.generation.sources[0].sha256
    )
    assert out.passages[0].provenance == "engine_extracted_unverified"
    assert not out.published and not out.runtime_eligible


@pytest.mark.parametrize("ack", [True, {}, {"success_count": 1}, []])
def test_parse_rejects_unqualified_acknowledgement_aliases(ack: object) -> None:
    with pytest.raises(KnowledgeEngineError, match="invalid_rc2_parse_response"):
        Rc2WireCodec().decode_operation(operation("parse_documents"), response(ack), "dataset")


@pytest.mark.parametrize("labels", [None, {}])
@pytest.mark.parametrize("document_type", [None, "", "text"])
def test_fixed_rc2_public_retrieval_metadata_keeps_exact_unverified_text(
    labels: object, document_type: object
) -> None:
    req, mappings = request_and_mapping()
    text = "  原文\n完整保留  "
    raw = {
        "chunks": [{
            "id": "chunk", "dataset_id": "dataset", "document_id": "document-0",
            "content": text, "content_ltks": "source tokens", "document_keyword": "source.md",
            "image_id": "", "positions": [], "doc_type_kwd": document_type,
            "important_keywords": [], "mom_id": "", "row_id": None, "tag_kwd": [],
            "similarity": 0.8, "term_similarity": 0.7, "vector_similarity": 0.9,
        }],
        "doc_aggs": None, "labels": labels, "total": 1,
    }
    observed = Rc2WireCodec().decode_retrieval(req, mappings, response(raw))
    passage = observed.passages[0]
    assert passage.text == text
    assert passage.source_id == req.generation.sources[0].id
    assert passage.sha256 == req.generation.sources[0].sha256
    assert set(passage.model_dump()) == {
        "reference", "source_id", "file_id", "sha256", "text", "provenance"
    }
    assert passage.provenance == "engine_extracted_unverified"
    assert not hasattr(observed, "labels")


@pytest.mark.parametrize("labels", [[], "", False, 0, {"tag": 0.1}, {"text": "invented"}])
def test_retrieval_only_accepts_empty_label_metadata(labels: object) -> None:
    req, mappings = request_and_mapping()
    with pytest.raises(KnowledgeEngineError, match="invalid_rc2_retrieval_response"):
        Rc2WireCodec().decode_retrieval(req, mappings, response({"chunks": [], "labels": labels}))


@pytest.mark.parametrize("change", [
    {"doc_type_kwd": "table"}, {"doc_type_kwd": "image"}, {"doc_type_kwd": ["text"]},
    {"doc_type_kwd": {"text": "invented"}}, {"doc_type_kwd": False},
    {"mom_id": "parent"}, {"mom_id": None}, {"mom_id": []},
    {"row_id": 0}, {"row_id": "row"}, {"row_id": []},
    {"_index": "ragflow_" + "a" * 32}, {"unknown": "value"},
    {"document_id": "other"}, {"dataset_id": "other"},
])
def test_public_retrieval_metadata_cannot_admit_parent_rows_or_foreign_sources(
    change: dict[str, object],
) -> None:
    req, mappings = request_and_mapping()
    chunk = {
        "id": "chunk", "dataset_id": "dataset", "document_id": "document-0",
        "content": "exact source", "doc_type_kwd": "text", "mom_id": "", "row_id": None,
    } | change
    with pytest.raises(KnowledgeEngineError, match="invalid_rc2_chunk"):
        Rc2WireCodec().decode_retrieval(
            req, mappings, response({"chunks": [chunk], "labels": {}})
        )
