"""Pure fixed-source rc2 readback qualification; no engine/model/admission calls."""

import copy
from dataclasses import replace
from hashlib import sha256
from uuid import uuid4

import pytest
from test_content_live_rc2 import response

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content.live_domain import EngineMapping
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_readback import Rc2ReadbackCodec, validate_exact_text
from agent_platform_api.knowledge_engine.rc2_source_mapping import (
    derive_markdown_mapping,
    link_original_quote,
    validate_mapped_markdown,
)

SOURCE = "# 原文\r\n设备报修\n".encode()


def mapping():
    return EngineMapping(
        generation_id=uuid4(),
        source_id=uuid4(),
        file_id=uuid4(),
        sha256=sha256(SOURCE).hexdigest(),
        operation_id=uuid4(),
        dataset_id="dataset",
        document_id="document",
    )


def payload():
    return {
        "total": 2,
        "doc": {
            "id": "document",
            "dataset_id": "dataset",
            "chunk_method": "general",
            "pipeline_id": "",
            "ingestion_status": "COMPLETED",
            "status": "1",
            "chunk_count": 2,
        },
        "chunks": [
            {"chunk_id": "one", "content_with_weight": "# 原文\r\n", "available": True},
            {"chunk_id": "two", "content_with_weight": "设备报修\n", "available": True},
        ],
    }


@pytest.mark.parametrize("media", ["text/plain", "text/markdown"])
def test_exact_original_partition_is_measured_but_not_a_qualification(media):
    codec, identity = Rc2ReadbackCodec(), mapping()
    wire = codec.request(identity)
    assert wire.method == "GET" and wire.body == b""
    assert wire.path == "/api/v1/datasets/dataset/documents/document/chunks?page=1&page_size=20"
    observed = codec.decode(identity, response(payload()))
    measured = validate_exact_text(SOURCE, media, observed)
    assert measured.source_digest == identity.sha256 and measured.chunk_count == 2
    assert not hasattr(measured, "runtime_eligible") and not hasattr(measured, "qualification")


@pytest.mark.parametrize(
    "change",
    [
        {"total": True},
        {"total": 21},
        {"total": 1},
        {"chunks": []},
        {"extra": "unknown"},
    ],
)
def test_incomplete_or_nonclosed_readback_rejects(change):
    with pytest.raises(KnowledgeEngineError):
        Rc2ReadbackCodec().decode(mapping(), response(payload() | change))


@pytest.mark.parametrize(
    "change",
    [
        {"id": "foreign"},
        {"dataset_id": "foreign"},
        {"chunk_method": "naive"},
        {"pipeline_id": "other"},
        {"ingestion_status": "RUNNING"},
        {"status": "0"},
        {"chunk_count": True},
        {"chunk_count": 3},
    ],
)
def test_status_or_foreign_document_is_never_completion(change):
    raw = payload()
    raw["doc"].update(change)
    with pytest.raises(KnowledgeEngineError):
        Rc2ReadbackCodec().decode(mapping(), response(raw))


@pytest.mark.parametrize(
    "change",
    [
        {"available": False},
        {"available": 1},
        {"image_id": "image"},
        {"raptor_kwd": ["summary"]},
        {"question_kwd": ["enriched"]},
        {"content_with_weight": "x" * 16001},
        {"content_with_weight": "\x00"},
        {"chunk_id": "../escape"},
        {"provider_key": "never accepted"},
    ],
)
def test_nonoriginal_disabled_or_invalid_chunk_rejects(change):
    raw = payload()
    raw["chunks"][0].update(change)
    with pytest.raises(KnowledgeEngineError):
        Rc2ReadbackCodec().decode(mapping(), response(raw))


@pytest.mark.parametrize(
    "transform",
    [
        lambda chunks: chunks[::-1],
        lambda chunks: (chunks[0].replace("\r\n", "\n"), chunks[1]),
        lambda chunks: (chunks[0].replace("# ", ""), chunks[1]),
        lambda chunks: (chunks[0], chunks[1].rstrip()),
        lambda chunks: (chunks[0], chunks[1] + " invented"),
    ],
)
def test_fidelity_never_normalizes_strips_truncates_or_reorders(transform):
    observed = Rc2ReadbackCodec().decode(mapping(), response(payload()))
    with pytest.raises(KnowledgeEngineError, match="fidelity_mismatch"):
        validate_exact_text(
            SOURCE, "text/markdown", replace(observed, chunks=transform(observed.chunks))
        )


