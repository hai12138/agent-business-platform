import json
from uuid import uuid4

import pytest
from test_knowledge_execution_sources import document

from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.normal_rc2 import NormalRc2Codec, projection_filename
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireResponse


def response(data: object) -> Rc2WireResponse:
    return Rc2WireResponse(200, json.dumps({"code": 0, "data": data}).encode())


def test_upload_contains_exact_projection_and_stable_file_identity() -> None:
    value = document("PDF derived text\n第二页")
    value = value.model_copy(update={"source_sha256": "a" * 64, "original_bytes": False})
    request = NormalRc2Codec().upload_projection("dataset1", value)
    assert value.text.encode() in request.body
    assert projection_filename(value.file_id).encode() in request.body
    assert b"Content-Type: text/plain" in request.body
    assert request.path == "/api/v1/datasets/dataset1/documents"
    assert b"application/pdf" not in request.body


def test_upload_readback_rejects_other_document_name_and_dataset() -> None:
    value = document("原文")
    codec = NormalRc2Codec()
    valid = {"id": "doc1", "dataset_id": "data1", "name": projection_filename(value.file_id)}
    assert codec.document_id("data1", value, response([valid])) == "doc1"
    for changes in ({"name": "other.txt"}, {"dataset_id": "another"}):
        with pytest.raises(KnowledgeEngineError):
            codec.document_id("data1", value, response([{**valid, **changes}]))


def test_new_commands_have_distinct_dataset_names_without_changing_old_source_id() -> None:
    codec = NormalRc2Codec()
    first = codec.create_dataset(uuid4(), "installed-embedding")
    second = codec.create_dataset(uuid4(), "installed-embedding")
    assert json.loads(first.body)["name"] != json.loads(second.body)["name"]
    assert json.loads(first.body)["parser_id"] == "general"


def test_dataset_ack_must_name_the_original_command() -> None:
    command_id = uuid4()
    codec = NormalRc2Codec()
    assert (
        codec.dataset_id(
            command_id, response({"id": "data1", "name": "knowledge-command-" + str(command_id)})
        )
        == "data1"
    )
    with pytest.raises(KnowledgeEngineError):
        codec.dataset_id(command_id, response({"id": "data1", "name": "another-command"}))


def test_create_uses_tenant_model_id_and_readback_accepts_only_its_pinned_display() -> None:
    codec, identity = NormalRc2Codec(), uuid4()
    name = "model@instance@provider"
    with pytest.raises(KnowledgeEngineError):
        codec.create_dataset(identity, name)
    assert (
        json.loads(codec.create_dataset(identity, "tenant-model-id").body)["embedding_model"]
        == "tenant-model-id"
    )
    observed = Rc2WireResponse(
        200,
        json.dumps(
            {
                "code": 0,
                "total_datasets": 1,
                "data": [
                    {
                        "id": "dataset1",
                        "name": "knowledge-command-" + str(identity),
                        "embedding_model": name,
                        "parser_id": "general",
                    }
                ],
            }
        ).encode(),
    )
    with pytest.raises(KnowledgeEngineError):
        codec.recovered_dataset(identity, "tenant-model-id", observed)
    assert codec.recovered_dataset(identity, "tenant-model-id", observed, embedding_display=name)
    with pytest.raises(KnowledgeEngineError):
        codec.recovered_dataset(identity, "tenant-model-id", observed, embedding_display="another")


def test_parse_progress_never_implies_completed_readback() -> None:
    codec = NormalRc2Codec()
    data = {"id": "doc1", "dataset_id": "data1", "status": "1", "ingestion_status": "RUNNING"}
    assert codec.decode_status("data1", "doc1", response({"total": 1, "docs": [data]})) == "RUNNING"
    with pytest.raises(KnowledgeEngineError, match="incomplete"):
        codec.decode_chunks("data1", "doc1", 1, response({"total": 1, "chunks": [], "doc": data}))


def test_chunk_pages_require_exact_total_and_terminal_document() -> None:
    codec = NormalRc2Codec()
    document_row = {
        "id": "doc1",
        "dataset_id": "data1",
        "status": "1",
        "ingestion_status": "COMPLETED",
        "chunk_method": "general",
        "chunk_count": 21,
    }
    chunk = {"chunk_id": "chunk21", "content_with_weight": "Second page", "available": True}
    body = {"total": 21, "chunks": [chunk], "doc": document_row}
    page = codec.decode_chunks("data1", "doc1", 2, response(body))
    assert page.total == 21 and page.page == 2 and page.texts == ("Second page",)
    with pytest.raises(KnowledgeEngineError):
        codec.decode_chunks("data1", "doc1", 1, response(body))
    with pytest.raises(KnowledgeEngineError):
        codec.decode_chunks("data1", "other", 2, response(body))
    assert codec.chunks("data1", "doc1", 2).path.endswith("page=2&page_size=20")


@pytest.mark.parametrize("page", [0, True, 51])
def test_page_bounds(page: int) -> None:
    with pytest.raises(KnowledgeEngineError):
        NormalRc2Codec().chunks("data1", "doc1", page)


@pytest.mark.parametrize("status", ["CREATED", "SCHEDULED", "STOPPING", "STOPPED", "FAILED"])
def test_exact_selected_rc2_task_states_are_observations(status: str) -> None:
    doc = {"id": "doc1", "dataset_id": "data1", "status": "1", "ingestion_status": status}
    assert (
        NormalRc2Codec().decode_status("data1", "doc1", response({"total": 1, "docs": [doc]}))
        == status
    )


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        ({"ingestion_status": "RUNNING", "progress": 0.42}, ("RUNNING", 42, None)),
        ({"ingestion_status": "RUNNING", "progress": 1.7}, ("RUNNING", 100, None)),
        ({"ingestion_status": "RUNNING"}, ("RUNNING", None, None)),
        ({"ingestion_status": "RUNNING", "progress": True}, ("RUNNING", None, None)),
        ({"ingestion_status": "RUNNING", "progress": "x"}, ("RUNNING", None, None)),
        ({"ingestion_status": "COMPLETED", "progress": 1.0}, ("COMPLETED", 100, None)),
        ({"ingestion_status": "COMPLETED", "progress": -1}, ("COMPLETED", 100, None)),
        ({"ingestion_status": "RUNNING", "progress": -1}, ("FAILED", None, "engine")),
        (
            {"ingestion_status": "FAILED", "progress": 0.1, "progress_msg": "boom"},
            ("FAILED", 10, "engine"),
        ),
        (
            {
                "ingestion_status": "RUNNING",
                "progress": -1,
                "progress_msg": "Tokenizer: encode: vLLM embeddings API error: 503",
            },
            ("FAILED", None, "embedding"),
        ),
        (
            {
                "ingestion_status": "FAILED",
                "progress_msg": "Generate embedding ... then parse error",
            },
            ("FAILED", None, "engine"),
        ),
    ],
)
def test_rc2_progress_is_read_from_its_own_fields_and_failures_are_classified(
    record: dict[str, object], expected: tuple[str, int | None, str | None]
) -> None:
    doc = {"id": "doc1", "dataset_id": "data1", "status": "1", **record}
    seen = NormalRc2Codec().decode_progress("data1", "doc1", response({"total": 1, "docs": [doc]}))
    assert (seen.status, seen.percent, seen.failure) == expected
    assert "boom" not in repr(seen) and "503" not in repr(seen)
