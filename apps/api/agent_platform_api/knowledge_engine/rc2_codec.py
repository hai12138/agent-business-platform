"""Independent rc2 public-wire codec. No network, credential, environment or old codec."""

import json
import re
import unicodedata
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any, Literal
from uuid import UUID

from agent_platform_api.content.domain import digest
from agent_platform_api.content.live_domain import EngineMapping, LiveOperation, OperationResult

from .domain import EngineRequest, ExtractedPassage, KnowledgeEngineError, RetrievalObservation
from .ragflow_rc2 import _constant, _number, _object

_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def _id(value: object) -> str:
    if not isinstance(value, str) or _ID.fullmatch(value) is None:
        raise KnowledgeEngineError("invalid_rc2_identity")
    return value


@dataclass(frozen=True)
class Rc2WireRequest:
    method: Literal["POST", "GET", "DELETE"]
    path: str
    body: bytes = field(default=b"", repr=False)
    content_type: str = "application/json"

    def digest(self) -> str:
        return digest(
            {
                "method": self.method,
                "path": self.path,
                "body_sha256": sha256(self.body).hexdigest(),
                "content_type": self.content_type,
            }
        )


@dataclass(frozen=True)
class Rc2WireResponse:
    status: int
    body: bytes = field(repr=False)


def _json_request(path: str, body: dict[str, Any]) -> Rc2WireRequest:
    return Rc2WireRequest(
        "POST",
        path,
        json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
            "utf-8"
        ),
    )


def _data(response: Rc2WireResponse) -> Any:
    if type(response.status) is not int or response.status != 200:
        raise KnowledgeEngineError("rc2_http_failure")
    if type(response.body) is not bytes or not 0 < len(response.body) <= 1_048_576:
        raise KnowledgeEngineError("rc2_response_size")
    try:
        raw = json.loads(
            response.body.decode("utf-8", errors="strict"),
            object_pairs_hook=_object,
            parse_float=_number,
            parse_constant=_constant,
        )
        if (
            not isinstance(raw, dict)
            or set(raw) - {"code", "data", "message"}
            or type(raw.get("code")) is not int
            or raw["code"] != 0
        ):
            raise ValueError("invalid_rc2_envelope")
        return raw.get("data")
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise KnowledgeEngineError("invalid_rc2_response") from None


