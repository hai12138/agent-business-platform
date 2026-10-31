"""Offline candidate rc2 checks; these do not qualify or admit the real engine."""

import json
import socket
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.domain import AssetRecord, ContentError, SourceRecord
from agent_platform_api.content.ragflow_index import RagflowIndexService
from agent_platform_api.content.service import ContentService
from agent_platform_api.knowledge_engine.ragflow_rc2 import RagflowRC2Client, RagflowRC2Error


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(*args: object, **kwargs: object) -> None:
        raise AssertionError("candidate qualification tests must stay offline")

    monkeypatch.setattr(socket, "create_connection", reject)
    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket.socket, "connect_ex", reject)


def passage(**changes: Any) -> dict[str, Any]:
    return {
        "id": "chunk_a",
        "dataset_id": "dataset_a",
        "document_id": "document_a",
        "content": "  原文\r\n\t报修单提交后交设备管理员处理。  ",
        "similarity": 0.7,
        **changes,
    }


class ClientDouble(RagflowRC2Client):
    def __init__(self, response: Any) -> None:
        super().__init__("https://localhost", "offline-fixture")
        self.response = response
        self.calls: list[tuple[str, str, Any]] = []

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        content_type: str = "application/json",
    ) -> Any:
        self.calls.append((method, path, json.loads(body) if body else None))
        return self.response


def retrieve(client: RagflowRC2Client, **changes: Any) -> list[dict[str, Any]]:
    arguments: dict[str, Any] = {
        "dataset_id": "dataset_a",
        "document_ids": ["document_a"],
        "question": "  报修单提交后由谁处理？  ",
        "rerank_id": "",
        "limit": 2,
        **changes,
    }
    return client.retrieve(**arguments)


def test_rc2_dataset_uses_general_parser() -> None:
    client = ClientDouble({"id": "dataset_a"})
    assert client.create_dataset("离线候选验证") == "dataset_a"
    method, path, body = client.calls[0]
    assert (method, path) == ("POST", "/api/v1/datasets")
    assert body["parser_id"] == "general"
    assert "chunk_method" not in body


def test_retrieval_is_explicitly_scoped_bounded_and_disables_auxiliary_models() -> None:
    original = passage()
    client = ClientDouble({"chunks": [original]})
    assert retrieve(client) == [original]
    method, path, body = client.calls[0]
    assert (method, path) == ("POST", "/api/v1/retrieval")
    assert body["dataset_ids"] == ["dataset_a"]
    assert body["document_ids"] == ["document_a"]
    assert body["question"] == "  报修单提交后由谁处理？  "
    assert body["page"] == 1 and body["page_size"] == 2
    assert body["knn_top_k"] == 64 and body["knn_num_candidates"] == 128
    assert body["rerank_candidates_count"] == 64
    for key in ("keyword", "highlight", "use_kg", "toc_enhance", "include_knowledge_compilation"):
        assert body[key] is False
    assert body["cross_languages"] == [] and body["rerank_id"] == ""
    assert "user_id" not in body and "metadata_condition" not in body


@pytest.mark.parametrize(
    "changes",
    [
        {"dataset_id": ""},
        {"dataset_id": "foreign/path"},
        {"document_ids": []},
        {"document_ids": ["document_a", "document_a"]},
        {"document_ids": ["document_a", None]},
        {"document_ids": [f"document_{n}" for n in range(21)]},
        {"question": " "},
        {"question": "问" * 501},
        {"limit": True},
        {"limit": 0},
        {"limit": 21},
    ],
)
def test_invalid_scope_or_bounds_reject_before_request(changes: dict[str, Any]) -> None:
    client = ClientDouble({"chunks": []})
    with pytest.raises(RagflowRC2Error, match="ragflow_invalid_request"):
        retrieve(client, **changes)
    assert client.calls == []


@pytest.mark.parametrize(
    "chunks",
    [
        [passage(), passage(id="foreign", dataset_id="dataset_b")],
        [passage(), passage(id="foreign", document_id="document_b")],
        [passage(), passage()],
        [passage(id="")],
        [passage(id="unsafe/path")],
        [passage(content=" ")],
        [passage(content=None)],
        [passage(content="原文\x00")],
        [passage(content="原" * 16001)],
        [passage(similarity=float("nan"))],
        [passage(similarity=float("inf"))],
        [passage(similarity=True)],
        [passage(), None],
        [passage(id=str(n)) for n in range(3)],
        None,
    ],
)
def test_any_invalid_hit_rejects_the_whole_response(chunks: Any) -> None:
    client = ClientDouble({"chunks": chunks})
    with pytest.raises(RagflowRC2Error, match="ragflow_invalid_response"):
        retrieve(client)
    assert len(client.calls) == 1


def test_empty_and_maximum_candidate_passage_are_not_rewritten() -> None:
    assert retrieve(ClientDouble({"chunks": []})) == []
    original = passage(content="原" * 16000, similarity=None)
    assert retrieve(ClientDouble({"chunks": [original]})) == [original]


