"""Fixed public response shapes, offline only; no engine or completion evidence."""

import json
import socket
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.ragflow import (
    RESPONSE_MAX_BYTES,
    RagflowDataset,
    RagflowDocument,
)
from agent_platform_api.knowledge_engine.ragflow_document_status import (
    DocumentStatusObservation,
    RagflowDocumentStatusCodec,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(*args: object, **kwargs: object) -> None:
        raise AssertionError("offline qualification must not use a network")

    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket.socket, "connect_ex", reject)
    monkeypatch.setattr(socket, "create_connection", reject)


@pytest.fixture
def codec() -> RagflowDocumentStatusCodec:
    return RagflowDocumentStatusCodec(
        RagflowDataset(
            generation_id=uuid4(),
            dataset_id="known_dataset",
            documents=(RagflowDocument(source_id=uuid4(), document_id="known_document"),),
        )
    )


def response(**changes: object) -> dict[str, Any]:
    # Fixed get_cls_model_fields + get_by_kb_id joins/metadata + public map_doc_keys.
    # The older HTTP example omits five fields which the real list always selects.
    document = {
        "id": "known_document",
        "dataset_id": "known_dataset",
        "run": "UNSTART",
        "source_type": "local",
        "status": "1",
        "name": "not-public.txt",
        "chunk_count": 0,
        "token_count": 0,
        "chunk_method": "naive",
        "pipeline_id": "private-pipeline",
        "pipeline_name": "PRIVATE-PIPELINE-NAME",
        "nickname": "PRIVATE-CREATOR-NAME",
        "suffix": "txt",
        "meta_fields": {"private-label": ["PRIVATE-METADATA"]},
        "create_date": "Mon, 14 Oct 2024 09:11:01 GMT",
        "create_time": 1728897061948,
        "created_by": "private-user",
        "location": "private/path",
        "parser_config": {"chunk_token_count": 128, "delimiter": "\n"},
        "process_begin_at": None,
        "process_duration": 0.0,
        "progress": 0.0,
        "progress_msg": "PRIVATE-UPSTREAM-DETAIL",
        "size": 7,
        "thumbnail": None,
        "type": "doc",
        "update_date": "Mon, 14 Oct 2024 09:11:01 GMT",
        "update_time": 1728897061948,
    }
    document.update(changes)
    return {"code": 0, "message": "success", "data": {"docs": [document], "total": 1}}


def decode(codec: RagflowDocumentStatusCodec, raw: dict[str, Any]) -> DocumentStatusObservation:
    return codec.decode(codec.mapping.documents[0].source_id, 200, json.dumps(raw).encode())


def test_get_is_exact_known_document_and_never_download_or_name_lookup(
    codec: RagflowDocumentStatusCodec,
) -> None:
    encoded = codec.encode(codec.mapping.documents[0].source_id)
    assert encoded.method == "GET"
    target = urlsplit(encoded.path)
    assert target.path == "/api/v1/datasets/known_dataset/documents"
    assert parse_qs(target.query) == {"id": ["known_document"], "page": ["1"], "page_size": ["1"]}
    assert "known_document" not in repr(encoded) and "known_dataset" not in repr(encoded)
    with pytest.raises(KnowledgeEngineError, match="mapping_mismatch"):
        codec.encode(uuid4())
    with pytest.raises(KnowledgeEngineError, match="mapping_mismatch"):
        codec.decode(uuid4(), 200, json.dumps(response()).encode())


@pytest.mark.parametrize("run", ["UNSTART", "RUNNING", "CANCEL", "DONE", "FAIL", "SCHEDULE"])
def test_all_states_remain_unverified_and_cannot_authorize_completion_or_retry(
    codec: RagflowDocumentStatusCodec, run: str
) -> None:
    observed = decode(codec, response(run=run))
    assert observed.run == run and observed.generation_id == codec.mapping.generation_id
    assert observed.source_id == codec.mapping.documents[0].source_id
    assert observed.provenance == "engine_status_unverified"
    assert observed.completion_proven is observed.runtime_eligible is False
    projected = observed.model_dump_json()
    for private in (
        "known_document",
        "known_dataset",
        "PRIVATE-UPSTREAM",
        "private-pipeline",
        "PRIVATE-PIPELINE",
        "PRIVATE-CREATOR",
        "PRIVATE-METADATA",
        "meta_fields",
        "suffix",
        "not-public",
        "progress",
    ):
        assert private not in projected
    with pytest.raises(ValidationError):
        DocumentStatusObservation.model_validate(
            observed.model_dump() | {"completion_proven": True}
        )
    assert not any(hasattr(codec, name) for name in ("upload", "parse", "retry", "complete"))