class Rc2WireCodec:
    def create_dataset(self, generation: UUID, embedding: str) -> Rc2WireRequest:
        if (
            not isinstance(embedding, str)
            or not 1 <= len(embedding) <= 300
            or not embedding.strip()
        ):
            raise KnowledgeEngineError("invalid_rc2_model_binding")
        return _json_request(
            "/api/v1/datasets",
            {
                "name": "generation-" + str(generation),
                "parse_type": 1,
                "parser_id": "general",
                "embedding_model": embedding,
            },
        )

    def upload(
        self,
        dataset: str,
        content: bytes,
        expected_sha256: str,
        media_type: Literal["text/plain", "text/markdown"],
    ) -> Rc2WireRequest:
        dataset = _id(dataset)
        if (
            type(content) is not bytes
            or not 0 < len(content) <= 2_097_152
            or sha256(content).hexdigest() != expected_sha256
            or media_type not in ("text/plain", "text/markdown")
        ):
            raise KnowledgeEngineError("invalid_rc2_source_bytes")
        boundary = "rc2-" + expected_sha256
        if boundary.encode() in content:
            raise KnowledgeEngineError("invalid_rc2_multipart_boundary")
        filename = "source.md" if media_type == "text/markdown" else "source.txt"
        preamble = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="{filename}"\r\nContent-Type: {media_type}\r\n\r\n'
        ).encode()
        return Rc2WireRequest(
            "POST",
            f"/api/v1/datasets/{dataset}/documents",
            preamble + content + f"\r\n--{boundary}--\r\n".encode(),
            "multipart/form-data; boundary=" + boundary,
        )

    def parse(self, dataset: str, documents: tuple[str, ...]) -> Rc2WireRequest:
        dataset = _id(dataset)
        if not 1 <= len(documents) <= 20 or len(set(documents)) != len(documents):
            raise KnowledgeEngineError("invalid_rc2_document_filter")
        for document in documents:
            _id(document)
        return _json_request(f"/api/v1/datasets/{dataset}/chunks", {"document_ids": documents})

    def decode_operation(
        self, operation: LiveOperation, response: Rc2WireResponse, dataset: str | None = None
    ) -> OperationResult:
        data = _data(response)
        document: str | None = None
        if operation.kind == "create_dataset":
            if not isinstance(data, dict):
                raise KnowledgeEngineError("invalid_rc2_dataset_response")
            dataset = _id(data.get("id"))
        elif operation.kind == "upload_source":
            dataset = _id(dataset)
            if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
                raise KnowledgeEngineError("invalid_rc2_upload_response")
            document = _id(data[0].get("id"))
            if data[0].get("dataset_id") != dataset:
                raise KnowledgeEngineError("foreign_rc2_upload_response")
        else:
            # A parse acknowledgement does not prove completion, source fidelity or no effect.
            if data is not None:
                raise KnowledgeEngineError("invalid_rc2_parse_response")
            dataset = None
        return OperationResult(
            operation_id=operation.id,
            disposition="acknowledged",
            response_digest=sha256(response.body).hexdigest(),
            dataset_id=dataset,
            document_id=document,
        )

    def retrieve(
        self, request: EngineRequest, mappings: tuple[EngineMapping, ...], reranker: str = ""
    ) -> Rc2WireRequest:
        request = EngineRequest.model_validate(request.model_dump())
        dataset, documents = self._mapping(request, mappings)
        if not isinstance(reranker, str) or len(reranker) > 300:
            raise KnowledgeEngineError("invalid_rc2_reranker_binding")
        return _json_request(
            "/api/v1/retrieval",
            {
                "question": request.query,
                "dataset_ids": [dataset],
                "document_ids": [documents[s] for s in request.source_ids],
                "page": 1,
                "page_size": request.limit,
                "similarity_threshold": 0.1,
                "vector_similarity_weight": 0.3,
                "knn_top_k": 64,
                "knn_num_candidates": 128,
                "rerank_candidates_count": 64,
                "rerank_id": reranker,
                "keyword": False,
                "highlight": False,
                "cross_languages": [],
                "use_kg": False,
                "toc_enhance": False,
                "include_knowledge_compilation": False,
            },
        )

    @staticmethod
    def _mapping(
        request: EngineRequest, mappings: tuple[EngineMapping, ...]
    ) -> tuple[str, dict[UUID, str]]:
        sources = {s.id: s for s in request.generation.sources}
        documents: dict[UUID, str] = {}
        datasets: set[str] = set()
        for item in mappings:
            item = EngineMapping.model_validate(item.model_dump())
            source = sources.get(item.source_id)
            if (
                item.generation_id != request.generation.id
                or source is None
                or source.file_id != item.file_id
                or source.sha256 != item.sha256
                or item.source_id in documents
                or item.document_id in documents.values()
            ):
                raise KnowledgeEngineError("invalid_rc2_mapping")
            documents[item.source_id] = item.document_id
            datasets.add(item.dataset_id)
        if set(documents) != set(sources) or len(datasets) != 1:
            raise KnowledgeEngineError("incomplete_rc2_mapping")
        return next(iter(datasets)), documents

    def decode_retrieval(
        self, request: EngineRequest, mappings: tuple[EngineMapping, ...], response: Rc2WireResponse
    ) -> RetrievalObservation:
        request = EngineRequest.model_validate(request.model_dump())
        dataset, mapped = self._mapping(request, mappings)
        data = _data(response)
        if (
            not isinstance(data, dict)
            or set(data) - {"chunks", "total", "doc_aggs", "labels"}
            or data.get("labels") not in (None, {})
        ):
            raise KnowledgeEngineError("invalid_rc2_retrieval_response")
        chunks = data.get("chunks")
        if not isinstance(chunks, list) or len(chunks) > request.limit:
            raise KnowledgeEngineError("invalid_rc2_retrieval_response")
        sources = {s.id: s for s in request.generation.sources}
        documents = {mapped[s]: sources[s] for s in request.source_ids}
        seen: set[str] = set()
        passages = []
        for chunk in chunks:
            if not isinstance(chunk, dict) or set(chunk) - {
                "id",
                "dataset_id",
                "document_id",
                "content",
                "content_ltks",
                "document_keyword",
                "highlight",
                "image_id",
                "important_keywords",
                "questions",
                "tag_kwd",
                "positions",
                "similarity",
                "term_similarity",
                "vector_similarity",
                "doc_type_kwd",
                "mom_id",
                "row_id",
            }:
                raise KnowledgeEngineError("invalid_rc2_chunk")
            identity = _id(chunk.get("id"))
            document, content = chunk.get("document_id"), chunk.get("content")
            if (
                chunk.get("dataset_id") != dataset
                or chunk.get("doc_type_kwd") not in (None, "", "text")
                or ("mom_id" in chunk and chunk["mom_id"] != "")
                or chunk.get("row_id") is not None
                or not isinstance(document, str)
                or document not in documents
                or identity in seen
                or not isinstance(content, str)
                or not 1 <= len(content) <= 16000
                or not content.strip()
                or any(
                    unicodedata.category(c) in ("Cc", "Cs") and c not in "\t\r\n" for c in content
                )
            ):
                raise KnowledgeEngineError("invalid_rc2_chunk")
            for key in ("similarity", "term_similarity", "vector_similarity"):
                score = chunk.get(key)
                if score is not None and (
                    type(score) not in (int, float) or not -float("inf") < score < float("inf")
                ):
                    raise KnowledgeEngineError("invalid_rc2_score")
            seen.add(identity)
            source = documents[document]
            reference = digest(
                {
                    "generation": request.generation.id,
                    "source": source.id,
                    "chunk": identity,
                    "text": content,
                }
            )
            passages.append(
                ExtractedPassage(
                    reference=reference,
                    source_id=source.id,
                    file_id=source.file_id,
                    sha256=source.sha256,
                    text=content,
                )
            )
        return RetrievalObservation(generation_id=request.generation.id, passages=tuple(passages))