class ResponseDouble:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> "ResponseDouble":
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def read(self, limit: int) -> bytes:
        return self.body[:limit]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (b'{"code":0,"data":{"dataset_id":"foreign","dataset_id":"allowed"}}',
         "ragflow_invalid_response"),
        (b'{"code":0,"data":{"score":NaN}}', "ragflow_invalid_response"),
        (b'{"code":0,"data":{"score":1e999}}', "ragflow_invalid_response"),
        (b'{"code":0,"data":"\xff"}', "ragflow_invalid_response"),
        (b'{"data":{}}', "ragflow_rejected"),
        (b'{"code":false,"data":{}}', "ragflow_rejected"),
        (b" " * 1048577, "ragflow_response_too_large"),
    ],
)
def test_http_json_rejects_ambiguous_nonfinite_and_unbounded_payloads(
    monkeypatch: pytest.MonkeyPatch, body: bytes, code: str
) -> None:
    monkeypatch.setattr(
        "agent_platform_api.knowledge_engine.ragflow_rc2.urlopen",
        lambda *args, **kwargs: ResponseDouble(body),
    )
    client = RagflowRC2Client("https://localhost", "offline-fixture")
    with pytest.raises(RagflowRC2Error, match=code):
        client._request("GET", "/offline")


class ContentDouble:
    def __init__(self, value: AssetRecord) -> None:
        self.value = value
        self.reads: list[tuple[str, str]] = []

    def asset(self, identity: UUID, actor: Subject, trace: UUID) -> AssetRecord:
        assert identity == self.value.id
        return self.value

    def require(
        self, actor: Subject, kind: str, action: str, identity: UUID, environment: str, trace: UUID
    ) -> None:
        self.reads.append((kind, action))


class IndexDouble(RagflowIndexService):
    def __init__(self, value: AssetRecord) -> None:
        self.access = ContentDouble(value)
        self.content = cast(ContentService, self.access)
        self.engine = ClientDouble({"chunks": [passage()]})
        self.rows = [
            {
                "source_id": source.id,
                "file_id": source.file_id,
                "sha256": source.sha256,
                "dataset_id": "dataset_a",
                "document_id": "document_a",
            }
            for source in value.sources
        ]

    def _client(self) -> RagflowRC2Client:
        return self.engine

    def _observe(
        self, asset: AssetRecord, client: RagflowRC2Client | None = None
    ) -> dict[str, Any]:
        return {"ready": True}

    def _bindings(self, asset_id: UUID, revision: int) -> list[dict[str, Any]]:
        return self.rows

    def run(self, query: str = "  谁处理？  ", limit: int = 2) -> dict[str, Any]:
        return self.retrieve(
            self.access.value.id, query, limit, Subject(uuid4(), SubjectKind.HUMAN), uuid4()
        )


@pytest.fixture
def index() -> IndexDouble:
    asset = AssetRecord(
        id=uuid4(), environment="TEST", owner_id=uuid4(), revision=2, selected_revision=2,
        name="离线候选", description="", disabled=False, created_at=datetime.now(UTC),
        actor_id=uuid4(), trace_id=uuid4(), reason="离线资格验证",
        sources=(SourceRecord(id=uuid4(), file_id=uuid4(), sha256="a" * 64,
                              label="报修说明.md", position=0),),
    )
    return IndexDouble(asset)


def test_projection_preserves_exact_original_and_uses_only_platform_source_label(
    index: IndexDouble,
) -> None:
    original = "  " + "原" * 3994 + "\r\n\t "
    index.engine.response = {"chunks": [passage(content=original)]}
    assert index.run() == {
        "revision": 2,
        "hits": [{"label": "报修说明.md", "text": original, "score": 0.7}],
    }
    assert index.engine.calls[0][2]["question"] == "  谁处理？  "
    assert index.access.reads == [("knowledge_asset", "read")]


def test_projection_rejects_oversize_original_instead_of_truncating(index: IndexDouble) -> None:
    index.engine.response = {"chunks": [passage(), passage(id="chunk_b", content="原" * 4001)]}
    with pytest.raises(ContentError, match="ragflow_response_too_large") as caught:
        index.run()
    assert caught.value.status == 503


@pytest.mark.parametrize("change", ["missing", "file", "sha", "source", "duplicate", "dataset"])
def test_inexact_current_source_mapping_never_calls_retrieval(
    index: IndexDouble, change: str
) -> None:
    if change == "missing":
        index.rows.clear()
    elif change == "file":
        index.rows[0]["file_id"] = uuid4()
    elif change == "sha":
        index.rows[0]["sha256"] = "b" * 64
    elif change == "source":
        index.rows[0]["source_id"] = uuid4()
    elif change == "duplicate":
        index.rows.append(deepcopy(index.rows[0]))
    elif change == "dataset":
        index.rows[0]["dataset_id"] = None
    with pytest.raises(ContentError, match="ragflow_invalid_mapping"):
        index.run()
    assert index.engine.calls == []


@pytest.mark.parametrize(("query", "limit"), [(" ", 1), ("问" * 501, 1), ("问", 11), ("问", True)])
def test_service_retains_existing_request_envelope(
    index: IndexDouble, query: str, limit: int
) -> None:
    with pytest.raises(ContentError, match="invalid_content_input") as caught:
        index.run(query, limit)
    assert caught.value.status == 422 and index.engine.calls == []


def test_foreign_document_does_not_fall_back_to_asset_name(index: IndexDouble) -> None:
    index.engine.response = {"chunks": [passage(document_id="unknown_document")]}
    with pytest.raises(ContentError, match="ragflow_invalid_response") as caught:
        index.run()
    assert caught.value.status == 503