def test_duplicate_chunk_and_changed_source_are_rejected():
    raw = copy.deepcopy(payload())
    raw["chunks"][1]["chunk_id"] = "one"
    with pytest.raises(KnowledgeEngineError):
        Rc2ReadbackCodec().decode(mapping(), response(raw))
    observed = Rc2ReadbackCodec().decode(mapping(), response(payload()))
    with pytest.raises(KnowledgeEngineError):
        validate_exact_text(b"changed source", "text/plain", observed)


METADATA = {"_index": "ragflow_" + "a" * 32, "doc_type_kwd": "text"}


def test_real_rc2_text_metadata_shape_preserves_full_original_mapping():
    # Synthetic source with the observed 116 -> 114 byte shape; no retained tenant/text.
    source = b"# Title\n\n" + b"x" * 106 + b"\n"
    extracted = "# Title\n" + "x" * 106
    identity = mapping().model_copy(update={"sha256": sha256(source).hexdigest()})
    raw = payload()
    raw["total"] = raw["doc"]["chunk_count"] = 1
    raw["chunks"] = [{"chunk_id": "one", "content_with_weight": extracted,
                      "available": True, **METADATA}]
    observed = Rc2ReadbackCodec().decode(identity, response(raw))
    declared = derive_markdown_mapping(
        source, identity.sha256,
        ExactConfigurationReference(id=uuid4(), revision=1, sha256="b" * 64),
    )
    measured = validate_mapped_markdown(source, declared, observed)
    assert (measured.source_bytes, measured.extracted_bytes, measured.chunk_count) == (116, 114, 1)
    assert observed.chunks == (extracted,) and observed.chunk_ids == ("one",)
    assert not hasattr(observed, "_index") and not hasattr(observed, "doc_type_kwd")
    link_original_quote(source, declared, 0, 116, source.decode())
    with pytest.raises(KnowledgeEngineError, match="fidelity_mismatch"):
        validate_exact_text(source, "text/markdown", observed)
    with pytest.raises(KnowledgeEngineError):
        validate_mapped_markdown(source, declared, replace(observed, chunks=(extracted + "x",)))


@pytest.mark.parametrize(
    "metadata", [{"_index": METADATA["_index"]}, {"doc_type_kwd": "text"}, METADATA]
)
def test_source_routing_metadata_is_optional_and_not_source_content(metadata):
    raw = payload()
    for chunk in raw["chunks"]:
        chunk.update(metadata)
    observed = Rc2ReadbackCodec().decode(mapping(), response(raw))
    measured = validate_exact_text(SOURCE, "text/plain", observed)
    assert measured.source_digest == sha256(SOURCE).hexdigest()


@pytest.mark.parametrize("change", [
    {"_index": None}, {"_index": True}, {"_index": 1}, {"_index": []},
    {"_index": ""}, {"_index": "ragflow_"}, {"_index": "ragflow_" + "a" * 33},
    {"_index": "ragflow_" + "A" * 32}, {"_index": "other_" + "a" * 32},
    {"_index": "ragflow_" + "a" * 32 + "\n"},
    {"doc_type_kwd": "image"}, {"doc_type_kwd": "table"}, {"doc_type_kwd": ["text"]},
    {"doc_type_kwd": {"text": "invented"}}, {"doc_type_kwd": True},
    {"question_kwd": ["enriched"]}, {"raptor_kwd": ["summary"]}, {"toc_kwd": "toc"},
    {"unknown_metadata": "value"}, {"image_id": "image"},
])
def test_known_text_metadata_does_not_allow_other_routing_or_enrichment(change):
    raw = payload()
    for chunk in raw["chunks"]:
        chunk.update(METADATA)
    raw["chunks"][0].update(change)
    with pytest.raises(KnowledgeEngineError, match="invalid_rc2_source_chunk"):
        Rc2ReadbackCodec().decode(mapping(), response(raw))


def test_inconsistent_index_names_reject_the_whole_response():
    raw = payload()
    for chunk in raw["chunks"]:
        chunk.update(METADATA)
    raw["chunks"][1]["_index"] = "ragflow_" + "b" * 32
    with pytest.raises(KnowledgeEngineError, match="invalid_rc2_source_chunk"):
        Rc2ReadbackCodec().decode(mapping(), response(raw))


@pytest.mark.parametrize("field", ["id", "dataset_id"])
def test_known_routing_metadata_cannot_substitute_for_exact_document_binding(field):
    raw = payload()
    for chunk in raw["chunks"]:
        chunk.update(METADATA)
    raw["doc"][field] = "foreign"
    with pytest.raises(KnowledgeEngineError, match="invalid_rc2_document_readback"):
        Rc2ReadbackCodec().decode(mapping(), response(raw))
