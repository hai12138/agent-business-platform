"""Pure fixed-source rc2 readback qualification; no engine/model/admission calls."""

import copy
from dataclasses import replace
from hashlib import sha256
from uuid import uuid4

import pytest
from test_content_live_rc2 import response

from agent_platform_api.content.live_domain import EngineMapping
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_readback import Rc2ReadbackCodec, validate_exact_text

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