def test_nullable_left_join_metadata_is_accepted_but_not_projected(
    codec: RagflowDocumentStatusCodec,
) -> None:
    observed = decode(codec, response(pipeline_id=None, pipeline_name=None, nickname=None))
    assert observed.model_dump() == {
        "generation_id": codec.mapping.generation_id,
        "source_id": codec.mapping.documents[0].source_id,
        "run": "UNSTART",
        "provenance": "engine_status_unverified",
        "completion_proven": False,
        "runtime_eligible": False,
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "foreign"},
        {"dataset_id": "foreign"},
        {"id": None},
        {"dataset_id": None},
        {"source_type": "web"},
        {"status": "0"},
        {"run": "3"},
        {"run": 3},
        {"run": "unknown"},
        {"run": True},
        {"run": None},
        {"run": []},
        {"knowledgebase_id": "known_dataset"},
        # Present in the upstream model, but absent from this public list projection.
        {"content_hash": "unreviewed-source-proof"},
        {"unknown": "negative proof"},
        {"progress": float("nan")},
        {"progress": float("inf")},
    ],
)
def test_foreign_stale_example_and_unreviewed_fields_reject(
    codec: RagflowDocumentStatusCodec, changes: dict[str, Any]
) -> None:
    with pytest.raises(KnowledgeEngineError, match="invalid_knowledge_engine_response"):
        decode(codec, response(**changes))


@pytest.mark.parametrize(
    "mutation",
    [
        "empty",
        "duplicate",
        "foreign_extra",
        "total_zero",
        "total_many",
        "total_bool",
        "docs_object",
        "missing_run",
        "missing_source",
        "stale_field",
        "engine_error",
        "envelope_field",
        "data_field",
        "missing_data",
    ],
)
def test_no_partial_or_missing_document_becomes_no_effect(
    codec: RagflowDocumentStatusCodec, mutation: str
) -> None:
    raw = response()
    data, doc = raw["data"], raw["data"]["docs"][0]
    if mutation == "empty":
        data["docs"] = []
    elif mutation in ("duplicate", "foreign_extra"):
        data["docs"].append(doc | {"id": "foreign" if mutation == "foreign_extra" else doc["id"]})
    elif mutation.startswith("total_"):
        data["total"] = {"total_zero": 0, "total_many": 2, "total_bool": True}[mutation]
    elif mutation == "docs_object":
        data["docs"] = doc
    elif mutation == "missing_run":
        del doc["run"]
    elif mutation == "missing_source":
        del doc["source_type"]
    elif mutation == "stale_field":
        doc["knowledgebase_id"] = doc.pop("dataset_id")
    elif mutation == "engine_error":
        raw.update(code=102, message="PRIVATE-UPSTREAM-DETAIL")
    elif mutation == "envelope_field":
        raw["unexpected"] = True
    elif mutation == "data_field":
        data["unexpected"] = True
    else:
        del raw["data"]
    with pytest.raises(KnowledgeEngineError) as error:
        decode(codec, raw)
    assert "PRIVATE" not in str(error.value) and "known_" not in str(error.value)


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"\xff",
        b"null",
        b"[]",
        b'{"code":0,"code":0}',
        b'{"code":true,"data":{}}',
        b'{"code":0,"data":{"docs":[],"total":1e999}}',
        b" " * (RESPONSE_MAX_BYTES + 1),
        b"[" * 2000 + b"]" * 2000,
    ],
)
def test_untrusted_json_is_bounded(codec: RagflowDocumentStatusCodec, body: bytes) -> None:
    with pytest.raises(KnowledgeEngineError):
        codec.decode(codec.mapping.documents[0].source_id, 200, body)


@pytest.mark.parametrize("status", [True, 0, 201, 204, 400, 401, 403, 404, 500, 503])
def test_http_error_never_proves_upload_or_parse_outcome(
    codec: RagflowDocumentStatusCodec, status: int
) -> None:
    with pytest.raises(KnowledgeEngineError, match="http_failure"):
        codec.decode(codec.mapping.documents[0].source_id, status, json.dumps(response()).encode())
